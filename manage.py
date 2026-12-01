"""Role-scoped CRUD forms for the eleven CampusHub relations."""
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
import re
import sqlite3
from urllib.parse import urlsplit

from database import ATTENDANCE, DAYS, ROLES, TERMS, get_sections, now, password_hash
from ui import (FormError, PageError, badge, button, csrf, field, h, heading, hidden,
                link, panel, pretty_date, status, table, url)


@dataclass(frozen=True)
class Field:
    name: str
    label: str
    kind: str = 'text'
    limit: int = 100
    required: bool = True
    source: str = ''
    fixed: bool = False


@dataclass(frozen=True)
class Entity:
    title: str
    singular: str
    table: str
    key: str
    fields: tuple
    scoped: bool = False


ENTITIES = {
    'users': Entity('Campus directory', 'user', 'USER', 'UserID', (
        Field('FirstName', 'First name', limit=50), Field('LastName', 'Last name', limit=50),
        Field('Email', 'Email', 'email', 255), Field('Role', 'Role', 'select', source='roles'),
        Field('Password', 'Password', 'password', 128),
    )),
    'departments': Entity('Departments', 'department', 'DEPARTMENT', 'DeptID', (
        Field('DeptName', 'Department name'), Field('OfficeLocation', 'Office location', required=False),
    )),
    'courses': Entity('Courses', 'course', 'COURSE', 'CourseID', (
        Field('CourseCode', 'Course code', limit=24), Field('CourseName', 'Course name'),
        Field('DeptID', 'Department', 'select', source='departments'),
        Field('Credits', 'Credits', 'number'), Field('CourseDesc', 'Description', 'textarea', 2000, False),
    )),
    'sections': Entity('Course sections', 'section', 'SECTION', 'SectionID', (
        Field('CourseID', 'Course', 'select', source='courses', fixed=True),
        Field('SectionCode', 'Section code', limit=16), Field('TeacherID', 'Teacher', 'select', source='teachers'),
        Field('Semester', 'Semester', 'select', source='terms'), Field('Year', 'Year', 'number'),
    )),
    'meetings': Entity('Class meetings', 'meeting', 'SECTION_MEETING', 'MeetingID', (
        Field('DayOfWeek', 'Day', 'select', source='days'), Field('StartTime', 'Start time', 'time'),
        Field('EndTime', 'End time', 'time'), Field('Location', 'Location', required=False),
    ), True),
    'enrollments': Entity('Enrollments', 'enrollment', 'ENROLLMENT', 'EnrollID', (
        Field('StudentID', 'Student', 'select', source='students', fixed=True),
        Field('EnrollDate', 'Enrollment date', 'date'),
    ), True),
    'assignments': Entity('Assignments', 'assignment', 'ASSIGNMENT', 'AssignID', (
        Field('Title', 'Title', limit=150), Field('Desc', 'Instructions', 'textarea', 4000, False),
        Field('DueDate', 'Due date and time', 'datetime-local'), Field('MaxGrade', 'Maximum points', 'number'),
    ), True),
    'submissions': Entity('Submissions', 'submission', 'SUBMISSION', 'SubmissionID', (
        Field('AssignID', 'Assignment', 'select', source='assignments', fixed=True),
        Field('StudentID', 'Student', 'select', source='roster', fixed=True),
        Field('SubmitDate', 'Submission date and time', 'datetime-local', required=False),
        Field('FileURL', 'File URL', 'url', 255, False),
    ), True),
    'grades': Entity('Grades', 'grade', 'GRADE', 'GradeID', (
        Field('AssignID', 'Assignment', 'select', source='assignments', fixed=True),
        Field('StudentID', 'Student', 'select', source='roster', fixed=True),
        Field('Grade', 'Points awarded', 'number'),
    ), True),
    'attendance': Entity('Attendance', 'attendance record', 'ATTENDANCE', 'AttendID', (
        Field('StudentID', 'Student', 'select', source='roster', fixed=True),
        Field('AttendDate', 'Attendance date', 'date'),
        Field('Status', 'Status', 'select', source='attendance'),
    ), True),
    'announcements': Entity('Announcements', 'announcement', 'ANNOUNCEMENT', 'AnnounceID', (
        Field('Title', 'Title', limit=150), Field('Message', 'Message', 'textarea', 4000),
    ), True),
}

MEETING_FIELDS = ENTITIES['meetings'].fields
TEACHER_ENTITIES = ('assignments', 'submissions', 'grades', 'attendance', 'announcements')
FIXED_OPTIONS = {'roles': ROLES, 'terms': TERMS, 'days': DAYS, 'attendance': ATTENDANCE}
CHOICE_QUERIES = {
    'departments': 'SELECT DeptID, DeptName FROM DEPARTMENT ORDER BY DeptName',
    'courses': "SELECT CourseID, CourseCode || ' · ' || CourseName FROM COURSE ORDER BY CourseCode",
    'teachers': """SELECT UserID, FirstName || ' ' || LastName || ' · ' || Email
                   FROM USER WHERE Role = 'Teacher' ORDER BY LastName, FirstName""",
    'students': """SELECT UserID, FirstName || ' ' || LastName || ' · ' || Email
                   FROM USER WHERE Role = 'Student' ORDER BY LastName, FirstName""",
    'roster': """SELECT UserID, FirstName || ' ' || LastName || ' · ' || Email
                 FROM ENROLLMENT JOIN USER ON UserID = StudentID
                 WHERE SectionID = ? ORDER BY LastName, FirstName""",
    'assignments': 'SELECT AssignID, Title FROM ASSIGNMENT WHERE SectionID = ? ORDER BY DueDate',
}
UNIQUE_ERRORS = {
    'users': 'That email address is already in use.',
    'departments': 'That department name already exists.',
    'courses': 'That course code already exists.',
    'sections': 'That course already has a section with this code in the selected term.',
    'meetings': 'A meeting already starts at this time on that day.',
    'enrollments': 'That student is already enrolled in this section.',
    'submissions': 'That student already has a submission record for this assignment.',
    'grades': 'That submission already has a grade. Edit its existing grade.',
    'attendance': 'That student already has attendance recorded for this date.',
}


def choices(db, source, section_id):
    if source in FIXED_OPTIONS:
        values = FIXED_OPTIONS[source]
        return [(value, 'Administrator' if value == 'Admin' else value) for value in values]
    params = (section_id,) if source in ('roster', 'assignments') else ()
    return [(row[0], row[1]) for row in db.execute(CHOICE_QUERIES[source], params)]


def positive_id(value):
    if value is None or not re.fullmatch(r'[0-9]{1,18}', str(value)) or int(value) < 1:
        raise PageError(400, 'Choose a valid record.')
    return int(value)


def select_section(request, section_arg=None):
    sections = get_sections(request.db, request.user)
    if section_arg:
        section_id = positive_id(section_arg)
        for section in sections:
            if section['SectionID'] == section_id:
                return sections, section
        raise PageError(404, 'That section is unavailable in this workspace.')
    return sections, sections[0] if sections else None


def section_label(row):
    return f"{row['CourseCode']} · Section {row['SectionCode']} · {row['Semester']} {row['Year']}"


def section_filter(action, sections, current, **params):
    fields = ''.join(hidden(key, value) for key, value in params.items())
    return (
        f'<form class="section-filter form-body" action="{h(action)}" method="get">{fields}'
        '<div class="form-grid">'
        + field('section', 'Section', current['SectionID'], 'select',
                [(row['SectionID'], section_label(row)) for row in sections])
        + f'<div>{button("View section", "button-outline")}</div></div></form>'
    )


def context(request, values):
    entity_key = values.get('entity')
    if entity_key not in ENTITIES:
        raise PageError(404, 'That record type does not exist.')
    role = request.user['Role']
    if role != 'Admin' and (role != 'Teacher' or entity_key not in TEACHER_ENTITIES):
        raise PageError(403, 'This workspace cannot manage those records.')
    entity = ENTITIES[entity_key]
    sections, section = select_section(request, values.get('section')) if entity.scoped else ([], None)
    return entity_key, entity, sections, section


def entity_query(entity_key, entity):
    # Query identifiers come from the resource definitions above. Values are bound separately.
    if entity_key == 'grades':
        return ('SELECT r.*, sub.AssignID, sub.StudentID, a.SectionID, sub.Status, a.MaxGrade '
                'FROM GRADE r JOIN SUBMISSION sub USING (SubmissionID) JOIN ASSIGNMENT a USING (AssignID)',
                'a.SectionID')
    if entity_key == 'submissions':
        return ('SELECT r.*, a.SectionID FROM SUBMISSION r JOIN ASSIGNMENT a USING (AssignID)', 'a.SectionID')
    return f'SELECT r.* FROM {entity.table} r', 'r.SectionID'


def item_rows(db, key, entity, section, record_id=None):
    sql, scoped_column = entity_query(key, entity)
    filters, params = [], []
    if entity.scoped:
        if section is None:
            return []
        filters.append(f'{scoped_column} = ?')
        params.append(section['SectionID'])
    if record_id is not None:
        filters.append(f'r.{entity.key} = ?')
        params.append(record_id)
    if filters:
        sql += ' WHERE ' + ' AND '.join(filters)
    return db.execute(sql + f' ORDER BY r.{entity.key} DESC', params).fetchall()


def manage_url(key, section=None, path='/manage', record_id=None):
    return url(path, entity=key, section=section['SectionID'] if section is not None else None, id=record_id)


def manage_links(keys, section=None):
    return '<div class="inline-actions">' + ''.join(
        link(ENTITIES[key].title, manage_url(key, section), 'button-outline') for key in keys
    ) + '</div>'


def manage_page(request):
    key, entity, sections, section = context(request, request.query)
    read_only = request.user['Role'] == 'Teacher' and key == 'submissions'
    form = section_filter('/manage', sections, section, entity=key) if section is not None else ''
    related = TEACHER_ENTITIES if request.user['Role'] == 'Teacher' else (
        'meetings', 'enrollments', *TEACHER_ENTITIES
    )
    subnav = manage_links(related, section) if section is not None else ''
    section_scope = '<div class="portal-subnav">' + subnav + '</div>' if subnav else ''
    active_fields = [item for item in entity.fields if item.name not in ('Password', 'Desc', 'CourseDesc', 'Message')]
    labels = [item.label for item in active_fields]
    if key == 'sections':
        labels += ['Meetings and records']
    if key == 'submissions':
        labels += ['Status']
    if key == 'announcements':
        labels += ['Posted']
    if not read_only:
        labels += ['Actions']

    section_id = section['SectionID'] if section is not None else None
    option_labels = {item.source: dict(choices(request.db, item.source, section_id))
                     for item in active_fields if item.source}
    rows = []
    for row in item_rows(request.db, key, entity, section):
        cells = []
        for item in active_fields:
            value = row[item.name]
            if item.source:
                value = option_labels[item.source].get(value, value)
            if item.kind in ('date', 'datetime-local'):
                value = pretty_date(value)
            if item.kind == 'url' and value and valid_web_url(value):
                cells.append(link('Open file', value))
            else:
                cells.append(h(value) if value is not None else '—')
        if key == 'sections':
            cells.append(link('Manage section records', manage_url('meetings', row)))
        if key == 'submissions':
            cells.append(badge(row['Status'], 'orange' if row['Status'] == 'Late' else 'neutral'))
        if key == 'announcements':
            cells.append(h(pretty_date(row['PostDate'])))
        if not read_only:
            cells.append('<div class="inline-actions">'
                         + link('Edit', manage_url(key, section, '/edit', row[entity.key]))
                         + link('Delete', manage_url(key, section, '/delete', row[entity.key]))
                         + '</div>')
        rows.append(cells)

    add = (link(f'Add {entity.singular}', manage_url(key, section, '/edit'), 'button')
           if not read_only and (section is not None or not entity.scoped) else '')
    notices = {'saved': 'Changes saved.', 'deleted': 'Record deleted.'}
    empty = 'No sections are available in this workspace.' if entity.scoped and section is None else 'No records found.'
    body = heading(entity.title, section_label(section) if section is not None else '')
    body += status(notices.get(request.query.get('result'))) + section_scope
    body += panel(entity.title, form + table(labels, rows, empty), add)
    return request.page(entity.title, body)


def valid_web_url(value):
    if re.search(r'[\x00-\x20\x7f]', value):
        return False
    try:
        parts = urlsplit(value)
        return parts.scheme in ('http', 'https') and bool(parts.hostname) and parts.username is None
    except ValueError:
        return False


def read_values(db, fields, values, section_id):
    cleaned = {}
    for item in fields:
        raw = values.get(item.name, '')
        raw = raw if item.kind == 'password' else raw.strip()
        if not raw:
            if item.required:
                raise FormError(f'{item.label} is required.')
            if item.kind != 'password':
                cleaned[item.name] = None
            continue
        if len(raw) > item.limit:
            raise FormError(f'{item.label} must be at most {item.limit} characters.')
        try:
            if item.kind == 'select':
                options = {str(key): key for key, _ in choices(db, item.source, section_id)}
                raw = options[raw]
            elif item.kind == 'number':
                amount = Decimal(raw)
                if not amount.is_finite():
                    raise ValueError
                lower, upper = {'Year': (1900, 2100), 'Credits': (0, 12)}.get(item.name, (0, 9999.99))
                if not lower <= amount <= Decimal(str(upper)):
                    raise FormError(f'{item.label} must be between {lower} and {upper}.')
                if item.name in ('Year', 'Credits'):
                    if amount != int(amount):
                        raise ValueError
                    raw = int(amount)
                else:
                    if amount != amount.quantize(Decimal('0.01')):
                        raise ValueError
                    raw = float(amount)
            elif item.kind == 'date':
                raw = date.fromisoformat(raw).isoformat()
            elif item.kind == 'time':
                parsed_time = time.fromisoformat(raw)
                if parsed_time.tzinfo is not None or parsed_time.second or parsed_time.microsecond:
                    raise ValueError
                raw = parsed_time.isoformat(timespec='minutes')
            elif item.kind == 'datetime-local':
                if not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}', raw):
                    raise ValueError
                raw = datetime.fromisoformat(raw).isoformat(timespec='minutes')
            elif item.kind == 'email':
                if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', raw):
                    raise ValueError
                raw = raw.lower()
            elif item.kind == 'url':
                if not valid_web_url(raw):
                    raise FormError('Enter a valid http:// or https:// file URL.')
            elif item.kind == 'password':
                if len(raw) < 8:
                    raise FormError('Password must be at least 8 characters.')
                raw = password_hash(raw)
        except (InvalidOperation, KeyError, ValueError, OverflowError):
            raise FormError(f'Enter a valid value for {item.label.lower()}.') from None
        cleaned[item.name] = raw
    return cleaned


def mutation_error(error, key):
    code = error.sqlite_errorname
    if code == 'SQLITE_CONSTRAINT_UNIQUE':
        return UNIQUE_ERRORS.get(key, 'A record with those values already exists.')
    if code == 'SQLITE_CONSTRAINT_TRIGGER' and not str(error).startswith('FOREIGN KEY'):
        return str(error)
    if code in ('SQLITE_CONSTRAINT_FOREIGNKEY', 'SQLITE_CONSTRAINT_TRIGGER'):
        return 'This record is still referenced. Remove or reassign its related records first.'
    return 'These values do not meet the database rules.'


def store_record(db, entity, data, row=None):
    columns = ', '.join(f'"{key}"' for key in data)
    if row is None:
        placeholders = ', '.join('?' for _ in data)
        return db.execute(f'INSERT INTO {entity.table} ({columns}) VALUES ({placeholders})', tuple(data.values())).lastrowid
    values = ', '.join(f'"{key}" = ?' for key in data)
    db.execute(f'UPDATE {entity.table} SET {values} WHERE {entity.key} = ?',
               (*data.values(), row[entity.key]))
    return row[entity.key]


def grade_points(db, row, data, section_id):
    if row is not None:
        return
    assignment = db.execute('SELECT MaxGrade FROM ASSIGNMENT WHERE AssignID = ? AND SectionID = ?',
                            (data['AssignID'], section_id)).fetchone()
    if assignment is None:
        raise FormError('Choose an assignment in this section.')
    if data['Grade'] > assignment['MaxGrade']:
        raise FormError(f"Grade cannot exceed {assignment['MaxGrade']:g} points.")
    pair = (data.pop('AssignID'), data.pop('StudentID'))
    submission = db.execute('SELECT SubmissionID FROM SUBMISSION WHERE AssignID = ? AND StudentID = ?', pair).fetchone()
    if submission is None:
        if data['Grade'] != 0:
            raise FormError('This student has no submission. A missing assignment can receive zero.')
        data['SubmissionID'] = db.execute(
            'INSERT INTO SUBMISSION (AssignID, StudentID) VALUES (?, ?)', pair
        ).lastrowid
    else:
        data['SubmissionID'] = submission['SubmissionID']


def save_record(request, key, entity, section, row, fields):
    db = request.db
    section_id = section['SectionID'] if section is not None else None
    data = read_values(db, fields, request.form, section_id)
    if key == 'users' and row is not None and row['UserID'] == request.user['UserID'] and data['Role'] != 'Admin':
        raise FormError('Keep your signed-in administrator account in the Administrator role.')
    if key in ('meetings', 'sections'):
        meeting = (read_values(db, MEETING_FIELDS, request.form, section_id)
                   if key == 'sections' and row is None else data if key == 'meetings' else None)
        if meeting and meeting['EndTime'] <= meeting['StartTime']:
            raise FormError('End time must be after start time.')
    if key == 'submissions':
        assignment_id = row['AssignID'] if row is not None else data['AssignID']
        due = db.execute('SELECT DueDate FROM ASSIGNMENT WHERE AssignID = ?', (assignment_id,)).fetchone()['DueDate']
        submitted = data['SubmitDate']
        if not submitted and data['FileURL']:
            raise FormError('Enter a submission date when a file URL is provided.')
        if not submitted and row is not None and db.execute(
            'SELECT 1 FROM GRADE WHERE SubmissionID = ? AND Grade > 0', (row['SubmissionID'],)
        ).fetchone():
            raise FormError('Remove the grade or set it to zero before marking this submission missing.')
        data['Status'] = ('Late' if submitted > due else 'Submitted') if submitted else 'Missing'
    if key == 'assignments' and row is not None and data['DueDate'] != row['DueDate']:
        db.execute(
            """UPDATE SUBMISSION SET Status = CASE WHEN SubmitDate > ? THEN 'Late' ELSE 'Submitted' END
               WHERE AssignID = ? AND SubmitDate IS NOT NULL""", (data['DueDate'], row['AssignID'])
        )
    if key == 'grades':
        grade_points(db, row, data, section_id)
    if key == 'announcements' and row is None:
        data['PostDate'] = now()
    if key == 'enrollments' and row is not None:
        # Enrollment identity is fixed by its student and section; the date remains editable.
        data.pop('StudentID', None)
    if entity.scoped and key not in ('grades', 'submissions') and row is None:
        data['SectionID'] = section_id
    record_id = store_record(db, entity, data, row)
    if key == 'sections' and row is None:
        store_record(db, ENTITIES['meetings'], {**meeting, 'SectionID': record_id})


def edit_page(request, deleting=False):
    values = request.form if request.post else request.query
    key, entity, _, section = context(request, values)
    if request.user['Role'] == 'Teacher' and key == 'submissions':
        raise PageError(403, 'Teachers can review submissions and manage grades.')
    if entity.scoped and section is None:
        raise PageError(400, 'Create a section before adding its records.')
    record_id = positive_id(values['id']) if values.get('id') else None
    found = item_rows(request.db, key, entity, section, record_id) if record_id is not None else []
    if record_id is not None and not found:
        raise PageError(404, 'That record is unavailable in this workspace.')
    row = found[0] if found else None
    if deleting and row is None:
        raise PageError(400, 'Choose a record to delete.')
    action = '/delete' if deleting else '/edit'
    back = manage_url(key, section)

    fields = [item for item in entity.fields if row is None or not item.fixed]
    if key == 'users' and row is not None:
        fields[-1] = Field('Password', 'New password (optional)', 'password', 128, False)
    error = ''
    if request.post:
        # An assignment deadline change and its submission status updates succeed together.
        request.db.execute('SAVEPOINT record_edit')
        try:
            if deleting:
                if key == 'users' and record_id == request.user['UserID']:
                    raise FormError('Sign in with a different administrator account to delete this user.')
                request.db.execute(f'DELETE FROM {entity.table} WHERE {entity.key} = ?', (record_id,))
            else:
                save_record(request, key, entity, section, row, fields)
        except (FormError, sqlite3.IntegrityError) as exc:
            request.db.execute('ROLLBACK TO record_edit')
            error = str(exc) if isinstance(exc, FormError) else mutation_error(exc, key)
        finally:
            request.db.execute('RELEASE record_edit')
        if not error:
            return request.redirect(back + ('&result=deleted' if deleting else '&result=saved'))

    section_id = section['SectionID'] if section is not None else None
    verb = 'Delete' if deleting else 'Edit' if row is not None else 'Add'
    title = f'{verb} {entity.singular}'
    content = csrf(request.token) + hidden('entity', key)
    if section_id is not None:
        content += hidden('section', section_id)
    if record_id is not None:
        content += hidden('id', record_id)

    def render_fields(fields):
        rendered = []
        for item in fields:
            value = ''
            if item.kind != 'password':
                if request.post:
                    value = request.form.get(item.name, '')
                elif row is not None:
                    value = row[item.name] if row[item.name] is not None else ''
                elif item.name in ('AttendDate', 'EnrollDate'):
                    value = date.today().isoformat()
            options = choices(request.db, item.source, section_id) if item.source else ()
            rendered.append(field(item.name, item.label, value, item.kind, options, item.required))
        return '<div class="form-grid">' + ''.join(rendered) + '</div>'

    if deleting:
        content += f'<p>Delete this {h(entity.singular)} (record {record_id})?</p>'
    else:
        content += render_fields(fields)
        if key == 'sections' and row is None:
            content += '<h3>First scheduled meeting</h3>' + render_fields(MEETING_FIELDS)
        if key == 'grades' and row is None:
            content += '<p class="form-note">Enter zero to record a grade for missing work.</p>'
        if key == 'submissions':
            content += '<p class="form-note">Leave the date and file URL blank to mark the submission missing.</p>'
    controls = button(title if deleting else 'Save changes', 'button-danger' if deleting else 'button')
    controls += link('Cancel', back)
    form = f'<form class="form-body" method="post" action="{action}">{content}<div class="form-actions">{controls}</div></form>'
    return request.page(title, heading(title, section_label(section) if section is not None else '')
                        + status(error, True) + panel(title, form), 422 if error else 200)
