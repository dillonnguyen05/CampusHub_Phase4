PRAGMA foreign_keys = ON;

CREATE TABLE USER (
    UserID INTEGER PRIMARY KEY,
    FirstName TEXT NOT NULL CHECK (length(trim(FirstName)) BETWEEN 1 AND 50),
    LastName TEXT NOT NULL CHECK (length(trim(LastName)) BETWEEN 1 AND 50),
    Email TEXT NOT NULL COLLATE NOCASE UNIQUE,
    Password TEXT NOT NULL,
    Role TEXT NOT NULL CHECK (Role IN ('Student', 'Teacher', 'Admin'))
);

CREATE TABLE DEPARTMENT (
    DeptID INTEGER PRIMARY KEY,
    DeptName TEXT NOT NULL COLLATE NOCASE UNIQUE,
    OfficeLocation TEXT
);

-- CourseCode, Credits, and SectionCode support the supplied portal views.
CREATE TABLE COURSE (
    CourseID INTEGER PRIMARY KEY,
    DeptID INTEGER NOT NULL REFERENCES DEPARTMENT(DeptID) ON DELETE RESTRICT,
    CourseName TEXT NOT NULL,
    CourseDesc TEXT,
    CourseCode TEXT NOT NULL COLLATE NOCASE UNIQUE,
    Credits INTEGER NOT NULL CHECK (Credits BETWEEN 0 AND 12)
);

CREATE TABLE SECTION (
    SectionID INTEGER PRIMARY KEY,
    CourseID INTEGER NOT NULL REFERENCES COURSE(CourseID) ON DELETE RESTRICT,
    TeacherID INTEGER NOT NULL REFERENCES USER(UserID) ON DELETE RESTRICT,
    Semester TEXT NOT NULL CHECK (Semester IN ('Spring', 'Summer', 'Fall')),
    Year INTEGER NOT NULL CHECK (Year BETWEEN 1900 AND 2100),
    SectionCode TEXT NOT NULL COLLATE NOCASE,
    UNIQUE (CourseID, Semester, Year, SectionCode)
);

CREATE TABLE SECTION_MEETING (
    MeetingID INTEGER PRIMARY KEY,
    SectionID INTEGER NOT NULL REFERENCES SECTION(SectionID) ON DELETE CASCADE,
    DayOfWeek TEXT NOT NULL CHECK (DayOfWeek IN (
        'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'
    )),
    StartTime TEXT NOT NULL,
    EndTime TEXT NOT NULL CHECK (EndTime > StartTime),
    Location TEXT,
    UNIQUE (SectionID, DayOfWeek, StartTime)
);

CREATE TABLE ENROLLMENT (
    EnrollID INTEGER PRIMARY KEY,
    StudentID INTEGER NOT NULL REFERENCES USER(UserID) ON DELETE RESTRICT,
    SectionID INTEGER NOT NULL REFERENCES SECTION(SectionID) ON DELETE RESTRICT,
    EnrollDate TEXT NOT NULL,
    UNIQUE (StudentID, SectionID)
);

CREATE TABLE ASSIGNMENT (
    AssignID INTEGER PRIMARY KEY,
    SectionID INTEGER NOT NULL REFERENCES SECTION(SectionID) ON DELETE RESTRICT,
    Title TEXT NOT NULL,
    "Desc" TEXT,
    DueDate TEXT NOT NULL,
    MaxGrade REAL NOT NULL CHECK (MaxGrade BETWEEN 0 AND 9999.99)
);

CREATE TABLE SUBMISSION (
    SubmissionID INTEGER PRIMARY KEY,
    AssignID INTEGER NOT NULL REFERENCES ASSIGNMENT(AssignID) ON DELETE RESTRICT,
    StudentID INTEGER NOT NULL REFERENCES USER(UserID) ON DELETE RESTRICT,
    SubmitDate TEXT,
    FileURL TEXT,
    Status TEXT NOT NULL DEFAULT 'Missing' CHECK (Status IN ('Submitted', 'Late', 'Missing')),
    UNIQUE (AssignID, StudentID),
    CHECK (
        (Status = 'Missing' AND SubmitDate IS NULL AND FileURL IS NULL)
        OR (Status IN ('Submitted', 'Late') AND SubmitDate IS NOT NULL)
    )
);

CREATE TABLE GRADE (
    GradeID INTEGER PRIMARY KEY,
    SubmissionID INTEGER NOT NULL UNIQUE REFERENCES SUBMISSION(SubmissionID) ON DELETE RESTRICT,
    Grade REAL NOT NULL CHECK (Grade >= 0)
);

CREATE TABLE ATTENDANCE (
    AttendID INTEGER PRIMARY KEY,
    StudentID INTEGER NOT NULL REFERENCES USER(UserID) ON DELETE RESTRICT,
    SectionID INTEGER NOT NULL REFERENCES SECTION(SectionID) ON DELETE RESTRICT,
    AttendDate TEXT NOT NULL,
    Status TEXT NOT NULL CHECK (Status IN ('Present', 'Absent', 'Late', 'Excused')),
    UNIQUE (StudentID, SectionID, AttendDate)
);

-- TeacherID is obtained through SECTION, as in the Phase 3 decomposition.
CREATE TABLE ANNOUNCEMENT (
    AnnounceID INTEGER PRIMARY KEY,
    SectionID INTEGER NOT NULL REFERENCES SECTION(SectionID) ON DELETE RESTRICT,
    Title TEXT NOT NULL,
    Message TEXT NOT NULL,
    PostDate TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX sections_by_teacher ON SECTION(TeacherID);
CREATE INDEX enrollments_by_section ON ENROLLMENT(SectionID, StudentID);
CREATE INDEX assignments_by_section ON ASSIGNMENT(SectionID, DueDate);
CREATE INDEX attendance_by_section ON ATTENDANCE(SectionID, AttendDate);
CREATE INDEX announcements_by_section ON ANNOUNCEMENT(SectionID, PostDate);

CREATE TRIGGER last_section_meeting BEFORE DELETE ON SECTION_MEETING
WHEN EXISTS (SELECT 1 FROM SECTION WHERE SectionID = OLD.SectionID)
 AND (SELECT COUNT(*) FROM SECTION_MEETING WHERE SectionID = OLD.SectionID) = 1
BEGIN
    SELECT RAISE(ABORT, 'A section needs at least one scheduled meeting.');
END;

CREATE TRIGGER keep_assignment_grade_valid BEFORE UPDATE OF MaxGrade ON ASSIGNMENT
WHEN EXISTS (
    SELECT 1 FROM SUBMISSION s JOIN GRADE g USING (SubmissionID)
    WHERE s.AssignID = OLD.AssignID AND g.Grade > NEW.MaxGrade
)
BEGIN
    SELECT RAISE(ABORT, 'The new maximum is below an existing grade.');
END;

CREATE TRIGGER protect_enrollment BEFORE DELETE ON ENROLLMENT
WHEN EXISTS (
    SELECT 1 FROM ATTENDANCE WHERE StudentID = OLD.StudentID AND SectionID = OLD.SectionID
) OR EXISTS (
    SELECT 1 FROM SUBMISSION s JOIN ASSIGNMENT a USING (AssignID)
    WHERE s.StudentID = OLD.StudentID AND a.SectionID = OLD.SectionID
)
BEGIN
    SELECT RAISE(ABORT, 'Remove this enrollment’s attendance and submission records before deleting it.');
END;

CREATE TRIGGER protect_user_role BEFORE UPDATE OF Role ON USER
WHEN NEW.Role <> OLD.Role AND (
    EXISTS (SELECT 1 FROM ENROLLMENT WHERE StudentID = OLD.UserID)
    OR EXISTS (SELECT 1 FROM SECTION WHERE TeacherID = OLD.UserID)
)
BEGIN
    SELECT RAISE(ABORT, 'Reassign this user’s sections or remove their enrollments before changing roles.');
END;

CREATE TRIGGER validate_section_teacher_insert BEFORE INSERT ON SECTION
WHEN NOT EXISTS (SELECT 1 FROM USER WHERE UserID = NEW.TeacherID AND Role = 'Teacher')
BEGIN
    SELECT RAISE(ABORT, 'Choose an account with the Teacher role.');
END;

CREATE TRIGGER validate_section_teacher_update BEFORE UPDATE OF TeacherID ON SECTION
WHEN NOT EXISTS (SELECT 1 FROM USER WHERE UserID = NEW.TeacherID AND Role = 'Teacher')
BEGIN
    SELECT RAISE(ABORT, 'Choose an account with the Teacher role.');
END;

CREATE TRIGGER validate_enrollment_student BEFORE INSERT ON ENROLLMENT
WHEN NOT EXISTS (SELECT 1 FROM USER WHERE UserID = NEW.StudentID AND Role = 'Student')
BEGIN
    SELECT RAISE(ABORT, 'Choose an account with the Student role.');
END;

CREATE TRIGGER validate_submission_enrollment BEFORE INSERT ON SUBMISSION
WHEN NOT EXISTS (
    SELECT 1 FROM ASSIGNMENT a JOIN ENROLLMENT e USING (SectionID)
    WHERE a.AssignID = NEW.AssignID AND e.StudentID = NEW.StudentID
)
BEGIN
    SELECT RAISE(ABORT, 'The student is not enrolled in this assignment’s section.');
END;

CREATE TRIGGER validate_attendance_enrollment BEFORE INSERT ON ATTENDANCE
WHEN NOT EXISTS (
    SELECT 1 FROM ENROLLMENT WHERE SectionID = NEW.SectionID AND StudentID = NEW.StudentID
)
BEGIN
    SELECT RAISE(ABORT, 'The student is not enrolled in this section.');
END;

CREATE TRIGGER validate_new_grade BEFORE INSERT ON GRADE
WHEN EXISTS (
    SELECT 1 FROM SUBMISSION sub JOIN ASSIGNMENT a USING (AssignID)
    WHERE sub.SubmissionID = NEW.SubmissionID
      AND (NEW.Grade > a.MaxGrade OR (sub.Status = 'Missing' AND NEW.Grade <> 0))
)
BEGIN
    SELECT RAISE(ABORT, 'Grade must be within the assignment maximum. Missing work can receive zero.');
END;

CREATE TRIGGER validate_changed_grade BEFORE UPDATE OF Grade ON GRADE
WHEN EXISTS (
    SELECT 1 FROM SUBMISSION sub JOIN ASSIGNMENT a USING (AssignID)
    WHERE sub.SubmissionID = NEW.SubmissionID
      AND (NEW.Grade > a.MaxGrade OR (sub.Status = 'Missing' AND NEW.Grade <> 0))
)
BEGIN
    SELECT RAISE(ABORT, 'Grade must be within the assignment maximum. Missing work can receive zero.');
END;
