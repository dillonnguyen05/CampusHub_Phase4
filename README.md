# CampusHub Phase 4

CS 4347 · Team 12 · Student and Teacher Portal

## Run the portal

1. Open this folder in VS Code and open the integrated terminal.
2. Run `python3 app.py` with Python 3.11 or newer.
3. In your browser, open [http://127.0.0.1:8000/](http://127.0.0.1:8000/).

Python creates and seeds `campushub.sqlite3` on the first run. Changes persist across restarts. The server uses Python's standard library, with parameterized SQLite queries like Assignment 5. No packages or separate database server are required. If port 8000 is already in use, run `python3 app.py --port 8001` and open the address printed in the terminal. Pass `--db demo.sqlite3` to use a separate database for a practice run.

The sign-in page has one-click demo buttons. You can also use the following fictional accounts with the password `campus-demo`.

| Workspace | Email |
| --- | --- |
| Student | `student@campus.example` |
| Teacher | `teacher@campus.example` |
| Administrator | `admin@campus.example` |

## What each workspace can do

| Workspace | Features |
| --- | --- |
| Student | View enrolled courses, schedules, assignments, grades, attendance, and announcements. Submit a file URL, then edit or delete the submission before it is graded. |
| Teacher | View assigned sections and rosters, review submissions, and create, read, update, or delete assignments, grades, attendance, and announcements for those sections. |
| Administrator | Manage users, departments, courses, sections, meetings, enrollments, assignments, submissions, grades, attendance, and announcements. |
| Reports | Teachers can search and report on assigned sections. Administrators can report on all sections. Search uses course code or ID, semester, and year. The performance report shows each student's graded score and attendance. |

The reports calculate score from total points earned divided by total possible points for graded assignments. Attendance includes Present and Late in the numerator and excludes Excused from the denominator. The student page shows a credit-weighted GPA estimate using the portal's grade scale.

## Phase 4 demonstration

1. **Administrator** — Open **Course sections → Manage section records** for CS 4347. Show its individual meeting rows and enrollment roster. Open **Reports** and search for `CS4347`, **Fall**, `2026`. Change the semester to **Spring** to demonstrate an exact-match search.
2. **Teacher** — Open **Assignments** for CS 4347 and add a short demo assignment. Edit its title or due date. Publish an announcement for the same section and show how the roster comes from enrollments.
3. **Student** — Open the assignment created by the teacher. Expand the card and submit `https://example.com/demo.pdf`. Show the section's announcement. The file URL is used for this demo submission.
4. **Teacher** — Open **Submissions** to show that the student's submission persisted. Open **Grades → Add grade**, select the demo assignment and Avery Chen, then try a grade above the assignment maximum. After the validation message, save a valid grade and record attendance. Open **Reports** and verify the updated results.
5. **Student** — Open **Academic records** to show the grade and attendance. To demonstrate deletion, return as the teacher and delete the demo grade, then return as the student and delete the demo submission. The teacher can now delete the demo assignment.
6. **Schema and team participation** — Have team members split the walkthrough across the three workspaces, reports, and schema. Show the normalized schema and explain how foreign keys retain the relationship between enrollments, submissions, and grades.

## Database design

`schema.sql` implements the 11 relations from Phases 2 and 3. It follows the detailed Phase 3 normalization of `ANNOUNCEMENT` on page 7 of Task A. The instructor is joined from `SECTION` using `SectionID`. The course code, credits, and section code fields support the original portal display and section search. The course and section keep their integer primary keys.

SQLite foreign keys, unique keys, and checks enforce the relationships described in the earlier phases. The application creates a section and its first meeting in one transaction. The last meeting can be removed by deleting its section after dependent records are cleared. Record links such as the student and assignment on an existing submission stay fixed when editing that record.
