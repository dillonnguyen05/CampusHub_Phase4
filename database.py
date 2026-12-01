"""SQLite setup and the queries shared by the portal workspaces."""
from contextlib import closing
from datetime import datetime
import hashlib
from hmac import compare_digest
from pathlib import Path
import secrets
import sqlite3

ROOT = Path(__file__).resolve().parent
DAYS = ('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday')
TERMS = ('Spring', 'Summer', 'Fall')
ROLES = ('Student', 'Teacher', 'Admin')
ATTENDANCE = ('Present', 'Absent', 'Late', 'Excused')
DEMO_PASSWORD = 'campus-demo'
DEMO_EMAILS = {
    'Student': 'student@campus.example',
    'Teacher': 'teacher@campus.example',
    'Admin': 'admin@campus.example',
}
DEMO_USERS = [
    (1001, 'Avery', 'Chen', DEMO_EMAILS['Student'], 'Student'),
    (1002, 'Jamie', 'Rivera', 'jamie@campus.example', 'Student'),
    (1003, 'Taylor', 'Brooks', 'taylor@campus.example', 'Student'),
    (1004, 'Jordan', 'Lee', 'jordan@campus.example', 'Student'),
    (2001, 'Sarah', 'Wilson', DEMO_EMAILS['Teacher'], 'Teacher'),
    (2002, 'Morgan', 'Patel', 'morgan@campus.example', 'Teacher'),
    (3001, 'Olivia', 'Scott', DEMO_EMAILS['Admin'], 'Admin'),
]


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), 210_000)
    return f'{salt}:{digest.hex()}'


def check_password(password, saved):
    salt = saved.split(':', 1)[0]
    return compare_digest(password_hash(password, salt), saved)


def connect(path):
    db = sqlite3.connect(path, timeout=5)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys = ON')
    return db


def execute_file(db, name):
    # Keep schema and sample data in the same transaction, including DDL.
    statement = ''
    for line in (ROOT / name).read_text().splitlines(keepends=True):
        statement += line
        if sqlite3.complete_statement(statement):
            db.execute(statement)
            statement = ''
    if statement.strip():
        raise ValueError(f'Incomplete SQL in {name}')


def initialize(path):
    with closing(connect(path)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        if db.execute('PRAGMA user_version').fetchone()[0]:
            return
        execute_file(db, 'schema.sql')
        db.executemany(
            'INSERT INTO USER VALUES (?, ?, ?, ?, ?, ?)',
            [(uid, first, last, email, password_hash(DEMO_PASSWORD), role)
             for uid, first, last, email, role in DEMO_USERS],
        )
        execute_file(db, 'seed.sql')
        db.execute('PRAGMA user_version = 1')


def now():
    return datetime.now().isoformat(timespec='minutes')


def get_sections(db, user):
    query = '''
        SELECT s.*, c.CourseCode, c.CourseName, c.CourseDesc, c.Credits, c.DeptID, d.DeptName,
               u.FirstName || ' ' || u.LastName AS Instructor
        FROM SECTION s
        JOIN COURSE c USING (CourseID)
        JOIN DEPARTMENT d USING (DeptID)
        JOIN USER u ON u.UserID = s.TeacherID
    '''
    params = ()
    if user['Role'] == 'Student':
        query += ' JOIN ENROLLMENT e USING (SectionID) WHERE e.StudentID = ?'
        params = (user['UserID'],)
    elif user['Role'] == 'Teacher':
        query += ' WHERE s.TeacherID = ?'
        params = (user['UserID'],)
    return db.execute(query + '''
        ORDER BY Year DESC, CASE Semester WHEN 'Fall' THEN 1 WHEN 'Summer' THEN 2 ELSE 3 END,
                 CourseCode, SectionCode
    ''', params).fetchall()


def get_meetings(db, section_id):
    rows = db.execute(
        'SELECT * FROM SECTION_MEETING WHERE SectionID = ? ORDER BY StartTime', (section_id,)
    ).fetchall()
    return sorted(rows, key=lambda row: DAYS.index(row['DayOfWeek']))


def get_student_assignments(db, student_id):
    return db.execute('''
        SELECT a.*, c.CourseCode, sec.SectionCode, sec.Semester, sec.Year,
               u.FirstName || ' ' || u.LastName AS Instructor,
               sub.SubmissionID, sub.SubmitDate, sub.FileURL, sub.Status, g.Grade
        FROM ENROLLMENT e JOIN SECTION sec USING (SectionID) JOIN COURSE c USING (CourseID)
        JOIN USER u ON u.UserID = sec.TeacherID JOIN ASSIGNMENT a USING (SectionID)
        LEFT JOIN SUBMISSION sub ON sub.AssignID = a.AssignID AND sub.StudentID = e.StudentID
        LEFT JOIN GRADE g USING (SubmissionID)
        WHERE e.StudentID = ?
        ORDER BY a.DueDate, a.AssignID
    ''', (student_id,)).fetchall()


def announcement_rows(db, user, section_id=None):
    query = '''
        SELECT a.*, c.CourseCode, u.FirstName || ' ' || u.LastName AS Instructor
        FROM ANNOUNCEMENT a JOIN SECTION s USING (SectionID) JOIN COURSE c USING (CourseID)
        JOIN USER u ON u.UserID = s.TeacherID
    '''
    if user['Role'] == 'Student':
        query += ' JOIN ENROLLMENT e USING (SectionID) WHERE e.StudentID = ?'
        params = (user['UserID'],)
    else:
        # The caller has already resolved the section against the user's accessible sections.
        query += ' WHERE a.SectionID = ?'
        params = (section_id,)
    return db.execute(query + ' ORDER BY a.PostDate DESC, a.AnnounceID DESC', params).fetchall()


def performance(db, section_id=None, student_id=None):
    # Aggregate grades and attendance separately. Joining raw rows would multiply records.
    return db.execute('''
        WITH scores AS (
            SELECT a.SectionID, sub.StudentID, SUM(g.Grade) AS Earned,
                   SUM(a.MaxGrade) AS Possible, COUNT(*) AS GradedCount
            FROM ASSIGNMENT a JOIN SUBMISSION sub USING (AssignID) JOIN GRADE g USING (SubmissionID)
            GROUP BY a.SectionID, sub.StudentID
        ),
        attendance_totals AS (
            SELECT SectionID, StudentID,
                   SUM(CASE WHEN Status IN ('Present', 'Late') THEN 1 ELSE 0 END) AS Attended,
                   SUM(CASE WHEN Status <> 'Excused' THEN 1 ELSE 0 END) AS Counted
            FROM ATTENDANCE GROUP BY SectionID, StudentID
        )
        SELECT e.StudentID, e.EnrollDate, e.SectionID, c.CourseCode, c.CourseName, c.Credits,
               s.SectionCode, s.Semester, s.Year, u.FirstName || ' ' || u.LastName AS Student,
               sc.Earned, sc.Possible, COALESCE(sc.GradedCount, 0) AS GradedCount,
               COALESCE(t.Attended, 0) AS Attended, COALESCE(t.Counted, 0) AS Counted
        FROM ENROLLMENT e JOIN USER u ON u.UserID = e.StudentID JOIN SECTION s USING (SectionID)
        JOIN COURSE c USING (CourseID)
        LEFT JOIN scores sc ON sc.SectionID = e.SectionID AND sc.StudentID = e.StudentID
        LEFT JOIN attendance_totals t ON t.SectionID = e.SectionID AND t.StudentID = e.StudentID
        WHERE (? IS NULL OR e.SectionID = ?) AND (? IS NULL OR e.StudentID = ?)
        ORDER BY c.CourseCode, s.SectionCode, u.LastName, u.FirstName
    ''', (section_id, section_id, student_id, student_id)).fetchall()
