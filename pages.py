"""Student, teacher, administrator, and report pages."""
from datetime import date
import sqlite3

from database import TERMS, announcement_rows, get_meetings, get_sections, get_student_assignments, now, performance
from manage import (ENTITIES, TEACHER_ENTITIES, Field, manage_links, manage_url, positive_id,
                    read_values, section_filter, section_label, select_section, valid_web_url)
from ui import (FormError, PageError, badge, button, clock, csrf, date_block, field, h, heading,
                hidden, link, panel, pretty_date, score, status, table, url)

COURSE_COLORS = ('peach', 'lavender', 'sage')


def schedule(db, section_id):
    return [(meeting['DayOfWeek'], f"{clock(meeting['StartTime'])} – {clock(meeting['EndTime'])}",
             meeting['Location'] or 'TBA') for meeting in get_meetings(db, section_id)]


def course_icon(row, index):
    subject = row['CourseCode'].split()[0][:3]
    return f'<span class="course-icon {COURSE_COLORS[index % len(COURSE_COLORS)]}">{h(subject)}</span>'


def announcements(db, user, section_id=None):
    rows = announcement_rows(db, user, section_id)
    items = []
    for row in rows:
        meta = f"{row['CourseCode']} · {row['Instructor']} · {pretty_date(row['PostDate'])}"
        items.append(
            f'<details class="assignment-detail"><summary><div><h3>{h(row["Title"])}</h3>'
            f'<p>{h(meta)}</p></div></summary><div class="detail-body"><p>{h(row["Message"])}</p></div></details>'
        )
    action = ''
    if section_id is not None:
        action = link('Manage announcements', url('/manage', entity='announcements', section=section_id))
    return panel('Announcements', ''.join(items) or '<p class="panel-note">No announcements yet.</p>',
                 action, 'announcements')


def overview(request):
    db, user = request.db, request.user
    courses = get_sections(db, user)
    assignments = get_student_assignments(db, user['UserID'])
    timestamp = now()
    upcoming = [row for row in assignments if row['DueDate'] >= timestamp and row['Status'] in (None, 'Missing')][:4]
    course_rows = []
    for index, row in enumerate(courses):
        target = f'/courses.html#section-{row["SectionID"]}'
        course_rows.append(
            f'<a class="course-row" href="{target}">{course_icon(row, index)}<div>'
            f'<h3>{h(row["CourseName"])}</h3><p>{h(row["CourseCode"])} · {h(row["Instructor"])}</p></div>'
            '<span class="row-arrow" aria-hidden="true">↗</span></a>'
        )
    assignment_rows = []
    for row in upcoming:
        assignment_rows.append(
            f'<a class="due-row" href="/assignments.html#assignment-{row["AssignID"]}">{date_block(row["DueDate"])}'
            f'<div><h3>{h(row["Title"])}</h3><p>{h(row["CourseCode"])} · {h(pretty_date(row["DueDate"]))}</p></div></a>'
        )
    course_rows.append(f'<div class="panel-note">{len(courses)} enrolled sections · {sum(r["Credits"] for r in courses)} credits</div>')
    if not upcoming:
        assignment_rows.append('<p class="panel-note">No upcoming work to submit.</p>')
    today = date.today()
    day_label = f'{today:%A, %B} {today.day}'
    body = heading(f'Welcome, {user["FirstName"]}', day_label)
    body += '<div class="overview-layout">' + panel('Your courses', ''.join(course_rows), link('View all', '/courses.html'))
    body += panel('Up next', ''.join(assignment_rows), link('View all', '/assignments.html')) + '</div>'
    body += announcements(db, user)
    return request.page('Overview', body)


def courses_page(request):
    db, user = request.db, request.user
    courses = get_sections(db, user)
    sections = []
    for index, row in enumerate(courses):
        section_id = row['SectionID']
        meetings = table(('Day', 'Time', 'Location'),
                         [[h(value) for value in item] for item in schedule(db, section_id)])
        filters = url('/assignments.html', section=section_id)
        credits_badge = badge(f"{row['Credits']} credits")
        sections.append(
            f'<details class="course-detail" id="section-{section_id}"><summary>{course_icon(row, index)}'
            f'<div><h3>{h(row["CourseName"])}</h3><p>{h(section_label(row))} · {h(row["Instructor"])}</p></div>'
            f'{credits_badge}</summary><div class="detail-body">'
            f'<p>{h(row["CourseDesc"])}</p>{meetings}<div class="form-actions">'
            f'{link("View assignments →", filters)}</div></div></details>'
        )
    items = ''.join(sections) or '<p class="panel-note">You are not enrolled in any sections.</p>'
    return request.page('My courses', heading('My courses', 'View your enrolled sections and class schedules.')
                        + panel('Enrolled sections', items))


def assignments_page(request):
    db, user = request.db, request.user
    rows = get_student_assignments(db, user['UserID'])
    requested = request.query.get('section')
    if requested:
        _, section = select_section(request, requested)
        rows = [row for row in rows if row['SectionID'] == section['SectionID']]
    items = []
    for row in rows:
        label = row['Status'] or ('Missing' if now() > row['DueDate'] else 'Not submitted')
        if row['Grade'] is not None:
            label = f'{row["Grade"]:g} / {row["MaxGrade"]:g} points'
        style = 'orange' if label in ('Missing', 'Late') else 'neutral'
        links = []
        if row['FileURL'] and valid_web_url(row['FileURL']):
            links.append(link('Open submitted file', row['FileURL']))
        if row['Grade'] is None:
            if row['SubmitDate']:
                links.append(link('Edit submission', url('/submission', assignment=row['AssignID']), 'button-outline'))
                links.append(link('Delete submission', url('/submission', assignment=row['AssignID'], remove=1), 'button-outline'))
            else:
                links.append(link('Submit work', url('/submission', assignment=row['AssignID']), 'button'))
        suffix = f'<p>Submitted {h(pretty_date(row["SubmitDate"]))}</p>' if row['SubmitDate'] else ''
        items.append(
            f'<details class="assignment-detail" id="assignment-{row["AssignID"]}"><summary>{date_block(row["DueDate"])}'
            f'<div><h3>{h(row["Title"])}</h3><p>{h(row["CourseCode"])} · {row["MaxGrade"]:g} points · '
            f'Due {h(pretty_date(row["DueDate"]))}</p></div>{badge(label, style)}</summary>'
            f'<div class="detail-body"><p>{h(row["Desc"])}</p><p>Status · {h(label)}</p>{suffix}'
            f'<div class="inline-actions">{"".join(links)}</div></div></details>'
        )
    notices = {'saved': 'Submission saved.', 'deleted': 'Submission deleted.'}
    result = status(notices.get(request.query.get('result')))
    all_link = link('All assignments', '/assignments.html') if requested else ''
    items = ''.join(items) or '<p class="panel-note">No assignments found.</p>'
    return request.page('Assignments', heading('Assignments', 'View coursework, deadlines, and submissions.')
                        + result + panel('Coursework', items, all_link))


def student_submission(request):
    values = request.form if request.post else request.query
    assignment_id = positive_id(values.get('assignment'))
    deleting = values.get('remove') == '1'
    student_id = request.user['UserID']
    rows = get_student_assignments(request.db, student_id)
    row = next((item for item in rows if item['AssignID'] == assignment_id), None)
    if row is None:
        raise PageError(404, 'This assignment is unavailable in your workspace.')
    if row['Grade'] is not None:
        raise PageError(403, 'A graded submission can only be changed after its grade has been removed.')
    if deleting and not row['SubmitDate']:
        raise PageError(404, 'There is no submission to delete.')
    back = f'/assignments.html#assignment-{assignment_id}'
    error = ''
    if request.post:
        try:
            if deleting:
                request.db.execute('DELETE FROM SUBMISSION WHERE SubmissionID = ?', (row['SubmissionID'],))
            else:
                data = read_values(request.db, (Field('FileURL', 'File URL', 'url', 255),), request.form, row['SectionID'])
                timestamp = now()
                state = 'Late' if timestamp > row['DueDate'] else 'Submitted'
                request.db.execute('''
                    INSERT INTO SUBMISSION (AssignID, StudentID, SubmitDate, FileURL, Status)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT (AssignID, StudentID) DO UPDATE SET
                        SubmitDate = excluded.SubmitDate, FileURL = excluded.FileURL, Status = excluded.Status
                ''', (assignment_id, student_id, timestamp, data['FileURL'], state))
        except FormError as exc:
            error = str(exc)
        except sqlite3.IntegrityError:
            error = 'This submission could not be changed. Refresh the assignment and try again.'
        if not error:
            result = 'deleted' if deleting else 'saved'
            return request.redirect(f'/assignments.html?result={result}#assignment-{assignment_id}')
    fields = csrf(request.token) + hidden('assignment', assignment_id)
    if deleting:
        title = 'Delete submission'
        fields += hidden('remove', 1) + '<p>Delete your submission for this assignment?</p>'
    else:
        title = 'Edit submission' if row['SubmitDate'] else 'Submit work'
        fields += field('FileURL', 'File URL', request.form.get('FileURL', row['FileURL'] or ''), 'url')
    controls = button(title if deleting else 'Save submission', 'button-danger' if deleting else 'button')
    form = (f'<form class="form-body" method="post" action="/submission">{fields}'
            f'<div class="form-actions">{controls}{link("Cancel", back)}</div></form>')
    return request.page(title, heading(title, row['Title']) + status(error, True) + panel(title, form),
                        422 if error else 200)


def letter_and_points(row):
    if not row['Possible']:
        return '—', None
    earned = 100 * row['Earned'] / row['Possible']
    bands = [(93, 'A', 4), (90, 'A−', 3.7), (87, 'B+', 3.3), (83, 'B', 3.0),
             (80, 'B−', 2.7), (77, 'C+', 2.3), (73, 'C', 2.0), (70, 'C−', 1.7),
             (60, 'D', 1.0), (0, 'F', 0)]
    return next((letter, points) for threshold, letter, points in bands if earned >= threshold)


def student_records(request):
    db, student_id = request.db, request.user['UserID']
    result = performance(db, student_id=student_id)
    rows, points_sum, credits, attended, counted = [], 0, 0, 0, 0
    for row in result:
        letter, points = letter_and_points(row)
        if points is not None:
            points_sum += points * row['Credits']
            credits += row['Credits']
        attended += row['Attended']
        counted += row['Counted']
        rows.append([
            f'<strong>{h(row["CourseName"])}</strong><small>{h(section_label(row))}</small>',
            badge(letter), h(score(row['Earned'], row['Possible'])), str(row['GradedCount']),
            h(f'{row["Attended"]} / {row["Counted"]}' if row['Counted'] else '—'),
        ])
    gpa = f'{points_sum / credits:.2f}' if credits else '—'
    summary = (f'<div class="record-summary"><span>Current GPA estimate <strong>{gpa}</strong></span>'
               f'<span>Overall attendance <strong>{score(attended, counted)}</strong></span></div>')
    grades = [(row['CourseCode'], row['Title'], f'{row["Grade"]:g} / {row["MaxGrade"]:g}', row['Status'])
              for row in get_student_assignments(db, student_id) if row['Grade'] is not None]
    attendance = db.execute('''
        SELECT c.CourseCode, s.SectionCode, a.AttendDate, a.Status
        FROM ATTENDANCE a JOIN SECTION s USING (SectionID) JOIN COURSE c USING (CourseID)
        WHERE a.StudentID = ? ORDER BY a.AttendDate DESC, c.CourseCode
    ''', (student_id,)).fetchall()
    body = heading('Academic records', 'Review grades and attendance across your enrolled sections.') + summary
    body += panel('Course performance', table(('Course', 'Grade', 'Score', 'Graded work', 'Attendance'), rows))
    body += panel('Assignment grades', table(('Course', 'Assignment', 'Points', 'Submission'),
                                             [[h(value) for value in row] for row in grades]))
    body += panel('Attendance history', table(('Course', 'Section', 'Date', 'Status'), [
        [h(row['CourseCode']), h(row['SectionCode']), h(pretty_date(row['AttendDate'])),
         badge(row['Status'], 'orange' if row['Status'] in ('Late', 'Absent') else '')] for row in attendance
    ]))
    return request.page('Academic records', body)


def teacher_page(request):
    db, user = request.db, request.user
    sections, section = select_section(request, request.query.get('section'))
    body = heading(f'Hello, {user["FirstName"]}', 'View your sections, rosters, and coursework.')
    if section is None:
        return request.page('Teacher overview', body + panel('Your sections', '<p class="panel-note">No assigned sections.</p>'))
    section_id = section['SectionID']
    body += panel('Your sections', section_filter('/teacher.html', sections, section))
    body += f'<div class="portal-subnav">{manage_links(TEACHER_ENTITIES, section)}</div>'
    roster = performance(db, section_id=section_id)
    body += panel(section['CourseName'],
                  table(('Day', 'Time', 'Location'), [[h(value) for value in row] for row in schedule(db, section_id)]))
    roster_rows = [[f'<strong>{h(row["Student"])}</strong>', str(row['StudentID']), h(pretty_date(row['EnrollDate'])),
                    h(score(row['Earned'], row['Possible'])),
                    h(f'{row["Attended"]} / {row["Counted"]}' if row['Counted'] else '—')] for row in roster]
    body += panel('Student roster', table(('Student', 'ID', 'Enrolled', 'Grade', 'Attendance'), roster_rows,
                                          'No students are enrolled.'),
                  link('View section report', url('/reports.html', section=section_id)), 'roster')
    coursework = db.execute('''
        SELECT a.*, COUNT(CASE WHEN sub.Status <> 'Missing' THEN 1 END) AS SubmittedCount
        FROM ASSIGNMENT a LEFT JOIN SUBMISSION sub USING (AssignID)
        WHERE a.SectionID = ? GROUP BY a.AssignID ORDER BY a.DueDate
    ''', (section_id,)).fetchall()
    items = []
    for row in coursework:
        submitted_badge = badge(f"{row['SubmittedCount']} submitted", 'neutral')
        items.append(
            f'<details class="assignment-detail"><summary>{date_block(row["DueDate"])}<div>'
            f'<h3>{h(row["Title"])}</h3><p>{row["MaxGrade"]:g} points · Due {h(pretty_date(row["DueDate"]))}</p>'
            f'</div>{submitted_badge}</summary>'
            f'<div class="detail-body"><p>{h(row["Desc"])}</p>'
            f'{link("Review submissions", manage_url("submissions", section))}</div></details>'
        )
    body += panel('Current coursework', ''.join(items) or '<p class="panel-note">No assignments yet.</p>',
                  link('Manage assignments', manage_url('assignments', section)), 'coursework')
    body += announcements(db, user, section_id)
    return request.page('Teacher overview', body)


def admin_page(request):
    db = request.db
    directory = db.execute('SELECT Role, COUNT(*) AS Total FROM USER GROUP BY Role ORDER BY Role').fetchall()
    roles = {'Student': 'Students', 'Teacher': 'Teachers', 'Admin': 'Administrators'}
    people = table(('Role', 'Accounts'), [[h(roles[row['Role']]), str(row['Total'])] for row in directory])
    body = heading('Administrator workspace', 'Manage campus accounts, courses, sections, and academic records.')
    body += panel('Campus directory', people, link('Manage users', manage_url('users')))
    body += panel('Academic catalog', '<div class="form-body">' + manage_links(('departments', 'courses', 'sections')) + '</div>')
    sections = get_sections(db, request.user)
    rows = [[h(section_label(row)), h(row['CourseName']), h(row['Instructor']),
             link('Manage section records', manage_url('meetings', row))] for row in sections]
    body += panel('Course sections', table(('Section', 'Course', 'Instructor', 'Meetings and records'), rows),
                  link('Manage sections', manage_url('sections')))
    body += panel('Reports', '<div class="form-body">' + link('Run section search and performance reports', '/reports.html', 'button-outline') + '</div>')
    return request.page('Administrator overview', body)


def reports_page(request):
    db, user = request.db, request.user
    form = request.query
    section_search = any(name in form for name in ('course', 'semester', 'year'))
    search_result = ''
    rows = []
    error = ''
    semester = form.get('semester', '')
    term_year = form.get('year', '')
    course = form.get('course', '')
    if section_search:
        if len(course.strip()) > 24 or not course.strip():
            error = 'Enter a course code or numeric course ID.'
        elif semester not in TERMS or not term_year.isascii() or not term_year.isdecimal() or len(term_year) != 4 or not 1900 <= int(term_year) <= 2100:
            error = 'Choose a semester and enter a four-digit year from 1900 through 2100.'
        else:
            teacher = user['UserID'] if user['Role'] == 'Teacher' else None
            # All three search inputs are required, following the Assignment 5 query.
            rows = db.execute('''
                SELECT s.*, c.CourseCode, c.CourseName, u.FirstName || ' ' || u.LastName AS Instructor
                FROM SECTION s JOIN COURSE c USING (CourseID) JOIN USER u ON u.UserID = s.TeacherID
                WHERE (REPLACE(c.CourseCode, ' ', '') = ? COLLATE NOCASE OR CAST(c.CourseID AS TEXT) = ?)
                  AND s.Semester = ? AND s.Year = ? AND (? IS NULL OR s.TeacherID = ?)
                ORDER BY c.CourseCode, s.SectionCode
            ''', (course.strip().replace(' ', ''), course.strip(), semester, int(term_year), teacher, teacher)).fetchall()
            search_result = table(('Section', 'Course', 'Instructor', 'Report'), [
                [h(section_label(row)), h(row['CourseName']), h(row['Instructor']),
                 link('View performance', url('/reports.html', section=row['SectionID']) + '#performance')] for row in rows
            ], 'No matching sections.')
    search = (
        '<form class="form-body" action="/reports.html" method="get"><div class="form-grid">'
        + field('course', 'Course code or ID', course)
        + field('semester', 'Semester', semester or 'Fall', 'select', [(item, item) for item in TERMS])
        + field('year', 'Year', term_year or 2026, 'number')
        + f'</div><div class="form-actions">{button("Find sections")}</div></form>'
    )
    body = heading('Reports', 'Find sections and review student performance.')
    body += status(error, True) + panel('Section search', search + search_result)
    sections, section = select_section(request, form.get('section'))
    if section is not None:
        rows = performance(db, section_id=section['SectionID'])
        people = [[h(row['Student']), str(row['StudentID']), h(pretty_date(row['EnrollDate'])),
                   str(row['GradedCount']), h(score(row['Earned'], row['Possible'])),
                   h(f'{row["Attended"]} / {row["Counted"]}' if row['Counted'] else '—')] for row in rows]
        counted = sum(row['Counted'] for row in rows)
        attended = sum(row['Attended'] for row in rows)
        percentages = [100 * row['Earned'] / row['Possible'] for row in rows if row['Possible']]
        average = f'{sum(percentages) / len(percentages):.1f}%' if percentages else '—'
        summary = (f'<p class="panel-note">{len(rows)} enrolled · Average grade {average} · '
                   f'Attendance {score(attended, counted)}</p>')
        body += panel('Section performance', section_filter('/reports.html#performance', sections, section)
                      + summary + table(('Student', 'ID', 'Enrolled', 'Graded work', 'Score', 'Attendance'), people,
                                        'No students are enrolled.'), anchor='performance')
    return request.page('Reports', body, 422 if error else 200)
