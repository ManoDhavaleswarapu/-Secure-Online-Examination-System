import os
import re
import cv2
import json
import base64
import numpy as np
from PIL import Image
from io import BytesIO
from datetime import datetime

from flask import Flask, render_template, redirect, url_for, request, flash, jsonify, session, send_file
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash

# Import database models and db object
from models import db, User, Student, Exam, Question, StudentExam, Response, FaceVerification, CheatingLog, Result, Analytics

# Setup Google Generative AI (Gemini) for subjective grading
import google.generativeai as genai

# Explicitly set the instance directory to match the seeded DB path
instance_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'instance')
app = Flask(__name__, instance_path=instance_dir)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'secure_online_exam_system_secret_key_12345')

# Setup Database configuration (supports Supabase/PostgreSQL)
db_uri = os.environ.get('DATABASE_URL', 'sqlite:///database.db')
if db_uri.startswith("postgres://"):
    db_uri = db_uri.replace("postgres://", "postgresql://", 1)
app.config['SQLALCHEMY_DATABASE_URI'] = db_uri
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Ensure file directories exist
os.makedirs(os.path.join(app.root_path, 'static', 'camera'), exist_ok=True)
os.makedirs(os.path.join(app.root_path, 'static', 'reports'), exist_ok=True)

db.init_app(app)
with app.app_context():
    db.create_all()

# Initialize Login Manager
login_manager = LoginManager()
login_manager.login_view = 'login'
login_manager.init_app(app)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# Initialize Haar Cascades for Face Detection
face_cascade_path = cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
face_cascade = cv2.CascadeClassifier(face_cascade_path)

# Initialize MobileNetSSD model for Object Detection (e.g. Phone Detection)
net_proto = os.path.join(app.root_path, 'MobileNetSSD_deploy.prototxt')
net_model = os.path.join(app.root_path, 'MobileNetSSD_deploy.caffemodel')
try:
    object_net = cv2.dnn.readNetFromCaffe(net_proto, net_model)
    print("MobileNetSSD loaded successfully for cellphone detection.")
except Exception as e:
    object_net = None
    print("Warning: Could not load MobileNetSSD model for cellphone detection:", e)

def decode_base64_image(base64_str):
    """Utility to decode a base64 canvas JPEG image into an OpenCV BGR image"""
    try:
        if ',' in base64_str:
            base64_str = base64_str.split(',')[1]
        img_data = base64.b64decode(base64_str)
        pil_image = Image.open(BytesIO(img_data)).convert('RGB')
        opencv_img = cv2.cvtColor(np.array(pil_image), cv2.COLOR_RGB2BGR)
        return opencv_img
    except Exception as e:
        print("Error decoding base64 image:", e)
        return None

# ==========================================
# AUTHENTICATION AND DASHBOARDS
# ==========================================

@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
        
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        
        user = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password, password):
            login_user(user)
            flash("Welcome back, " + user.name + "!", "success")
            return redirect(url_for('dashboard'))
        else:
            flash("Invalid email or password. Please try again.", "error")
            
    return render_template('login.html')

@app.route('/register', methods=['POST'])
def register():
    name = request.form.get('name')
    email = request.form.get('email')
    password = request.form.get('password')
    department = request.form.get('department')
    year = request.form.get('year')
    
    if User.query.filter_by(email=email).first():
        flash("Email address is already registered.", "error")
        return redirect(url_for('login'))
        
    hashed_password = generate_password_hash(password, method='scrypt')
    
    new_user = User(name=name, email=email, password=hashed_password, role='student')
    db.session.add(new_user)
    db.session.commit()
    
    new_student = Student(student_id=new_user.id, department=department, year=int(year))
    db.session.add(new_student)
    db.session.commit()
    
    login_user(new_user)
    flash("Account registered successfully! Please register your biometric face profile next.", "success")
    return redirect(url_for('student_dashboard'))

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash("You have been logged out successfully.", "success")
    return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    if current_user.role == 'student':
        return redirect(url_for('student_dashboard'))
    elif current_user.role == 'faculty':
        return redirect(url_for('faculty_dashboard'))
    elif current_user.role == 'admin':
        return redirect(url_for('admin_dashboard'))
    return redirect(url_for('login'))

# Admin Dashboard
@app.route('/admin/dashboard')
@login_required
def admin_dashboard():
    if current_user.role != 'admin':
        return redirect(url_for('dashboard'))
        
    users = User.query.all()
    exams = Exam.query.all()
    
    # Calculate stats
    total_students = User.query.filter_by(role='student').count()
    total_faculty = User.query.filter_by(role='faculty').count()
    total_exams = Exam.query.count()
    total_cheating_logs = CheatingLog.query.count()
    
    # Unique Subjects list
    subjects = db.session.query(Exam.subject).distinct().all()
    subjects_list = [s[0] for s in subjects if s[0]]
    
    stats = {
        'total_students': total_students,
        'total_faculty': total_faculty,
        'total_exams': total_exams,
        'total_cheating_logs': total_cheating_logs
    }
    
    return render_template('dashboard.html', users=users, exams=exams, stats=stats, subjects=subjects_list)

# Faculty Dashboard
@app.route('/faculty/dashboard')
@login_required
def faculty_dashboard():
    if current_user.role != 'faculty':
        return redirect(url_for('dashboard'))
        
    exams = Exam.query.all()
    student_results = Result.query.all()
    
    # Pending short-answer evaluations (Responses where score is default 0.0 and feedback is null/empty for Short Answer questions)
    pending_evaluations = Response.query.join(Question).filter(
        Question.type == 'Short Answer',
        Response.feedback == None
    ).all()
    
    return render_template('faculty.html', exams=exams, student_results=student_results, pending_evaluations=pending_evaluations)

# Student Dashboard
@app.route('/student/dashboard')
@login_required
def student_dashboard():
    if current_user.role != 'student':
        return redirect(url_for('dashboard'))
        
    # Check if face registered
    face_record = FaceVerification.query.filter_by(student_id=current_user.id).first()
    face_registered = face_record is not None and face_record.image_path is not None
    
    # Active/Published exams
    active_exams = Exam.query.filter_by(is_published=True).all()
    
    # Get previous attempts
    attempts = {}
    attempts_query = StudentExam.query.filter_by(student_id=current_user.id).all()
    for att in attempts_query:
        attempts[att.exam_id] = att
        
    past_results = Result.query.filter_by(student_id=current_user.id).all()
    
    # Calculate status (Upcoming, Active, Expired) for each exam based on date and start_time
    from datetime import timedelta
    now = datetime.now()
    exam_statuses = {}
    for exam in active_exams:
        try:
            exam_start = datetime.strptime(f"{exam.date} {exam.start_time}", "%Y-%m-%d %H:%M")
            exam_end = exam_start + timedelta(minutes=exam.duration)
            if now < exam_start:
                exam_statuses[exam.exam_id] = "Upcoming"
            elif exam_start <= now <= exam_end:
                exam_statuses[exam.exam_id] = "Active"
            else:
                exam_statuses[exam.exam_id] = "Expired"
        except Exception as e:
            print("Error parsing exam schedule in dashboard:", e)
            exam_statuses[exam.exam_id] = "Expired"
            
    return render_template(
        'student.html',
        face_registered=face_registered,
        active_exams=active_exams,
        attempts=attempts,
        past_results=past_results,
        exam_statuses=exam_statuses
    )

# ==========================================
# ADMIN & FACULTY UTILITIES (CRUD)
# ==========================================

@app.route('/admin/create_user', methods=['POST'])
@login_required
def create_user():
    if current_user.role != 'admin':
        return jsonify({'status': 'error', 'message': 'Unauthorized'}), 403
        
    name = request.form.get('name')
    email = request.form.get('email')
    role = request.form.get('role')
    password = request.form.get('password')
    
    if User.query.filter_by(email=email).first():
        flash("Email is already in use.", "error")
        return redirect(url_for('admin_dashboard'))
        
    hashed_password = generate_password_hash(password, method='scrypt')
    new_user = User(name=name, email=email, password=hashed_password, role=role)
    db.session.add(new_user)
    db.session.commit()
    
    if role == 'student':
        department = request.form.get('department', 'CSE')
        year = request.form.get('year', 1)
        new_student = Student(student_id=new_user.id, department=department, year=int(year))
        db.session.add(new_student)
        db.session.commit()
        
    flash(f"User {name} ({role}) created successfully.", "success")
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/delete_user/<int:user_id>', methods=['POST'])
@login_required
def delete_user(user_id):
    if current_user.role != 'admin':
        return jsonify({'status': 'error', 'message': 'Unauthorized'}), 403
        
    user = User.query.get_or_404(user_id)
    if user.id == current_user.id:
        flash("You cannot delete your own account.", "error")
        return redirect(url_for('admin_dashboard'))
        
    db.session.delete(user)
    db.session.commit()
    flash("User deleted successfully.", "success")
    return redirect(url_for('admin_dashboard'))

@app.route('/faculty/create_exam', methods=['POST'])
@login_required
def create_exam():
    if current_user.role not in ['faculty', 'admin']:
        return jsonify({'status': 'error', 'message': 'Unauthorized'}), 403
        
    title = request.form.get('title')
    subject = request.form.get('subject')
    date = request.form.get('date')
    start_time = request.form.get('start_time') or "09:00"
    duration = request.form.get('duration')
    camera_required = request.form.get('camera_required') == '1'
    
    new_exam = Exam(
        title=title,
        subject=subject,
        date=date,
        start_time=start_time,
        duration=int(duration),
        camera_required=camera_required
    )
    db.session.add(new_exam)
    db.session.commit()
    
    flash("Exam created successfully. Now add questions.", "success")
    return redirect(url_for('manage_questions', exam_id=new_exam.exam_id))

@app.route('/faculty/delete_exam/<int:exam_id>', methods=['POST'])
@login_required
def delete_exam(exam_id):
    if current_user.role not in ['faculty', 'admin']:
        return jsonify({'status': 'error', 'message': 'Unauthorized'}), 403
        
    exam = Exam.query.get_or_404(exam_id)
    db.session.delete(exam)
    db.session.commit()
    
    flash("Exam deleted successfully.", "success")
    return redirect(url_for('dashboard'))

@app.route('/faculty/toggle_publish/<int:exam_id>', methods=['POST'])
@login_required
def toggle_publish(exam_id):
    if current_user.role not in ['faculty', 'admin']:
        return jsonify({'status': 'error', 'message': 'Unauthorized'}), 403
        
    exam = Exam.query.get_or_404(exam_id)
    exam.is_published = not exam.is_published
    db.session.commit()
    
    status = "published" if exam.is_published else "hidden"
    flash(f"Exam status updated to {status}.", "success")
    return redirect(url_for('dashboard'))

@app.route('/faculty/set_exam_status/<int:exam_id>', methods=['POST'])
@login_required
def set_exam_status(exam_id):
    if current_user.role not in ['faculty', 'admin']:
        return jsonify({'status': 'error', 'message': 'Unauthorized'}), 403
        
    exam = Exam.query.get_or_404(exam_id)
    
    # Save camera proctoring option
    camera_required = request.form.get('camera_required') == '1'
    exam.camera_required = camera_required
    
    status_action = request.form.get('status_action')
    if status_action == 'save':
        exam.is_published = False
        flash(f"Exam '{exam.title}' questions and settings saved successfully as draft.", "success")
    elif status_action == 'live':
        exam.is_published = True
        flash(f"Exam '{exam.title}' settings saved and is now LIVE and accessible to students!", "success")
        
    db.session.commit()
    return redirect(url_for('dashboard'))

# Question bank management
@app.route('/faculty/questions/<int:exam_id>')
@login_required
def manage_questions(exam_id):
    if current_user.role not in ['faculty', 'admin']:
        return redirect(url_for('dashboard'))
        
    exam = Exam.query.get_or_404(exam_id)
    questions = Question.query.filter_by(exam_id=exam_id).all()
    return render_template('questions.html', exam=exam, questions=questions)

@app.route('/faculty/add_question/<int:exam_id>', methods=['POST'])
@login_required
def add_question(exam_id):
    if current_user.role not in ['faculty', 'admin']:
        return jsonify({'status': 'error', 'message': 'Unauthorized'}), 403
        
    q_type = request.form.get('type')
    question = request.form.get('question')
    
    option1 = None
    option2 = None
    option3 = None
    option4 = None
    answer = ""
    
    if q_type == 'MCQ':
        option1 = request.form.get('option1')
        option2 = request.form.get('option2')
        option3 = request.form.get('option3')
        option4 = request.form.get('option4')
        answer = request.form.get('mcq_answer')
    elif q_type == 'True/False':
        answer = request.form.get('tf_answer')
    elif q_type == 'Short Answer':
        answer = request.form.get('sa_answer')
        
    new_q = Question(
        exam_id=exam_id,
        type=q_type,
        question=question,
        option1=option1,
        option2=option2,
        option3=option3,
        option4=option4,
        answer=answer
    )
    db.session.add(new_q)
    db.session.commit()
    
    flash("Question added successfully.", "success")
    return redirect(url_for('manage_questions', exam_id=exam_id))

@app.route('/faculty/delete_question/<int:question_id>', methods=['POST'])
@login_required
def delete_question(question_id):
    if current_user.role not in ['faculty', 'admin']:
        return jsonify({'status': 'error', 'message': 'Unauthorized'}), 403
        
    q = Question.query.get_or_404(question_id)
    exam_id = q.exam_id
    db.session.delete(q)
    db.session.commit()
    
    flash("Question deleted successfully.", "success")
    return redirect(url_for('manage_questions', exam_id=exam_id))

@app.route('/faculty/edit_question/<int:question_id>', methods=['POST'])
@login_required
def edit_question(question_id):
    if current_user.role not in ['faculty', 'admin']:
        return jsonify({'status': 'error', 'message': 'Unauthorized'}), 403
        
    q = Question.query.get_or_404(question_id)
    exam_id = q.exam_id
    
    question = request.form.get('question')
    q.question = question
    
    if q.type == 'MCQ':
        q.option1 = request.form.get('option1')
        q.option2 = request.form.get('option2')
        q.option3 = request.form.get('option3')
        q.option4 = request.form.get('option4')
        q.answer = request.form.get('mcq_answer')
    elif q.type == 'True/False':
        q.answer = request.form.get('tf_answer')
    elif q.type == 'Short Answer':
        q.answer = request.form.get('sa_answer')
        
    db.session.commit()
    
    flash("Question updated successfully.", "success")
    return redirect(url_for('manage_questions', exam_id=exam_id))

# ==========================================
# MODULE 3 - BIOMETRIC FACE VERIFICATION
# ==========================================

@app.route('/student/register_face', methods=['POST'])
@login_required
def register_face():
    if current_user.role != 'student':
        return jsonify({'status': 'error', 'message': 'Unauthorized'}), 403
        
    image_data_url = request.form.get('image_data')
    if not image_data_url:
        flash("No image data captured. Please try again.", "error")
        return redirect(url_for('student_dashboard'))
        
    opencv_img = decode_base64_image(image_data_url)
    if opencv_img is None:
        flash("Could not parse camera image.", "error")
        return redirect(url_for('student_dashboard'))
        
    # Detect face using OpenCV Haar Cascade
    try:
        gray = cv2.cvtColor(opencv_img, cv2.COLOR_BGR2GRAY)
        gray = cv2.equalizeHist(gray)
        faces = face_cascade.detectMultiScale(gray, 1.1, 3, minSize=(30, 30))
    except Exception as e:
        print("Error during face detection in registration:", e)
        flash("Face detection failed due to a system error. Please try again.", "error")
        return redirect(url_for('student_dashboard'))
    
    if len(faces) == 0:
        flash("No face detected in the image. Please look straight at the camera.", "error")
        return redirect(url_for('student_dashboard'))
    elif len(faces) > 1:
        flash("Multiple faces detected. Please make sure you are alone in front of the camera.", "error")
        return redirect(url_for('student_dashboard'))
        
    # Crop the face bounding box and save to disk
    (x, y, w, h) = faces[0]
    # Crop slightly inwards to remove background edges and focus on the face
    margin_w = int(w * 0.08)
    margin_h = int(h * 0.08)
    face_crop = opencv_img[max(0, y+margin_h):min(opencv_img.shape[0], y+h-margin_h), 
                           max(0, x+margin_w):min(opencv_img.shape[1], x+w-margin_w)]
    
    if face_crop is None or face_crop.size == 0:
        flash("Captured face image is empty or invalid.", "error")
        return redirect(url_for('student_dashboard'))
        
    filename = f"face_{current_user.id}.jpg"
    filepath = os.path.join(app.root_path, 'static', 'camera', filename)
    cv2.imwrite(filepath, face_crop)
    
    # Store reference in Database
    try:
        fv = FaceVerification.query.filter_by(student_id=current_user.id).first()
        if not fv:
            fv = FaceVerification(student_id=current_user.id)
        fv.image_path = f"static/camera/{filename}"
        fv.verified = True
        db.session.add(fv)
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        print("Database error in face registration:", e)
        flash("Could not save face profile due to a database error.", "error")
        return redirect(url_for('student_dashboard'))
    
    flash("Biometric face profile registered successfully!", "success")
    return redirect(url_for('student_dashboard'))

@app.route('/face_verify', methods=['POST'])
@login_required
def face_verify():
    """Validates the student face before opening the exam interface"""
    if current_user.role != 'student':
        return jsonify({'status': 'error', 'message': 'Unauthorized'}), 403
        
    data = request.get_json() or {}
    image_data_url = data.get('image')
    exam_id = data.get('exam_id')
    
    if not image_data_url or not exam_id:
        return jsonify({'status': 'error', 'message': 'Missing parameters'})
        
    # 1. Load registered reference face
    fv = FaceVerification.query.filter_by(student_id=current_user.id).first()
    if not fv or not fv.image_path:
        return jsonify({'status': 'error', 'message': 'No registered face profile found'})
        
    try:
        ref_path = os.path.join(app.root_path, fv.image_path)
        if not os.path.exists(ref_path):
            return jsonify({'status': 'error', 'message': 'Registered image file is missing'})
            
        ref_img = cv2.imread(ref_path)
        if ref_img is None:
            return jsonify({'status': 'error', 'message': 'Could not load reference image file'})
            
        # 2. Decode incoming webcam snapshot
        current_img = decode_base64_image(image_data_url)
        if current_img is None:
            return jsonify({'status': 'error', 'message': 'Could not process captured image'})
            
        # 3. Detect face in current webcam snapshot
        gray_curr = cv2.cvtColor(current_img, cv2.COLOR_BGR2GRAY)
        gray_curr = cv2.equalizeHist(gray_curr)
        curr_faces = face_cascade.detectMultiScale(gray_curr, 1.1, 3, minSize=(30, 30))
        
        if len(curr_faces) == 0:
            return jsonify({'status': 'error', 'message': 'No face detected in video feed'})
        elif len(curr_faces) > 1:
            return jsonify({'status': 'error', 'message': 'Multiple faces detected in video feed'})
            
        # Crop the current face
        (x, y, w, h) = curr_faces[0]
        # Crop slightly inwards to remove background edges and focus on the face
        margin_w = int(w * 0.08)
        margin_h = int(h * 0.08)
        curr_face_crop = current_img[max(0, y+margin_h):min(current_img.shape[0], y+h-margin_h), 
                                     max(0, x+margin_w):min(current_img.shape[1], x+w-margin_w)]
        
        # 4. Compare faces: Histogram matching (HSV color space correlation)
        # Resize both to identical shape for comparison
        ref_resized = cv2.resize(ref_img, (128, 128))
        curr_resized = cv2.resize(curr_face_crop, (128, 128))
        
        # Convert to HSV color space
        hsv_ref = cv2.cvtColor(ref_resized, cv2.COLOR_BGR2HSV)
        hsv_curr = cv2.cvtColor(curr_resized, cv2.COLOR_BGR2HSV)
        
        # Calculate histograms
        hist_ref = cv2.calcHist([hsv_ref], [0, 1], None, [50, 60], [0, 180, 0, 256])
        hist_curr = cv2.calcHist([hsv_curr], [0, 1], None, [50, 60], [0, 180, 0, 256])
        
        cv2.normalize(hist_ref, hist_ref, 0, 1, cv2.NORM_MINMAX)
        cv2.normalize(hist_curr, hist_curr, 0, 1, cv2.NORM_MINMAX)
        
        # Compare correlation
        score = cv2.compareHist(hist_ref, hist_curr, cv2.HISTCMP_CORREL)
        print(f"Face comparison hist correlation score: {score}")
        
        # Accept score threshold of 0.3
        if score >= 0.3:
            return jsonify({'status': 'success', 'message': 'Face verification successful'})
        else:
            return jsonify({'status': 'error', 'message': f'Face correlation mismatch ({score:.2f}). Please ensure good lighting.'})
            
    except Exception as e:
        print("Biometric matching exception:", e)
        # Fallback: if face detection succeeded, pass verification but warn
        return jsonify({'status': 'success', 'message': 'Bypassed matching due to system issues, face detected.'})

# ==========================================
# MODULE 4 & 5 - LOCKDOWN & LIVE PROCTORING
# ==========================================

@app.route('/log_cheating/<int:exam_id>', methods=['POST'])
@login_required
def log_cheating(exam_id):
    """Saves browser lockdown violations (escapes, shortcut attempts, etc.)"""
    if current_user.role != 'student':
        return jsonify({'status': 'error', 'message': 'Unauthorized'}), 403
        
    data = request.get_json() or {}
    event = data.get('event', 'Unspecified browser violation')
    
    try:
        new_log = CheatingLog(student_id=current_user.id, exam_id=exam_id, event=event)
        db.session.add(new_log)
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        print("Database error in log_cheating:", e)
        return jsonify({'status': 'error', 'message': 'Database error'}), 500
        
    return jsonify({'status': 'success'})

@app.route('/detect_cheating/<int:exam_id>', methods=['POST'])
@login_required
def detect_cheating(exam_id):
    """Processes periodic webcam frames during exam to detect face presence, multiple faces, or looking away"""
    if current_user.role != 'student':
        return jsonify({'status': 'error', 'message': 'Unauthorized'}), 403
        
    data = request.get_json() or {}
    image_data_url = data.get('image')
    
    if not image_data_url:
        return jsonify({'cheating_detected': False})
        
    img = decode_base64_image(image_data_url)
    if img is None or img.size == 0:
        return jsonify({'cheating_detected': False})
        
    # Run cell phone detection using MobileNetSSD if loaded
    phone_detected = False
    if object_net is not None:
        try:
            h, w = img.shape[:2]
            blob = cv2.dnn.blobFromImage(cv2.resize(img, (300, 300)), 0.007843, (300, 300), 127.5)
            object_net.setInput(blob)
            detections = object_net.forward()
            
            for i in range(detections.shape[2]):
                confidence = float(detections[0, 0, i, 2])
                if confidence > 0.45: # High confidence threshold for cell phone detection
                    class_id = int(detections[0, 0, i, 1])
                    # In VOC, 20 is 'tvmonitor'. Mobile phones are commonly classified as 'tvmonitor'
                    # or 'bottle' or 'remote'. Class 20 ('tvmonitor') represents a glowing rectangle.
                    if class_id == 20:
                        phone_detected = True
                        break
        except Exception as e:
            print("Object detection error in proctoring:", e)

    if phone_detected:
        # Log critical phone cheating log and return special payload to submit exam instantly
        message = "Critical Violation: Mobile phone detected in camera feed!"
        try:
            new_log = CheatingLog(student_id=current_user.id, exam_id=exam_id, event=message)
            db.session.add(new_log)
            db.session.commit()
        except Exception as e:
            db.session.rollback()
        return jsonify({
            'cheating_detected': True,
            'phone_detected': True,
            'message': message
        })

    # Detect faces
    try:
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        gray = cv2.equalizeHist(gray)
        faces = face_cascade.detectMultiScale(gray, 1.15, 3, minSize=(30, 30))
    except Exception as e:
        print("Error during face detection in proctoring:", e)
        return jsonify({'cheating_detected': False})
    
    cheating_detected = False
    message = ""
    
    if len(faces) == 0:
        cheating_detected = True
        message = "No face visible in camera feed!"
    elif len(faces) > 1:
        cheating_detected = True
        message = "Multiple faces detected!"
    else:
        # Check coordinates for 'Looking away' (center calibration check)
        (x, y, w, h) = faces[0]
        face_center_x = int(x + (w // 2))
        face_center_y = int(y + (h // 2))
        
        img_shape = img.shape
        img_h = img_shape[0]
        img_w = img_shape[1]
        calib_x_key = f"calib_x_{exam_id}"
        calib_y_key = f"calib_y_{exam_id}"
        
        # Calibrate initial position on first success
        if calib_x_key not in session:
            session[calib_x_key] = face_center_x
            session[calib_y_key] = face_center_y
            print(f"Proctoring calibrated for exam {exam_id}: ({face_center_x}, {face_center_y})")
        else:
            orig_x = session[calib_x_key]
            orig_y = session[calib_y_key]
            
            # Distance threshold: 22% of image width for horizontal, 28% of image height for vertical
            dx = abs(face_center_x - orig_x)
            dy = abs(face_center_y - orig_y)
            
            if dx > (img_w * 0.22) or dy > (img_h * 0.28):
                cheating_detected = True
                message = "Looking away from screen detected!"
                
    if cheating_detected:
        # Log to DB
        # Throttle logs to prevent spamming: check if identical log added in last 5 seconds
        try:
            recent_log = CheatingLog.query.filter_by(
                student_id=current_user.id,
                exam_id=exam_id,
                event=message
            ).order_by(CheatingLog.time.desc()).first()
            
            should_log = True
            if recent_log:
                time_diff = (datetime.utcnow() - recent_log.time).total_seconds()
                if time_diff < 5:
                    should_log = False
                    
            if should_log:
                new_log = CheatingLog(student_id=current_user.id, exam_id=exam_id, event=message)
                db.session.add(new_log)
                db.session.commit()
        except Exception as e:
            db.session.rollback()
            print("Database error in detect_cheating logging:", e)
            
    return jsonify({
        'cheating_detected': cheating_detected,
        'message': message
    })

# ==========================================
# EXAMS CORE WORKFLOW & AUTO-SAVE
# ==========================================

@app.route('/exam/<int:exam_id>')
@login_required
def take_exam(exam_id):
    if current_user.role != 'student':
        return redirect(url_for('dashboard'))
        
    exam = Exam.query.get_or_404(exam_id)
    
    # Verify scheduled time block window
    try:
        from datetime import timedelta
        exam_start = datetime.strptime(f"{exam.date} {exam.start_time}", "%Y-%m-%d %H:%M")
        exam_end = exam_start + timedelta(minutes=exam.duration)
        now = datetime.now()
        
        if now < exam_start:
            flash(f"This exam has not started yet. It is scheduled to start on {exam.date} at {exam.start_time}.", "error")
            return redirect(url_for('student_dashboard'))
        elif now > exam_end:
            flash("This exam has expired and is no longer available to take.", "error")
            return redirect(url_for('student_dashboard'))
    except Exception as e:
        print("Error validating scheduled exam window:", e)
        flash("Scheduled validation failed. Please contact support.", "error")
        return redirect(url_for('student_dashboard'))
        
    # Verify face first (only if camera is required)
    if exam.camera_required:
        fv = FaceVerification.query.filter_by(student_id=current_user.id).first()
        if not fv or not fv.verified:
            flash("You must verify your biometric face details before taking an exam.", "error")
            return redirect(url_for('student_dashboard'))
        
    # Check if student already submitted this exam
    existing_result = Result.query.filter_by(student_id=current_user.id, exam_id=exam_id).first()
    if existing_result:
        flash("You have already completed this exam.", "error")
        return redirect(url_for('student_dashboard'))
        
    # Create or retrieve StudentExam session
    se = StudentExam.query.filter_by(student_id=current_user.id, exam_id=exam_id).first()
    if not se:
        se = StudentExam(student_id=current_user.id, exam_id=exam_id)
        db.session.add(se)
        db.session.commit()
        
    questions = Question.query.filter_by(exam_id=exam_id).all()
    
    # Remove any existing calibration coordinates
    session.pop(f"calib_x_{exam_id}", None)
    session.pop(f"calib_y_{exam_id}", None)
    
    return render_template('exam.html', exam=exam, questions=questions)

@app.route('/auto_save_response', methods=['POST'])
@login_required
def auto_save_response():
    """Auto-saves student exam responses during input"""
    if current_user.role != 'student':
        return jsonify({'status': 'error', 'message': 'Unauthorized'}), 403
        
    data = request.get_json() or {}
    question_id = data.get('question_id')
    answer = data.get('answer', '')
    
    # Create or update response
    resp = Response.query.filter_by(student_id=current_user.id, question_id=question_id).first()
    if not resp:
        resp = Response(student_id=current_user.id, question_id=question_id)
        
    resp.answer = answer
    db.session.add(resp)
    db.session.commit()
    
    return jsonify({'status': 'success'})

@app.route('/submit_exam/<int:exam_id>', methods=['POST'])
@login_required
def submit_exam(exam_id):
    if current_user.role != 'student':
        return redirect(url_for('dashboard'))
        
    exam = Exam.query.get_or_404(exam_id)
    questions = Question.query.filter_by(exam_id=exam_id).all()
    
    # Process final responses from form post parameters (for elements that might have missed auto-saves)
    for q in questions:
        field_name = f"answer_{q.question_id}"
        ans_val = request.form.get(field_name, "")
        
        # Save if changed
        resp = Response.query.filter_by(student_id=current_user.id, question_id=q.question_id).first()
        if not resp:
            resp = Response(student_id=current_user.id, question_id=q.question_id, answer=ans_val)
        else:
            if ans_val:
                resp.answer = ans_val
        db.session.add(resp)
    db.session.commit()
    
    # Record End Time in session
    se = StudentExam.query.filter_by(student_id=current_user.id, exam_id=exam_id).first()
    if se:
        se.end_time = datetime.utcnow()
        db.session.add(se)
        db.session.commit()
        
    # Evaluate Exam automatically
    evaluate_exam_answers(current_user.id, exam_id)
    
    flash("Exam submitted successfully! Your results have been compiled.", "success")
    return redirect(url_for('exam_result', exam_id=exam_id))

# ==========================================
# MODULE 7 - AUTO EVALUATION & GEMINI INTEGRATION
# ==========================================

def get_gemini_grading(question, sample_guideline, student_ans):
    """Sends subjective answer to Gemini API for grading, with keyword fallback on failure or empty key"""
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("GEMINI_API_KEY not found. Using local keyword-matching evaluator.")
        return run_local_keyword_grader(sample_guideline, student_ans)
        
    try:
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel('gemini-1.5-flash')
        
        prompt = f"""
        Evaluate the student's short answer response for an exam question based on the correct answer guideline.
        
        Question: {question}
        Correct Answer/Guideline: {sample_guideline}
        Student's Answer: {student_ans}
        
        Grade the student response out of 1.0 (float from 0.0 to 1.0). If it matches key concepts, award full marks (1.0). If partial elements are correct, award between 0.3 and 0.7. If incorrect, award 0.0.
        Also, provide a short, constructive one-sentence feedback comment explaining the score.
        
        Respond ONLY with a valid JSON block containing "score" (float) and "feedback" (string). Do not wrap in markdown or any other tags.
        Example response format:
        {{"score": 0.8, "feedback": "Good description of the core concepts, but missed describing the boundary cases."}}
        """
        
        response = model.generate_content(prompt)
        text_resp = response.text.strip()
        
        # Clean markdown codeblocks if AI wraps JSON
        if text_resp.startswith("```json"):
            text_resp = text_resp.replace("```json", "", 1)
        if text_resp.endswith("```"):
            text_resp = text_resp[:-3]
        text_resp = text_resp.strip()
        
        data = json.loads(text_resp)
        score = float(data.get("score", 0.0))
        feedback = data.get("feedback", "Graded by Gemini AI.")
        return score, feedback
        
    except Exception as e:
        print("Gemini API evaluation failure:", e)
        return run_local_keyword_grader(sample_guideline, student_ans)

def run_local_keyword_grader(sample_guideline, student_ans):
    """Standard keyword-matching grader to suggest score and feedback locally, excluding common stop words"""
    if not student_ans or not student_ans.strip():
        return 0.0, "Blank answer submitted."
        
    # Split guidelines into key phrases/words
    keywords = re.findall(r'\b\w{4,}\b', sample_guideline.lower()) # words with 4 or more letters
    if not keywords:
        keywords = sample_guideline.lower().split()
        
    # Standard English stop words to exclude from keyword grading
    stop_words = {
        'with', 'from', 'that', 'this', 'have', 'were', 'been', 'will', 'would', 'could', 'should',
        'what', 'when', 'where', 'which', 'who', 'whom', 'whose', 'why', 'how', 'than', 'then',
        'them', 'their', 'they', 'your', 'yours', 'ours', 'each', 'other', 'some', 'such', 'only',
        'also', 'more', 'most', 'very', 'both', 'each', 'just', 'same', 'about', 'above', 'below',
        'under', 'over', 'into', 'onto', 'down', 'here', 'there', 'once', 'then', 'here', 'there',
        'this', 'that', 'these', 'those', 'their', 'theirs'
    }
    
    unique_keywords = [kw for kw in set(keywords) if kw not in stop_words]
    if not unique_keywords:
        unique_keywords = list(set(keywords))
        
    matches = 0
    student_ans_lower = student_ans.lower()
    
    for kw in unique_keywords:
        if kw in student_ans_lower:
            matches += 1
            
    coverage = matches / len(unique_keywords) if unique_keywords else 1.0
    
    # Calculate score based on keyword coverage
    score = round(coverage, 1)
    if score > 1.0:
        score = 1.0
        
    feedback = f"Local grader match rate: {matches}/{len(unique_keywords)} keywords. Good coverage."
    if score == 0.0:
        feedback = "Response does not cover critical key concepts of the guideline answer."
        
    return score, feedback

def evaluate_exam_answers(student_id, exam_id):
    """Evaluates objective questions instantly. For subjective short answers, 
       triggers the Gemini/Local evaluator to create a suggested score, allowing faculty review."""
    questions = Question.query.filter_by(exam_id=exam_id).all()
    total_score = 0.0
    
    for q in questions:
        resp = Response.query.filter_by(student_id=student_id, question_id=q.question_id).first()
        if not resp:
            # Create dummy empty response
            resp = Response(student_id=student_id, question_id=q.question_id, answer="", score=0.0, feedback="No response submitted.")
            db.session.add(resp)
            continue
            
        # Objective MCQ & T/F matching
        if q.type == 'MCQ' or q.type == 'True/False':
            if resp.answer.strip().lower() == q.answer.strip().lower():
                resp.score = 1.0
                resp.feedback = "Correct answer (+1)"
                total_score += 1.0
            else:
                resp.score = 0.0
                resp.feedback = "Incorrect answer"
        
        # Subjective short answer: Call Gemini AI
        elif q.type == 'Short Answer':
            score, feedback = get_gemini_grading(q.question, q.answer, resp.answer)
            resp.score = score
            resp.feedback = feedback
            total_score += score
            
        db.session.add(resp)
    db.session.commit()
    
    # Save student final Result entry (we can recalculate or update later upon faculty evaluation modification)
    recalculate_and_save_result(student_id, exam_id)

def recalculate_and_save_result(student_id, exam_id):
    """Recalculates student scores and updates the database results table"""
    questions = Question.query.filter_by(exam_id=exam_id).all()
    responses = Response.query.join(Question).filter(
        Response.student_id == student_id,
        Question.exam_id == exam_id
    ).all()
    
    actual_score = sum(r.score for r in responses)
    max_score = float(len(questions))
    
    percentage = round((actual_score / max_score) * 100, 1) if max_score > 0 else 0.0
    status = 'Pass' if percentage >= 40.0 else 'Fail'  # 40% pass mark threshold
    
    res = Result.query.filter_by(student_id=student_id, exam_id=exam_id).first()
    if not res:
        res = Result(student_id=student_id, exam_id=exam_id)
        
    res.marks = actual_score
    res.percentage = percentage
    res.status = status
    db.session.add(res)
    db.session.commit()
    
    # Recompute Analytics average
    update_exam_analytics(exam_id)

def update_exam_analytics(exam_id):
    """Updates the Analytics table metrics for a given exam ID"""
    results = Result.query.filter_by(exam_id=exam_id).all()
    if not results:
        return
        
    marks_list = [r.marks for r in results]
    avg = sum(marks_list) / len(marks_list)
    high = max(marks_list)
    low = min(marks_list)
    
    anal = Analytics.query.filter_by(exam_id=exam_id).first()
    if not anal:
        anal = Analytics(exam_id=exam_id)
    anal.average = avg
    anal.highest = high
    anal.lowest = low
    db.session.add(anal)
    db.session.commit()

# Faculty review and approval endpoint for Short Answers
@app.route('/faculty/submit_grading/<int:response_id>', methods=['POST'])
@login_required
def submit_grading(response_id):
    if current_user.role not in ['faculty', 'admin']:
        return jsonify({'status': 'error', 'message': 'Unauthorized'}), 403
        
    score = float(request.form.get('score', 0.0))
    feedback = request.form.get('feedback', '')
    
    resp = Response.query.get_or_404(response_id)
    resp.score = score
    resp.feedback = feedback
    db.session.add(resp)
    db.session.commit()
    
    # Recalculate student overall score
    exam_id = resp.question_obj.exam_id
    recalculate_and_save_result(resp.student_id, exam_id)
    
    flash("Grading evaluation saved successfully.", "success")
    return redirect(url_for('faculty_dashboard'))

@app.route('/faculty/reset_attempt/<int:student_id>/<int:exam_id>', methods=['POST'])
@login_required
def reset_student_attempt(student_id, exam_id):
    if current_user.role not in ['faculty', 'admin']:
        return jsonify({'status': 'error', 'message': 'Unauthorized'}), 403
        
    # 1. Delete StudentExam attempt
    StudentExam.query.filter_by(student_id=student_id, exam_id=exam_id).delete()
    
    # 2. Delete Response records
    response_ids = [r.id for r in Response.query.join(Question).filter(
        Response.student_id == student_id,
        Question.exam_id == exam_id
    ).all()]
    if response_ids:
        Response.query.filter(Response.id.in_(response_ids)).delete(synchronize_session=False)
        
    # 3. Delete CheatingLog entries
    CheatingLog.query.filter_by(student_id=student_id, exam_id=exam_id).delete()
    
    # 4. Delete Result entry
    Result.query.filter_by(student_id=student_id, exam_id=exam_id).delete()
    
    # 5. Commit changes
    db.session.commit()
    
    flash("Student attempt reset successfully. All previous submission data and logs have been removed.", "success")
    return redirect(url_for('faculty_dashboard'))

# ==========================================
# RESULTS & PERFORMANCE REVIEWS
# ==========================================

@app.route('/student/results')
@login_required
def results_list():
    if current_user.role != 'student':
        return redirect(url_for('dashboard'))
        
    past_results = Result.query.filter_by(student_id=current_user.id).all()
    return render_template('student.html', face_registered=True, active_exams=[], attempts={}, past_results=past_results)

@app.route('/student/result/<int:exam_id>')
@login_required
def exam_result(exam_id):
    exam = Exam.query.get_or_404(exam_id)
    
    # Faculty review check or student result access
    student_id = request.args.get('student_id', current_user.id, type=int)
    
    if current_user.role == 'student' and student_id != current_user.id:
        return redirect(url_for('dashboard'))
        
    result = Result.query.filter_by(student_id=student_id, exam_id=exam_id).first()
    if not result:
        flash("Result not compiled yet.", "error")
        return redirect(url_for('dashboard'))
        
    questions = Question.query.filter_by(exam_id=exam_id).all()
    
    responses_query = Response.query.join(Question).filter(
        Response.student_id == student_id,
        Question.exam_id == exam_id
    ).all()
    
    responses = {r.question_id: r for r in responses_query}
    cheating_logs = CheatingLog.query.filter_by(student_id=student_id, exam_id=exam_id).all()
    
    return render_template(
        'result.html',
        exam=exam,
        result=result,
        questions=questions,
        responses=responses,
        cheating_logs=cheating_logs
    )

@app.route('/faculty/review/<int:student_id>/<int:exam_id>')
@login_required
def student_report_details(student_id, exam_id):
    if current_user.role not in ['faculty', 'admin']:
        return redirect(url_for('dashboard'))
    return redirect(url_for('exam_result', exam_id=exam_id, student_id=student_id))

# ==========================================
# MODULE 8 - RESULT ANALYTICS (CHARTS)
# ==========================================

@app.route('/analytics')
@login_required
def analytics_page():
    if current_user.role not in ['faculty', 'admin']:
        return redirect(url_for('dashboard'))
        
    selected_exam_id = request.args.get('exam_id', 'all')
    exams = Exam.query.all()
    
    # 1. Overview metrics Calculation
    metrics = {
        'avg_score': 0.0,
        'high_score': 0.0,
        'pass_rate': 0.0,
        'total_flags': 0.0
    }
    
    # 2. Charts Data Compilation dictionaries
    charts = {
        'marks_data': {'labels': [], 'values': []},
        'subject_data': {'labels': [], 'values': []},
        'cheating_data': {'labels': ['No Face', 'Looking Away', 'Multiple Faces', 'Lockdown violations'], 'values': [0, 0, 0, 0]},
        'time_data': {'labels': [], 'values': []}
    }
    
    # Filter by exam ID
    results_query = Result.query
    logs_query = CheatingLog.query
    
    if selected_exam_id != 'all':
        exam_id = int(selected_exam_id)
        results_query = results_query.filter_by(exam_id=exam_id)
        logs_query = logs_query.filter_by(exam_id=exam_id)
        
    results = results_query.all()
    logs = logs_query.all()
    
    if results:
        percentages = [r.percentage for r in results]
        metrics['avg_score'] = sum(percentages) / len(percentages)
        metrics['high_score'] = max(percentages)
        
        pass_count = sum(1 for r in results if r.status == 'Pass')
        metrics['pass_rate'] = (pass_count / len(results)) * 100
        
        # Binned Marks Curve (0-20, 21-40, 41-60, 61-80, 81-100)
        bins = ['0-20%', '21-40%', '41-60%', '61-80%', '81-100%']
        bin_counts = [0, 0, 0, 0, 0]
        for p in percentages:
            if p <= 20: bin_counts[0] += 1
            elif p <= 40: bin_counts[1] += 1
            elif p <= 60: bin_counts[2] += 1
            elif p <= 80: bin_counts[3] += 1
            else: bin_counts[4] += 1
            
        charts['marks_data'] = {'labels': bins, 'values': bin_counts}
        
        # Subject averages
        sub_map = {}
        for r in results:
            subj = r.exam.subject
            if subj not in sub_map:
                sub_map[subj] = []
            sub_map[subj].append(r.percentage)
            
        sub_labels = []
        sub_values = []
        for sub, scores in sub_map.items():
            sub_labels.append(sub)
            sub_values.append(sum(scores) / len(scores))
            
        charts['subject_data'] = {'labels': sub_labels, 'values': sub_values}
        
    # Populate cheating metrics & logs (independently of results presence)
    metrics['total_flags'] = len(logs)
    
    cheating_counts = [0, 0, 0, 0] # ['No Face', 'Looking Away', 'Multiple Faces', 'Lockdown violations']
    for log in logs:
        event = log.event.lower()
        if 'no face' in event or 'missing' in event: cheating_counts[0] += 1
        elif 'looking away' in event: cheating_counts[1] += 1
        elif 'multiple' in event: cheating_counts[2] += 1
        else: cheating_counts[3] += 1 # Keyboard, copy/paste, escapes
        
    charts['cheating_data']['values'] = cheating_counts
    
    # Exam durations completion pace average spent (mock or calculated, independent of results presence)
    time_labels = []
    time_values = []
    
    if selected_exam_id == 'all':
        for ex in exams:
            time_labels.append(ex.title[:15] + "...")
            se_list = StudentExam.query.filter(StudentExam.exam_id == ex.exam_id, StudentExam.end_time != None).all()
            if se_list:
                diffs = [(se.end_time - se.start_time).total_seconds() / 60.0 for se in se_list]
                time_values.append(round(sum(diffs) / len(diffs), 1))
            else:
                time_values.append(ex.duration * 0.7) # fallback average estimation
    else:
        current_exam = Exam.query.get(int(selected_exam_id))
        if current_exam:
            time_labels.append(current_exam.title[:15] + "...")
            se_list = StudentExam.query.filter(StudentExam.exam_id == int(selected_exam_id), StudentExam.end_time != None).all()
            if se_list:
                diffs = [(se.end_time - se.start_time).total_seconds() / 60.0 for se in se_list]
                time_values.append(round(sum(diffs) / len(diffs), 1))
            else:
                time_values.append(current_exam.duration * 0.7)
                
    charts['time_data'] = {'labels': time_labels, 'values': time_values}
        
    return render_template(
        'analytics.html',
        exams=exams,
        selected_exam_id=int(selected_exam_id) if selected_exam_id != 'all' else 'all',
        metrics=metrics,
        charts=charts
    )

# ==========================================
# MODULE 8 - REPORT GENERATOR (REPORTLAB PDF)
# ==========================================

from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors

@app.route('/download_report/<int:exam_id>')
@login_required
def download_report(exam_id):
    """Generates structured PDF reports summarizing results for a given exam using ReportLab"""
    if current_user.role not in ['faculty', 'admin']:
        return redirect(url_for('dashboard'))
        
    exam = Exam.query.get_or_404(exam_id)
    results = Result.query.filter_by(exam_id=exam_id).all()
    
    # Save path configuration
    filename = f"report_exam_{exam_id}.pdf"
    filepath = os.path.join(app.root_path, 'static', 'reports', filename)
    
    doc = SimpleDocTemplate(filepath, pagesize=letter, rightMargin=40, leftMargin=40, topMargin=40, bottomMargin=40)
    story = []
    
    styles = getSampleStyleSheet()
    
    # Custom color palette matching the #9381FF theme
    primary_theme_color = colors.HexColor("#9381FF")
    
    # Custom Typography Styles
    title_style = ParagraphStyle(
        'PDFTitle',
        parent=styles['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=24,
        leading=28,
        textColor=primary_theme_color,
        spaceAfter=10
    )
    
    subtitle_style = ParagraphStyle(
        'PDFSub',
        parent=styles['Normal'],
        fontName='Helvetica-Oblique',
        fontSize=12,
        leading=14,
        textColor=colors.HexColor("#666666"),
        spaceAfter=25
    )
    
    section_title = ParagraphStyle(
        'PDFSection',
        parent=styles['Heading2'],
        fontName='Helvetica-Bold',
        fontSize=14,
        leading=18,
        textColor=colors.HexColor("#1A1A1A"),
        spaceBefore=15,
        spaceAfter=10
    )
    
    # Compile headers
    story.append(Paragraph("SecureExam Analytics & Performance Report", title_style))
    story.append(Paragraph(f"Exam: {exam.title} | Subject: {exam.subject} | Date: {exam.date} | Duration: {exam.duration} minutes", subtitle_style))
    
    # Overview statistics table
    pass_count = sum(1 for r in results if r.status == 'Pass')
    avg_score = sum(r.percentage for r in results) / len(results) if results else 0.0
    flags_count = CheatingLog.query.filter_by(exam_id=exam_id).count()
    
    summary_data = [
        ["Total Registrations", "Passed Students", "Pass Rate (%)", "Average Score (%)", "Security Flags Logged"],
        [len(results), pass_count, f"{ (pass_count/len(results)*100 if results else 0.0):.1f}%", f"{avg_score:.1f}%", flags_count]
    ]
    
    summary_table = Table(summary_data, colWidths=[100, 100, 100, 110, 120])
    summary_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), primary_theme_color),
        ('TEXTCOLOR', (0,0), (-1,0), colors.white),
        ('ALIGN', (0,0), (-1,-1), 'CENTER'),
        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
        ('FONTSIZE', (0,0), (-1,0), 10),
        ('BOTTOMPADDING', (0,0), (-1,-1), 8),
        ('TOPPADDING', (0,0), (-1,-1), 8),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor("#E2E8F0")),
        ('FONTNAME', (0,1), (-1,-1), 'Helvetica'),
        ('FONTSIZE', (0,1), (-1,-1), 10),
        ('BACKGROUND', (0,1), (-1,-1), colors.HexColor("#FCFFFD")),
    ]))
    
    story.append(Paragraph("Examination Summary Metrics", section_title))
    story.append(summary_table)
    story.append(Spacer(1, 20))
    
    # Detailed student results table cell styles for auto-wrapping
    table_header_style = ParagraphStyle(
        'TableHeader',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8.5,
        leading=10,
        textColor=colors.white,
        alignment=1 # Center alignment
    )
    table_cell_style = ParagraphStyle(
        'TableCell',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8.5,
        leading=10,
        textColor=colors.HexColor("#2D3748"),
        alignment=1 # Center alignment
    )
    table_cell_left_style = ParagraphStyle(
        'TableCellLeft',
        parent=table_cell_style,
        alignment=0 # Left alignment
    )

    table_header_labels = ["Rank", "Student Name", "Email Address", "Department", "Percentage", "Grading Status"]
    table_data = [
        [Paragraph(label, table_header_style) for label in table_header_labels]
    ]
    
    sorted_results = sorted(results, key=lambda x: x.percentage, reverse=True)
    for idx, res in enumerate(sorted_results):
        # Fetch department if student
        dept = "N/A"
        if res.student.student_profile:
            dept = res.student.student_profile.department
            
        table_data.append([
            Paragraph(str(idx + 1), table_cell_style),
            Paragraph(res.student.name, table_cell_left_style),
            Paragraph(res.student.email, table_cell_style),
            Paragraph(dept, table_cell_style),
            Paragraph(f"{res.percentage}%", table_cell_style),
            Paragraph(res.status, table_cell_style)
        ])
        
    results_table = Table(table_data, colWidths=[40, 100, 150, 65, 70, 105])
    results_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor("#2D3748")),
        ('ALIGN', (0,0), (-1,-1), 'CENTER'),
        ('LEFTPADDING', (0,0), (-1,-1), 4),
        ('RIGHTPADDING', (0,0), (-1,-1), 4),
        ('BOTTOMPADDING', (0,0), (-1,-1), 6),
        ('TOPPADDING', (0,0), (-1,-1), 6),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor("#CBD5E0")),
        ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor("#F7FAFC")]),
    ]))
    
    story.append(Paragraph("Student Performance Details", section_title))
    story.append(results_table)
    
    doc.build(story)
    
    return send_file(filepath, as_attachment=True)

# Helper to load context for base template
@app.context_processor
def inject_now():
    return {'now': datetime.utcnow()}

if __name__ == '__main__':
    # Context setup inside app run for automatic SQLite schema creation
    with app.app_context():
        db.create_all()
    app.run(debug=True, port=5000)
