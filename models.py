from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin

db = SQLAlchemy()

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)
    class_name = db.Column(db.String(100), nullable=True)
    college_name = db.Column(db.String(150), nullable=True)
class Exam(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), nullable=False)
    subject = db.Column(db.String(100), nullable=False)
    date = db.Column(db.String(20), nullable=False)
    duration = db.Column(db.Integer, nullable=False)
    start_time = db.Column(db.Time)
    end_time = db.Column(db.Time)
    status = db.Column(db.String(20), default="draft")
    camera_enabled = db.Column(db.Boolean, default=True)

    def get_status(self):
        from datetime import datetime
        if self.status != "published":
            return "draft"
        try:
            exam_date = datetime.strptime(self.date, "%Y-%m-%d").date()
            start_datetime = datetime.combine(exam_date, self.start_time)
            end_datetime = datetime.combine(exam_date, self.end_time)
            now = datetime.now()
            if now < start_datetime:
                return "upcoming"
            elif now > end_datetime:
                return "ended"
            else:
                return "active"
        except Exception:
            return "active"
class Question(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey('exam.id'))
    type = db.Column(db.String(50))
    question = db.Column(db.Text)
    option1 = db.Column(db.String(200))
    option2 = db.Column(db.String(200))
    option3 = db.Column(db.String(200))
    option4 = db.Column(db.String(200))
    answer = db.Column(db.String(200))

class Result(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    student_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    exam_id = db.Column(db.Integer, db.ForeignKey('exam.id'), nullable=False)

    marks = db.Column(db.Integer)

    total_questions = db.Column(db.Integer)

    percentage = db.Column(db.Float)

    status = db.Column(db.String(20))

    submitted_at = db.Column(db.DateTime, default=db.func.now())

    student = db.relationship('User', foreign_keys=[student_id], backref=db.backref('results', lazy=True))
    exam = db.relationship('Exam', foreign_keys=[exam_id], backref=db.backref('results', lazy=True))

class Violation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    exam_id = db.Column(db.Integer, db.ForeignKey('exam.id'), nullable=False)
    violation_type = db.Column(db.String(50), nullable=False) # 'face_mismatch', 'tab_switch', 'copy_paste'
    details = db.Column(db.String(255))
    timestamp = db.Column(db.DateTime, default=db.func.now())

    student = db.relationship('User', foreign_keys=[student_id], backref=db.backref('violations', lazy=True))
    exam = db.relationship('Exam', foreign_keys=[exam_id], backref=db.backref('violations', lazy=True))