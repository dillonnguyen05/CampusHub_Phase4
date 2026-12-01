"""Run the local CampusHub Phase 4 portal with Python and SQLite."""
import argparse
from contextlib import closing
from dataclasses import dataclass
from hmac import compare_digest
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http import HTTPStatus
from pathlib import Path
import secrets
import sqlite3
from threading import Lock
from time import monotonic
from urllib.parse import parse_qs, urlsplit

from database import (DEMO_EMAILS, DEMO_PASSWORD, ROOT, check_password, connect, initialize,
                      password_hash)
from manage import edit_page, manage_page
from pages import (admin_page, assignments_page, courses_page, overview, reports_page,
                   student_records, student_submission, teacher_page)
from ui import HOMES, PageError, button, csrf, field, h, heading, link, status, template, workspace

SESSION_LIFETIME = 8 * 60 * 60
COOKIE_NAME = 'campushub_session'
DUMMY_PASSWORD = password_hash('unused')
ROUTES = {
    '/index.html': (overview, ('Student',), ('GET',)),
    '/courses.html': (courses_page, ('Student',), ('GET',)),
    '/assignments.html': (assignments_page, ('Student',), ('GET',)),
    '/records.html': (student_records, ('Student',), ('GET',)),
    '/submission': (student_submission, ('Student',), ('GET', 'POST')),
    '/teacher.html': (teacher_page, ('Teacher',), ('GET',)),
    '/admin.html': (admin_page, ('Admin',), ('GET',)),
    '/reports.html': (reports_page, ('Teacher', 'Admin'), ('GET',)),
    '/manage': (manage_page, ('Teacher', 'Admin'), ('GET',)),
    '/edit': (edit_page, ('Teacher', 'Admin'), ('GET', 'POST')),
    '/delete': (lambda request: edit_page(request, deleting=True), ('Teacher', 'Admin'), ('GET', 'POST')),
}
STATIC_FILES = {'/styles.css': ('styles.css', 'text/css'), '/portal.js': ('portal.js', 'text/javascript')}


@dataclass(frozen=True)
class Session:
    token: str
    user_id: int | None
    password_hash: str | None
    expires: float


@dataclass
class Response:
    status: int
    body: bytes = b''
    location: str = ''
    content_type: str = 'text/html'


def form_parameters(raw):
    try:
        parsed = parse_qs(raw, keep_blank_values=True, max_num_fields=40, errors='strict')
    except ValueError:
        raise PageError(400, 'The request has invalid form data.') from None
    if any(len(values) != 1 for values in parsed.values()):
        raise PageError(400, 'Each form field must have a single value.')
    return {key: values[0] for key, values in parsed.items()}


class PortalServer(ThreadingHTTPServer):
    def __init__(self, port, db_path):
        self.db_path = db_path
        self.sessions = {}
        self.session_lock = Lock()
        super().__init__(('127.0.0.1', port), PortalHandler)


class Request:
    def __init__(self, handler, db):
        self.handler = handler
        self.db = db
        self.post = handler.command == 'POST'
        target = urlsplit(handler.path)
        self.path = target.path
        self.current_url = handler.path
        self.query = form_parameters(target.query)
        self.form = self.read_body() if self.post else {}
        db.execute('BEGIN IMMEDIATE' if self.post else 'BEGIN')
        self.sid = None
        self.session = None
        self.user = None
        self.cookie = ''
        try:
            cookies = SimpleCookie(handler.headers.get('Cookie', ''))
            if COOKIE_NAME in cookies:
                self.sid = cookies[COOKIE_NAME].value
        except CookieError:
            pass
        with handler.server.session_lock:
            sessions = handler.server.sessions
            saved = sessions.get(self.sid)
            if saved and saved.expires > monotonic():
                self.session = saved
            elif self.sid in sessions:
                del sessions[self.sid]
        if self.session and self.session.user_id is not None:
            self.user = db.execute('SELECT * FROM USER WHERE UserID = ?', (self.session.user_id,)).fetchone()
            if self.user is None or self.user['Password'] != self.session.password_hash:
                self.end_session()

    @property
    def token(self):
        return self.session.token

    def read_body(self):
        if self.handler.headers.get_content_type() != 'application/x-www-form-urlencoded':
            raise PageError(415, 'Submit the form from the portal.')
        try:
            length = int(self.handler.headers.get('Content-Length', '0'))
        except ValueError:
            raise PageError(400, 'Invalid form length.') from None
        if not 0 < length <= 32_768:
            raise PageError(400, 'The submitted form is empty or too large.')
        try:
            return form_parameters(self.handler.rfile.read(length).decode('utf-8'))
        except UnicodeError:
            raise PageError(400, 'The form must use UTF-8 text.') from None

    def start_session(self, user=None):
        self.end_session()
        self.sid = secrets.token_urlsafe(32)
        self.session = Session(secrets.token_urlsafe(32), user['UserID'] if user is not None else None,
                               user['Password'] if user is not None else None, monotonic() + SESSION_LIFETIME)
        with self.handler.server.session_lock:
            sessions = self.handler.server.sessions
            for sid in [sid for sid, item in sessions.items() if item.expires <= monotonic()]:
                del sessions[sid]
            sessions[self.sid] = self.session
        self.cookie = f'{COOKIE_NAME}={self.sid}; Path=/; HttpOnly; SameSite=Lax'

    def end_session(self):
        with self.handler.server.session_lock:
            self.handler.server.sessions.pop(self.sid, None)
        self.session = self.user = None
        self.cookie = f'{COOKIE_NAME}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0'

    def page(self, title, body, response_status=200):
        markup = workspace(self, title, body)
        return Response(response_status, markup.encode())

    @staticmethod
    def redirect(location):
        return Response(303, location=location)

    def route(self):
        if self.path == '/' and not self.post:
            return self.redirect(HOMES[self.user['Role']] if self.user is not None else '/login.html')
        if self.post and (self.session is None or not compare_digest(
            self.form.get('csrf', '').encode(), self.token.encode()
        )):
            raise PageError(403, 'Refresh the portal page and submit the form again.')
        if self.path == '/login.html':
            return login_page(self)
        if self.path == '/logout' and self.post:
            self.end_session()
            return self.redirect('/login.html')
        if self.path not in ROUTES:
            raise PageError(404, 'This portal page does not exist.')
        if self.user is None:
            return self.redirect('/login.html')
        show_page, roles, methods = ROUTES[self.path]
        if self.user['Role'] not in roles:
            raise PageError(403, 'This page is unavailable in your workspace.')
        if self.handler.command not in methods:
            raise PageError(405, 'Use the controls on the portal page.')
        return show_page(self)


def login_page(request):
    error = ''
    if request.post:
        demo = request.form.get('demo')
        email = DEMO_EMAILS.get(demo, '') if demo else request.form.get('Email', '').strip()
        password = DEMO_PASSWORD if demo else request.form.get('Password', '')
        user = request.db.execute('SELECT * FROM USER WHERE Email = ?', (email,)).fetchone()
        saved = user['Password'] if user is not None else DUMMY_PASSWORD
        valid = len(password) <= 128 and check_password(password, saved)
        if user is not None and valid and (not demo or user['Role'] == demo):
            request.start_session(user)
            return request.redirect(HOMES[user['Role']])
        error = 'The email and password did not match an available account.'
    elif request.user is not None:
        return request.redirect(HOMES[request.user['Role']])
    if request.session is None:
        request.start_session()

    labels = [('Student', 'ST', 'sage', 'Courses, assignments, and academic records'),
              ('Teacher', 'TE', 'lavender', 'Sections, coursework, and student rosters'),
              ('Admin', 'AD', 'peach', 'Campus directory and course sections')]
    choices = []
    for role, initials, color, description in labels:
        label = 'Administrator' if role == 'Admin' else role
        choices.append(
            f'<button type="submit" name="demo" value="{role}"><span class="course-icon {color}">{initials}</span>'
            f'<div><strong>{label} demo</strong><small>{description}</small></div>'
            '<span aria-hidden="true">→</span></button>'
        )
    content = status(error, True) + '<form method="post" action="/login.html" class="workspace-options">'
    content += csrf(request.token) + ''.join(choices) + '</form>'
    content += '<form method="post" action="/login.html" class="welcome-login">' + csrf(request.token)
    content += field('Email', 'Email', request.form.get('Email', ''), 'email')
    content += field('Password', 'Password', kind='password') + button('Sign in') + '</form>'
    return Response(401 if error else 200, template('login', CONTENT=content).encode())


class PortalHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.handle_request()

    def do_POST(self):
        self.handle_request()

    def handle_request(self):
        request = None
        try:
            path = urlsplit(self.path).path
            if self.command == 'GET' and path in STATIC_FILES:
                file, mime_type = STATIC_FILES[path]
                response = Response(200, (ROOT / file).read_bytes(), content_type=mime_type)
            else:
                with closing(connect(self.server.db_path)) as db, db:
                    request = Request(self, db)
                    response = request.route()
        except PageError as exc:
            response = self.error_page(request, exc.status, str(exc))
        except sqlite3.OperationalError as exc:
            if exc.sqlite_errorname in ('SQLITE_BUSY', 'SQLITE_LOCKED'):
                response = self.error_page(request, 503, 'The database is busy. Try again in a moment.')
            else:
                self.log_error('Database error: %s', exc)
                response = self.error_page(request, 500, 'The portal could not read the database.')
        except (ValueError, UnicodeError):
            response = self.error_page(request, 400, 'The request is invalid.')

        self.send_response(response.status)
        self.send_header('Content-Type', f'{response.content_type}; charset=utf-8')
        self.send_header('Content-Length', str(len(response.body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy',
                         "default-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'")
        if response.location:
            self.send_header('Location', response.location)
        if request is not None and request.cookie:
            self.send_header('Set-Cookie', request.cookie)
        self.end_headers()
        self.wfile.write(response.body)

    def error_page(self, request, code, message):
        title = HTTPStatus(code).phrase
        if request is not None and request.user is not None:
            body = heading(title, message) + link('Return to your workspace', HOMES[request.user['Role']])
            return request.page(title, body, code)
        body = f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
        <title>{h(title)} · Campus</title><link rel="stylesheet" href="/styles.css">
        <main>{heading(title, message)}{link('Go to sign in', '/login.html')}</main></html>'''
        return Response(code, body.encode())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', default=8000, type=int)
    parser.add_argument('--db', default=ROOT / 'campushub.sqlite3', type=Path,
                        help='SQLite file path (default: campushub.sqlite3 beside app.py)')
    args = parser.parse_args()
    initialize(args.db)
    with PortalServer(args.port, args.db) as server:
        print(f'CampusHub is running at http://127.0.0.1:{server.server_port}/', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
