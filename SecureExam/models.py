from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime

db = SQLAlchemy()

class User(db.Model, UserMixin):
    __tablename__ = 'user'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # 'admin', 'faculty', 'student'

    def __repr__(self):
        return f'<User {self.email} ({self.role})>'

class Student(db.Model):
    __tablename__ = 'student'
    student_id = db.Column(db.Integer, db.ForeignKey('user.id'), primary_key=True)
    department = db.Column(db.String(100), nullable=False)
    year = db.Column(db.Integer, nullable=False)

    user = db.relationship('User', backref=db.backref('student_profile', uselist=False, cascade="all, delete-orphan"))

    def __repr__(self):
        return f'<Student ID: {self.student_id}>'

class Exam(db.Model):
    __tablename__ = 'exam'
    exam_id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    subject = db.Column(db.String(100), nullable=False)
    date = db.Column(db.String(50), nullable=False)
    start_time = db.Column(db.String(50), nullable=False, default="09:00")
    duration = db.Column(db.Integer, nullable=False)  # in minutes
    is_published = db.Column(db.Boolean, default=False)
    camera_required = db.Column(db.Boolean, default=True)

    questions = db.relationship('Question', backref='exam', cascade="all, delete-orphan")
    results = db.relationship('Result', backref='exam', cascade="all, delete-orphan")
    student_exams = db.relationship('StudentExam', backref='exam', cascade="all, delete-orphan")

    def __repr__(self):
        return f'<Exam {self.title}>'

class Question(db.Model):
    __tablename__ = 'question'
    question_id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey('exam.exam_id'), nullable=False)
    type = db.Column(db.String(50), nullable=False)  # 'MCQ', 'True/False', 'Short Answer'
    question = db.Column(db.Text, nullable=False)
    option1 = db.Column(db.String(200), nullable=True)
    option2 = db.Column(db.String(200), nullable=True)
    option3 = db.Column(db.String(200), nullable=True)
    option4 = db.Column(db.String(200), nullable=True)
    answer = db.Column(db.Text, nullable=False)  # Correct answer: "1", "2", "True", "False", or sample subjective text

    responses = db.relationship('Response', backref='question_obj', cascade="all, delete-orphan")

    def __repr__(self):
        return f'<Question {self.question_id} Type: {self.type}>'

class StudentExam(db.Model):
    __tablename__ = 'student_exam'
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    exam_id = db.Column(db.Integer, db.ForeignKey('exam.exam_id'), nullable=False)
    start_time = db.Column(db.DateTime, default=datetime.utcnow)
    end_time = db.Column(db.DateTime, nullable=True)
    score = db.Column(db.Float, default=0.0)

    student = db.relationship('User', backref=db.backref('exam_attempts', cascade="all, delete-orphan"))

    def __repr__(self):
        return f'<StudentExam Student: {self.student_id} Exam: {self.exam_id}>'

class Response(db.Model):
    __tablename__ = 'response'
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    question_id = db.Column(db.Integer, db.ForeignKey('question.question_id'), nullable=False)
    answer = db.Column(db.Text, nullable=False)
    score = db.Column(db.Float, default=0.0)
    feedback = db.Column(db.Text, nullable=True)

    student = db.relationship('User', backref=db.backref('responses', cascade="all, delete-orphan"))

    def __repr__(self):
        return f'<Response Student: {self.student_id} Q: {self.question_id} Score: {self.score}>'

class FaceVerification(db.Model):
    __tablename__ = 'face_verification'
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    image_path = db.Column(db.String(300), nullable=True)
    verified = db.Column(db.Boolean, default=False)

    student = db.relationship('User', backref=db.backref('face_records', cascade="all, delete-orphan"))

    def __repr__(self):
        return f'<FaceVerification Student: {self.student_id} Verified: {self.verified}>'

class CheatingLog(db.Model):
    __tablename__ = 'cheating_log'
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    exam_id = db.Column(db.Integer, db.ForeignKey('exam.exam_id'), nullable=False)
    time = db.Column(db.DateTime, default=datetime.utcnow)
    event = db.Column(db.String(300), nullable=False)

    student = db.relationship('User', backref=db.backref('cheating_logs', cascade="all, delete-orphan"))
    exam = db.relationship('Exam', backref=db.backref('cheating_logs', cascade="all, delete-orphan"))

    def __repr__(self):
        return f'<CheatingLog Student: {self.student_id} Event: {self.event}>'

class Result(db.Model):
    __tablename__ = 'result'
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    exam_id = db.Column(db.Integer, db.ForeignKey('exam.exam_id'), nullable=False)
    marks = db.Column(db.Float, nullable=False)
    percentage = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(20), nullable=False)  # 'Pass', 'Fail'

    student = db.relationship('User', backref=db.backref('results', cascade="all, delete-orphan"))

    def __repr__(self):
        return f'<Result Student: {self.student_id} Exam: {self.exam_id} Marks: {self.marks}>'

class Analytics(db.Model):
    __tablename__ = 'analytics'
    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey('exam.exam_id'), nullable=False)
    average = db.Column(db.Float, default=0.0)
    highest = db.Column(db.Float, default=0.0)
    lowest = db.Column(db.Float, default=0.0)

    exam = db.relationship('Exam', backref=db.backref('analytics', cascade="all, delete-orphan"))

    def __repr__(self):
        return f'<Analytics Exam: {self.exam_id}>'
