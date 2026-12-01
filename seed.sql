INSERT INTO DEPARTMENT VALUES (1, 'Computer Science', 'Tech Building, Room 100');
INSERT INTO COURSE VALUES
    (4349, 1, 'Advanced Algorithm Design and Analysis', 'Study algorithm design, dynamic programming, graph algorithms, and computational complexity.', 'CS 4349', 3),
    (3354, 1, 'Software Engineering', 'Explore requirements, software design, development, and testing.', 'CS 3354', 3),
    (4347, 1, 'Database Systems', 'Learn relational database design, SQL, normalization, and transaction management.', 'CS 4347', 3);
INSERT INTO SECTION VALUES
    (101, 4347, 2001, 'Fall', 2026, 'A'),
    (102, 4349, 2001, 'Fall', 2026, 'A'),
    (103, 3354, 2002, 'Fall', 2026, 'B');
INSERT INTO SECTION_MEETING VALUES
    (1, 101, 'Monday', '11:00', '12:30', 'Arts Building, Studio 3'),
    (2, 101, 'Friday', '11:00', '12:30', 'Arts Building, Studio 3'),
    (3, 102, 'Monday', '09:00', '10:30', 'Tech Building, Room 204'),
    (4, 102, 'Wednesday', '09:00', '10:30', 'Tech Building, Room 204'),
    (5, 103, 'Tuesday', '09:00', '10:30', 'Science Building, Room 302'),
    (6, 103, 'Thursday', '09:00', '10:30', 'Science Building, Room 302');
INSERT INTO ENROLLMENT (StudentID, SectionID, EnrollDate) VALUES
    (1001, 101, '2026-08-24'), (1001, 102, '2026-08-24'), (1001, 103, '2026-08-24'),
    (1002, 101, '2026-08-24'), (1002, 102, '2026-08-24'), (1003, 101, '2026-08-25'),
    (1004, 102, '2026-08-25');
INSERT INTO ASSIGNMENT VALUES
    (1, 101, 'Database Normalization & SQL', 'Normalize the enrollment schema through third normal form and include five SQL queries.', '2026-11-20T23:59', 100),
    (2, 102, 'Dynamic Programming Problem Set', 'Define the states and recurrence relations for longest common subsequence and 0/1 knapsack.', '2026-11-15T23:59', 100),
    (3, 103, 'Final Project Report', 'Document your requirements, architecture, and testing results.', '2026-11-18T23:59', 100),
    (4, 101, 'CampusHub Phase 4 Demo', 'Prepare a walkthrough of your CRUD operations and database reports.', '2026-12-03T23:59', 30),
    (5, 102, 'Exam Review Questions', 'Write a short explanation of each design technique from the review.', '2026-12-04T23:59', 20);
INSERT INTO SUBMISSION VALUES
    (1, 1, 1001, '2026-11-20T19:24', 'https://example.com/normalization.pdf', 'Submitted'),
    (2, 2, 1001, '2026-11-15T21:10', 'https://example.com/dynamic-programming.pdf', 'Submitted'),
    (3, 3, 1001, '2026-11-19T00:12', 'https://example.com/project-report.pdf', 'Late'),
    (4, 1, 1002, '2026-11-19T16:30', 'https://example.com/normalization-review.pdf', 'Submitted'),
    (5, 1, 1003, NULL, NULL, 'Missing');
INSERT INTO GRADE (SubmissionID, Grade) VALUES (1, 96), (2, 92), (3, 88), (4, 89);
INSERT INTO ATTENDANCE (StudentID, SectionID, AttendDate, Status) VALUES
    (1001, 101, '2026-11-16', 'Present'), (1001, 101, '2026-11-20', 'Present'),
    (1001, 101, '2026-11-23', 'Absent'), (1001, 102, '2026-11-18', 'Present'),
    (1001, 102, '2026-11-23', 'Late'), (1001, 103, '2026-11-19', 'Present'),
    (1001, 103, '2026-11-24', 'Excused'), (1002, 101, '2026-11-23', 'Late'),
    (1003, 101, '2026-11-23', 'Present');
INSERT INTO ANNOUNCEMENT (SectionID, Title, Message, PostDate) VALUES
    (101, 'Phase 4 demonstrations', 'Bring your team and be ready to demonstrate the portal and explain your database.', '2026-11-30T09:00'),
    (102, 'Final exam review', 'Bring one question from the dynamic programming unit to the next meeting.', '2026-11-25T10:00'),
    (103, 'Final report feedback', 'Project report scores are available in Academic records.', '2026-11-27T10:00');
