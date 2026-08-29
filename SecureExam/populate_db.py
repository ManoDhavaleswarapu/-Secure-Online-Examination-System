import os
from PIL import Image
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash
from app import app, db
from models import User, Student, Exam, Question, StudentExam, Response, FaceVerification, CheatingLog, Result, Analytics

def populate():
    with app.app_context():
        print("Recreating database schema...")
        db.drop_all()
        db.create_all()

        print("Creating mock users...")
        # Common passwords hashed
        pwd_admin = generate_password_hash("admin123", method="scrypt")
        pwd_faculty = generate_password_hash("faculty123", method="scrypt")
        pwd_student = generate_password_hash("student123", method="scrypt")

        # 1. Admin
        admin = User(name="System Administrator", email="admin@example.com", password=pwd_admin, role="admin")
        db.session.add(admin)

        # 2. Faculty
        faculty = User(name="Dr. Sarah Connor", email="faculty@example.com", password=pwd_faculty, role="faculty")
        db.session.add(faculty)

        # 3. Students
        student1 = User(name="Alice Cooper", email="student@example.com", password=pwd_student, role="student")
        student2 = User(name="Bob Marley", email="student2@example.com", password=pwd_student, role="student")
        db.session.add_all([student1, student2])
        db.session.commit()

        # Student Profile links
        s_profile1 = Student(student_id=student1.id, department="CSE", year=3)
        s_profile2 = Student(student_id=student2.id, department="ECE", year=2)
        db.session.add_all([s_profile1, s_profile2])

        # Pre-register Alice Cooper's face to demonstrate a successful starting flow
        fv_alice = FaceVerification(student_id=student1.id, image_path="static/camera/face_alice.jpg", verified=True)
        # Pre-register Bob Marley's face too
        fv_bob = FaceVerification(student_id=student2.id, image_path="static/camera/face_bob.jpg", verified=True)
        db.session.add_all([fv_alice, fv_bob])
        db.session.commit()

        print("Creating examinations...")
        # Exam 1
        exam1 = Exam(
            title="Python Programming Midterm",
            subject="Python Core Concepts",
            date=(datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d"),
            duration=45,
            is_published=True
        )
        # Exam 2
        exam2 = Exam(
            title="Web Design Final Assessment",
            subject="Web Technologies",
            date=(datetime.now() + timedelta(days=5)).strftime("%Y-%m-%d"),
            duration=60,
            is_published=True
        )
        db.session.add_all([exam1, exam2])
        db.session.commit()

        print("Adding questions...")
        # Questions for Exam 1 (Python)
        q1_1 = Question(
            exam_id=exam1.exam_id,
            type="MCQ",
            question="What is the correct file extension for Python source files?",
            option1=".py",
            option2=".python",
            option3=".pyt",
            option4=".pyw",
            answer="1"
        )
        q1_2 = Question(
            exam_id=exam1.exam_id,
            type="MCQ",
            question="Which of the following built-in data types is mutable in Python?",
            option1="Tuple",
            option2="String",
            option3="List",
            option4="Integer",
            answer="3"
        )
        q1_3 = Question(
            exam_id=exam1.exam_id,
            type="True/False",
            question="Python is a compiled language that does not require an interpreter.",
            answer="False"
        )
        q1_4 = Question(
            exam_id=exam1.exam_id,
            type="Short Answer",
            question="Explain the primary difference between a list and a tuple in Python.",
            answer="Lists are mutable and declared using square brackets. Tuples are immutable and declared using parentheses."
        )
        db.session.add_all([q1_1, q1_2, q1_3, q1_4])

        # Questions for Exam 2 (Web Tech)
        q2_1 = Question(
            exam_id=exam2.exam_id,
            type="MCQ",
            question="Which HTML element is used to reference external JavaScript scripts?",
            option1="<script>",
            option2="<js>",
            option3="<javascript>",
            option4="<link>",
            answer="1"
        )
        q2_2 = Question(
            exam_id=exam2.exam_id,
            type="MCQ",
            question="What does CSS stand for in web development terminology?",
            option1="Computer Style Sheets",
            option2="Creative Style Sheets",
            option3="Cascading Style Sheets",
            option4="Colorful Style Sheets",
            answer="3"
        )
        q2_3 = Question(
            exam_id=exam2.exam_id,
            type="True/False",
            question="JavaScript can only be executed in web browsers and not server-side.",
            answer="False"
        )
        q2_4 = Question(
            exam_id=exam2.exam_id,
            type="Short Answer",
            question="Explain the purpose and function of CSS media queries.",
            answer="Media queries enable responsive design by applying custom styles based on viewport dimensions, screen sizes, or device resolution."
        )
        db.session.add_all([q2_1, q2_2, q2_3, q2_4])
        db.session.commit()

        print("Adding sample completions & grades for Bob Marley (student2) to populate charts...")
        # Bob Marley takes Exam 1
        se_bob = StudentExam(
            student_id=student2.id,
            exam_id=exam1.exam_id,
            start_time=datetime.utcnow() - timedelta(minutes=40),
            end_time=datetime.utcnow() - timedelta(minutes=15)
        )
        db.session.add(se_bob)
        db.session.commit()

        # Responses for Bob Marley
        r1 = Response(student_id=student2.id, question_id=q1_1.question_id, answer="1", score=1.0, feedback="Correct answer (+1)")
        r2 = Response(student_id=student2.id, question_id=q1_2.question_id, answer="3", score=1.0, feedback="Correct answer (+1)")
        r3 = Response(student_id=student2.id, question_id=q1_3.question_id, answer="False", score=1.0, feedback="Correct answer (+1)")
        
        # Short answer needs grading
        r4 = Response(
            student_id=student2.id, 
            question_id=q1_4.question_id, 
            answer="Lists are mutable so they can change. Tuples are immutable and cannot be changed.", 
            score=0.8, 
            feedback="Suggested by Local keyword grader. Good mutability explanation, but missed brackets syntax."
        )
        db.session.add_all([r1, r2, r3, r4])
        db.session.commit()

        # Cheating logs for Bob Marley
        log1 = CheatingLog(student_id=student2.id, exam_id=exam1.exam_id, time=datetime.utcnow() - timedelta(minutes=35), event="Looking away from screen detected!")
        log2 = CheatingLog(student_id=student2.id, exam_id=exam1.exam_id, time=datetime.utcnow() - timedelta(minutes=30), event="No face visible in camera feed!")
        db.session.add_all([log1, log2])
        db.session.commit()

        # Overall result for Bob Marley
        result_bob = Result(
            student_id=student2.id,
            exam_id=exam1.exam_id,
            marks=3.8,
            percentage=95.0,
            status="Pass"
        )
        db.session.add(result_bob)
        db.session.commit()

        # Generate some mock entries for other students to populate Marks curve
        # Alice Cooper takes Exam 1
        se_alice = StudentExam(
            student_id=student1.id,
            exam_id=exam1.exam_id,
            start_time=datetime.utcnow() - timedelta(minutes=30),
            end_time=datetime.utcnow() - timedelta(minutes=10)
        )
        db.session.add(se_alice)
        db.session.commit()

        ar1 = Response(student_id=student1.id, question_id=q1_1.question_id, answer="1", score=1.0, feedback="Correct answer (+1)")
        ar2 = Response(student_id=student1.id, question_id=q1_2.question_id, answer="2", score=0.0, feedback="Incorrect answer")
        ar3 = Response(student_id=student1.id, question_id=q1_3.question_id, answer="True", score=0.0, feedback="Incorrect answer")
        ar4 = Response(student_id=student1.id, question_id=q1_4.question_id, answer="I do not know.", score=0.0, feedback="Incorrect or blank content.")
        db.session.add_all([ar1, ar2, ar3, ar4])
        db.session.commit()

        result_alice = Result(
            student_id=student1.id,
            exam_id=exam1.exam_id,
            marks=1.0,
            percentage=25.0,
            status="Fail"
        )
        db.session.add(result_alice)
        db.session.commit()

        # Update Analytics table
        avg_score = (95.0 + 25.0) / 2.0
        high_score = 95.0
        low_score = 25.0
        anal = Analytics(exam_id=exam1.exam_id, average=avg_score, highest=high_score, lowest=low_score)
        db.session.add(anal)
        db.session.commit()

        # Save blank images for local face mocks to prevent load errors
        try:
            # We can create a dummy 100x100 white pixel face profile image
            img_alice = Image.new('RGB', (120, 120), color = 'white')
            img_bob = Image.new('RGB', (120, 120), color = 'gray')
            img_alice.save(os.path.join(app.root_path, 'static', 'camera', 'face_alice.jpg'))
            img_bob.save(os.path.join(app.root_path, 'static', 'camera', 'face_bob.jpg'))
        except Exception as e:
            print("Failed to save dummy webcam JPGs (not critical):", e)

        print("Database populated successfully!")

if __name__ == "__main__":
    populate()
