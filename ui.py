"""HTML helpers using the original Campus portal's layout and styles."""
from datetime import date, datetime, time
from html import escape
import re
from urllib.parse import urlencode

from database import ROOT

TEMPLATES = {name: (ROOT / 'templates' / f'{name}.html').read_text()
             for name in ('workspace', 'login')}
HOMES = {'Student': '/index.html', 'Teacher': '/teacher.html', 'Admin': '/admin.html'}


class FormError(Exception):
    pass


class PageError(Exception):
    def __init__(self, status, message):
        self.status = status
        super().__init__(message)


def h(value):
    return escape(str(value)) if value is not None else ''


def url(path, **params):
    values = {name: value for name, value in params.items() if value not in (None, '')}
    return f'{path}?{urlencode(values)}' if values else path


def link(label, href, css='text-link'):
    return f'<a class="{css}" href="{h(href)}">{h(label)}</a>'


def template(name, **values):
    return re.sub(r'{{([A-Z]+)}}', lambda match: values[match[1]], TEMPLATES[name])


def csrf(token):
    return hidden('csrf', token)


def hidden(name, value):
    return f'<input type="hidden" name="{h(name)}" value="{h(value)}">'


def button(title, css='button'):
    return f'<button class="{css}" type="submit">{h(title)}</button>'


def heading(title, description=''):
    text = f'<p>{h(description)}</p>' if description else ''
    return f'<header class="page-heading"><h1>{h(title)}<span class="brand-dot">.</span></h1>{text}</header>'


def panel(title, body, action='', anchor=''):
    anchor_attr = f' id="{h(anchor)}"' if anchor else ''
    return (f'<section class="panel portal-panel"{anchor_attr}>'
            f'<header class="section-heading"><h2>{h(title)}</h2>{action}</header>{body}</section>')


def table(headers, rows, empty='No records found.'):
    if not rows:
        return f'<p class="panel-note">{h(empty)}</p>'
    labels = ''.join(f'<th scope="col">{h(label)}</th>' for label in headers)
    body = ''.join('<tr>' + ''.join(f'<td>{value}</td>' for value in row) + '</tr>' for row in rows)
    return f'<div class="table-scroll"><table><thead><tr>{labels}</tr></thead><tbody>{body}</tbody></table></div>'


def badge(label, css=''):
    return f'<span class="badge {css}">{h(label)}</span>'


def field(name, label, value='', kind='text', options=(), required=True):
    required_attr = ' required' if required else ''
    if kind == 'select':
        choices = ['<option value="">Choose…</option>']
        for key, title in options:
            selected = ' selected' if str(key) == str(value) else ''
            choices.append(f'<option value="{h(key)}"{selected}>{h(title)}</option>')
        control = f'<select name="{h(name)}"{required_attr}>{"".join(choices)}</select>'
    elif kind == 'textarea':
        control = f'<textarea name="{h(name)}" rows="4"{required_attr}>{h(value)}</textarea>'
    else:
        step = ' step="0.01"' if kind == 'number' and name in ('Grade', 'MaxGrade') else ''
        control = f'<input type="{kind}" name="{h(name)}" value="{h(value)}"{step}{required_attr}>'
    return f'<label class="field"><span>{h(label)}</span>{control}</label>'


def pretty_date(value):
    if not value:
        return '—'
    parsed = datetime.fromisoformat(value)
    day = f'{parsed:%b} {parsed.day}, {parsed.year}'
    return f'{day} · {clock(parsed.time().isoformat())}' if len(value) > 10 else day


def clock(value):
    return time.fromisoformat(value).strftime('%I:%M %p').lstrip('0')


def score(earned, possible):
    return f'{100 * earned / possible:.1f}%' if possible else '—'


def status(text, error=False):
    if not text:
        return ''
    css, role = ('error', 'alert') if error else ('success', 'status')
    return f'<p class="feedback {css}" role="{role}">{h(text)}</p>'


def workspace(request, title, content):
    user = request.user
    role = user['Role']
    home = HOMES[role]
    if role == 'Student':
        items = [(home, 'Overview'), ('/courses.html', 'My courses'),
                 ('/assignments.html', 'Assignments'), ('/records.html', 'Academic records')]
    elif role == 'Teacher':
        items = [(home, 'Overview'), ('/reports.html', 'Reports')]
    else:
        items = [(home, 'Overview'), (url('/manage', entity='users'), 'Campus directory'),
                 (url('/manage', entity='sections'), 'Course sections'), ('/reports.html', 'Reports')]
    nav_items = []
    for target, label in items:
        current = ' aria-current="page"' if target == request.current_url else ''
        nav_items.append(f'<a href="{h(target)}"{current}>{h(label)}</a>')
    nav = ''.join(nav_items)
    role_label = 'Administrator' if role == 'Admin' else role
    initials = user['FirstName'][0] + user['LastName'][0]
    avatar = {'Student': '', 'Teacher': 'lavender', 'Admin': 'peach'}[role]
    profile = (
        '<form class="sign-out" method="post" action="/logout">' + csrf(request.token)
        + button('Sign out / switch workspace ↗', 'workspace-link')
        + f'</form><div class="profile"><span class="avatar {avatar}">{h(initials.upper())}</span>'
        f'<div><strong>{h(user["FirstName"])} {h(user["LastName"])}</strong>'
        f'<small>{role_label} · {user["UserID"]}</small></div></div>'
    )
    return template('workspace', TITLE=h(title), ROLE=role_label.upper(), HOME=home, NAV=nav,
                    PROFILE=profile, CONTENT=content)


def date_block(value):
    day = date.fromisoformat(value[:10])
    return f'<span class="date-block"><small>{day:%b}</small><strong>{day.day}</strong></span>'
