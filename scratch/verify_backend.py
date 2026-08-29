import os
import sys
import json
from datetime import datetime, time, timedelta

# Add current workspace root to PYTHONPATH
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import app, db
from models import User, Exam, Question, Result, Violation

def run_tests():
    print("=== STARTING BACKEND VERIFICATION ===")
    
    with app.app_context():
        # Clean up any leftover test data to prevent UNIQUE constraint errors
        User.query.filter(User.email.in_(['test_student@gmail.com', 'test_faculty@gmail.com'])).delete()
        Exam.query.filter(Exam.title.in_(['Active Test', 'Upcoming Test', 'Ended Test'])).delete()
        db.session.commit()
        print("[OK] Cleaned up previous test data.")
        
        # 1. Create a dummy Student and Faculty
        student = User(name='Test Student', email='test_student@gmail.com', password='hash', role='student')
        faculty = User(name='Test Faculty', email='test_faculty@gmail.com', password='hash', role='faculty')
        db.session.add(student)
        db.session.add(faculty)
        db.session.commit()
        print("[OK] Created Test Users successfully.")
        
        # 2. Test get_status() logic on Exam
        # Test Active Exam
        active_exam = Exam(
            title="Active Test",
            subject="Coding",
            date=datetime.now().strftime("%Y-%m-%d"),
            duration=30,
            start_time=(datetime.now() - timedelta(minutes=10)).time(),
            end_time=(datetime.now() + timedelta(minutes=20)).time(),
            status="published"
        )
        # Test Upcoming Exam
        upcoming_exam = Exam(
            title="Upcoming Test",
            subject="Coding",
            date=datetime.now().strftime("%Y-%m-%d"),
            duration=30,
            start_time=(datetime.now() + timedelta(minutes=10)).time(),
            end_time=(datetime.now() + timedelta(minutes=40)).time(),
            status="published"
        )
        # Test Ended Exam
        ended_exam = Exam(
            title="Ended Test",
            subject="Coding",
            date=datetime.now().strftime("%Y-%m-%d"),
            duration=30,
            start_time=(datetime.now() - timedelta(minutes=40)).time(),
            end_time=(datetime.now() - timedelta(minutes=10)).time(),
            status="published"
        )
        
        db.session.add_all([active_exam, upcoming_exam, ended_exam])
        db.session.commit()
        
        # Capture IDs to avoid DetachedInstanceError later
        student_id = student.id
        active_id = active_exam.id
        upcoming_id = upcoming_exam.id
        ended_id = ended_exam.id
        
        print("[OK] Created Active, Upcoming, and Ended exams.")
        print(f"  Active Exam status: {active_exam.get_status()} (Expected: active)")
        print(f"  Upcoming Exam status: {upcoming_exam.get_status()} (Expected: upcoming)")
        print(f"  Ended Exam status: {ended_exam.get_status()} (Expected: ended)")
        
        assert active_exam.get_status() == "active"
        assert upcoming_exam.get_status() == "upcoming"
        assert ended_exam.get_status() == "ended"
        
        # 3. Test Violation logging
        # Remove any existing violations for clean test
        Violation.query.filter_by(student_id=student_id).delete()
        db.session.commit()
        
        violation = Violation(
            student_id=student_id,
            exam_id=active_id,
            violation_type="face_mismatch",
            details="Test warning: face mismatch detected 3 times"
        )
        db.session.add(violation)
        db.session.commit()
        print("[OK] Created proctoring Violation entry successfully.")
        
        violations = Violation.query.filter_by(student_id=student_id).all()
        print(f"  Number of violations in DB for student: {len(violations)}")
        print(f"  Logged Violation Type: {violations[0].violation_type}")
        print(f"  Logged Violation Student Name: {violations[0].student.name}")
        print(f"  Logged Violation Exam Title: {violations[0].exam.title}")
        
        assert len(violations) >= 1
        assert violations[0].student.name == "Test Student"
        assert violations[0].exam.title == "Active Test"

    # 4. Test API routing using Flask test_client
    print("\n=== TESTING ROUTING AND ENDPOINTS ===")
    with app.test_client() as client:
        # Simulate log in by placing user_id in session
        with client.session_transaction() as sess:
            sess['_user_id'] = str(student_id)
            
        # Post a violation
        response = client.post(
            f'/report_violation/{active_id}',
            data=json.dumps({
                "violation_type": "tab_switch",
                "details": "Student switched tabs 3 times"
            }),
            content_type='application/json'
        )
        
        print(f"[OK] /report_violation response code: {response.status_code}")
        res_data = json.loads(response.data.decode('utf-8'))
        print(f"  Response JSON: {res_data}")
        assert response.status_code == 200
        assert res_data['status'] == 'success'
        
        # Verify violation was written to the DB
        with app.app_context():
            v_list = Violation.query.filter_by(student_id=student_id, violation_type="tab_switch").all()
            print(f"[OK] Verified that Violation was logged in the database (Count: {len(v_list)}).")
            assert len(v_list) >= 1

        # Clean up test users to keep DB clean
        with app.app_context():
            # Delete test student, faculty, exams, violations
            Violation.query.filter(Violation.exam_id.in_([active_id, upcoming_id, ended_id])).delete()
            User.query.filter(User.email.in_(['test_student@gmail.com', 'test_faculty@gmail.com'])).delete()
            Exam.query.filter(Exam.title.in_(['Active Test', 'Upcoming Test', 'Ended Test'])).delete()
            db.session.commit()
            print("[OK] Successfully cleaned up all test data from database.")

    print("\n=== ALL TESTS PASSED SUCCESSFULLY! ===")

if __name__ == "__main__":
    run_tests()
