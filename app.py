import sys
from types import ModuleType
# Workaround for Pillow compilation/binary issues on Python 3.15
dummy_pil = ModuleType("PIL")
dummy_pil_image = ModuleType("PIL.Image")
dummy_pil.Image = dummy_pil_image
sys.modules["PIL"] = dummy_pil
sys.modules["PIL.Image"] = dummy_pil_image

from flask import Flask, render_template, redirect, url_for, request, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from models import db, User, Exam, Question, Result, Violation
from reportlab.pdfgen import canvas
from flask import send_file
import io
from datetime import datetime
from sqlalchemy.sql.expression import func

app = Flask(__name__)
app.config['SECRET_KEY'] = 'secureexamsecret'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)

login_manager = LoginManager()
login_manager.login_view = 'login'
login_manager.init_app(app)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        user = User.query.filter_by(email=email).first()

        if user and check_password_hash(user.password, password):
            login_user(user)
            flash('Login successful!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid email or password', 'danger')
    return render_template('login.html')
@app.route('/about')
def about():
    return render_template('about.html')
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        password = generate_password_hash(request.form['password'])
        role = request.form['role']
        class_name = request.form.get('class_name') if role == 'student' else None
        college_name = request.form.get('college_name')

        if role == 'admin':
            admin_secret = request.form.get('admin_secret')
            if admin_secret != 'adminsecret123':
                flash('Invalid Admin Verification Key! Registration denied.', 'danger')
                return redirect(url_for('register'))

        existing_user = User.query.filter_by(email=email).first()
        if existing_user:
            flash('Email already exists!', 'warning')
            return redirect(url_for('register'))

        user = User(name=name, email=email, password=password, role=role, class_name=class_name, college_name=college_name)
        db.session.add(user)
        db.session.commit()
        flash('Registration successful! Please login.', 'success')
        return redirect(url_for('login'))

    return render_template('login.html', register=True)

@app.route('/dashboard')
@login_required
def dashboard():
    if current_user.role == 'admin':
        return redirect(url_for('admin_dashboard'))
    elif current_user.role == 'faculty':
        return redirect(url_for('faculty_dashboard'))
    elif current_user.role == 'student':
        return redirect(url_for('student_dashboard'))
    return render_template('dashboard.html')

@app.route('/admin')
@login_required
def admin_dashboard():
    if current_user.role != 'admin':
        flash("Unauthorized access", "danger")
        return redirect(url_for('dashboard'))
    total_users = User.query.count()
    total_exams = Exam.query.count()
    total_results = Result.query.count()
    users = User.query.all()
    exams = Exam.query.all()
    violations = Violation.query.order_by(Violation.timestamp.desc()).all()
    results = Result.query.all()
    return render_template('admin.html', 
                           total_users=total_users, 
                           total_exams=total_exams, 
                           total_results=total_results,
                           users=users,
                           exams=exams,
                           violations=violations,
                           results=results)

@app.route('/faculty')
@login_required
def faculty_dashboard():
    if current_user.role not in ['faculty', 'admin']:
        flash("Unauthorized access", "danger")
        return redirect(url_for('dashboard'))
    exams = Exam.query.all()
    recent_violations = Violation.query.order_by(Violation.timestamp.desc()).limit(8).all()
    return render_template('faculty.html', exams=exams, recent_violations=recent_violations)

@app.route('/delete_violation/<int:violation_id>', methods=['POST'])
@login_required
def delete_violation(violation_id):
    if current_user.role not in ['admin', 'faculty']:
        flash("Unauthorized access", "danger")
        return redirect(url_for('dashboard'))
    v = Violation.query.get_or_404(violation_id)
    db.session.delete(v)
    db.session.commit()
    flash("Violation log deleted successfully", "success")
    return redirect(request.referrer or url_for('dashboard'))

@app.route('/admin/create_faculty', methods=['POST'])
@login_required
def admin_create_faculty():
    if current_user.role != 'admin':
        flash("Unauthorized access", "danger")
        return redirect(url_for('dashboard'))
    name = request.form['name']
    email = request.form['email']
    password = generate_password_hash(request.form['password'])
    
    existing = User.query.filter_by(email=email).first()
    if existing:
        flash("Email already registered", "warning")
        return redirect(url_for('admin_dashboard'))
        
    new_fac = User(name=name, email=email, password=password, role='faculty')
    db.session.add(new_fac)
    db.session.commit()
    flash(f"Faculty account for {name} created successfully!", "success")
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/delete_user/<int:user_id>', methods=['POST'])
@login_required
def delete_user(user_id):
    if current_user.role != 'admin':
        flash("Unauthorized access", "danger")
        return redirect(url_for('dashboard'))
    if current_user.id == user_id:
        flash("You cannot delete your own admin account!", "danger")
        return redirect(url_for('admin_dashboard'))
    u = User.query.get_or_404(user_id)
    db.session.delete(u)
    db.session.commit()
    flash("User account deleted successfully", "success")
    return redirect(url_for('admin_dashboard'))

@app.route('/student')
@login_required
def student_dashboard():
    if current_user.role != 'student':
        return redirect(url_for('dashboard'))
    exams = Exam.query.filter_by(status="published").all()
    results = Result.query.filter_by(student_id=current_user.id).all()
    completed_exam_ids = {r.exam_id for r in results}
    return render_template('student.html', exams=exams, results=results, completed_exam_ids=completed_exam_ids)
@app.route("/contact")
def contact():
    return render_template("contact.html")
@app.route('/create_exam', methods=['GET','POST'])
@login_required
def create_exam():
    if current_user.role not in ['faculty', 'admin']:
        flash("Unauthorized access", "danger")
        return redirect(url_for('dashboard'))

    if request.method=="POST":

        title=request.form["title"]
        subject=request.form["subject"]
        date=request.form["date"]
        duration=request.form["duration"]
        start_time = datetime.strptime(
            request.form["start_time"], "%H:%M"
        ).time()

        end_time = datetime.strptime(
            request.form["end_time"], "%H:%M"
        ).time()
        action = request.form.get("action")

        if action=="publish":

            status="published"

        else:

            status="draft"
            
        camera_enabled = 'camera_enabled' in request.form
        
        exam = Exam(
            title=title,
            subject=subject,
            date=date,
            duration=duration,
            start_time=start_time,
            end_time=end_time,
            status=status,
            camera_enabled=camera_enabled)
        db.session.add(exam)
        db.session.commit()
        flash(
            "Exam saved successfully",
            "success"
        )
        return redirect(
            url_for("faculty_dashboard")
        )

    return render_template(
        "exam.html"
    )
@app.route('/questions/<int:exam_id>', methods=['GET', 'POST'])
@login_required
def questions(exam_id):
    if current_user.role not in ['faculty', 'admin']:
        flash("Unauthorized access", "danger")
        return redirect(url_for('dashboard'))
    exam = Exam.query.get_or_404(exam_id)
    if request.method == 'POST':
        qtype = request.form['type']
        question_text = request.form['question']
        option1 = request.form.get('option1')
        option2 = request.form.get('option2')
        option3 = request.form.get('option3')
        option4 = request.form.get('option4')
        answer = request.form['answer']

        question = Question(
            exam_id=exam.id,
            type=qtype,
            question=question_text,
            option1=option1,
            option2=option2,
            option3=option3,
            option4=option4,
            answer=answer
        )
        db.session.add(question)
        db.session.commit()
        flash('Question added successfully!', 'success')

    questions = Question.query.filter_by(exam_id=exam.id).all()
    return render_template('questions.html', exam=exam, questions=questions)
@app.route('/edit_question/<int:question_id>', methods=['GET', 'POST'])
@login_required
def edit_question(question_id):
    if current_user.role not in ['faculty', 'admin']:
        flash("Unauthorized access", "danger")
        return redirect(url_for('dashboard'))

    question = Question.query.get_or_404(question_id)

    if request.method == "POST":

        question.type = request.form["type"]
        question.question = request.form["question"]

        question.option1 = request.form["option1"]
        question.option2 = request.form["option2"]
        question.option3 = request.form["option3"]
        question.option4 = request.form["option4"]

        question.answer = request.form["answer"]

        db.session.commit()

        flash("Question Updated Successfully!")

        return redirect(url_for(
            "questions",
            exam_id=question.exam_id
        ))

    return render_template(
        "edit_question.html",
        question=question
    )
@app.route("/edit_exam/<int:exam_id>", methods=["GET","POST"])
@login_required
def edit_exam(exam_id):
    if current_user.role not in ['faculty', 'admin']:
        flash("Unauthorized access", "danger")
        return redirect(url_for('dashboard'))

    exam = Exam.query.get_or_404(exam_id)

    if request.method=="POST":

        exam.title=request.form["title"]

        exam.subject=request.form["subject"]

        exam.date=request.form["date"]

        exam.duration=request.form["duration"]
        exam.start_time = datetime.strptime(
            request.form["start_time"],
            "%H:%M"
            ).time()

        exam.end_time = datetime.strptime(
            request.form["end_time"],
            "%H:%M"
            ).time()
        exam.camera_enabled = 'camera_enabled' in request.form
        db.session.commit()

        flash("Exam Updated!")

        return redirect(url_for("faculty_dashboard"))

    return render_template(
        "edit_exam.html",
        exam=exam
    )
@app.route("/delete_question/<int:question_id>")
@login_required
def delete_question(question_id):
    if current_user.role not in ['faculty', 'admin']:
        flash("Unauthorized access", "danger")
        return redirect(url_for('dashboard'))

    question = Question.query.get_or_404(question_id)

    exam_id = question.exam_id

    db.session.delete(question)

    db.session.commit()

    flash("Question Deleted Successfully!")

    return redirect(
        url_for(
            "questions",
            exam_id=exam_id
        )
    )
@app.route("/delete_exam/<int:exam_id>")
@login_required
def delete_exam(exam_id):
    if current_user.role not in ['faculty', 'admin']:
        flash("Unauthorized access", "danger")
        return redirect(url_for('dashboard'))

    exam = Exam.query.get_or_404(exam_id)

    Question.query.filter_by(
        exam_id=exam.id
    ).delete()

    Result.query.filter_by(
        exam_id=exam.id
    ).delete()

    db.session.delete(exam)

    db.session.commit()

    flash("Exam Deleted Successfully!")

    return redirect(url_for("faculty_dashboard"))
@app.route('/take_exam/<int:exam_id>', methods=['GET', 'POST'])
@login_required
def take_exam(exam_id):
    if current_user.role != 'student':
        flash("Only students can take exams.", "warning")
        return redirect(url_for('dashboard'))

    exam = Exam.query.get_or_404(exam_id)
    
    if exam.get_status() != "active":
        flash("This exam is not active currently.", "danger")
        return redirect(url_for('student_dashboard'))

    # Random order
    questions = Question.query.filter_by(
        exam_id=exam.id
    ).order_by(func.random()).all()

    # Already attempted?
    existing = Result.query.filter_by(
        student_id=current_user.id,
        exam_id=exam.id
    ).first()

    if existing:
        flash("You have already attempted this exam.")
        return redirect(url_for('student_dashboard'))

    if request.method == "POST":

        marks = 0

        total = len(questions)

        for q in questions:

            ans = request.form.get(f"q{q.id}")

            if ans:

                if ans.strip().lower() == q.answer.strip().lower():

                    marks += 1

        percentage = (marks / total) * 100 if total else 0

        status = "PASS"

        if percentage < 40:
            status = "FAIL"

        result = Result(

            student_id=current_user.id,

            exam_id=exam.id,

            marks=marks,

            total_questions=total,

            percentage=percentage,

            status=status
        )

        db.session.add(result)

        db.session.commit()

        flash("Exam Submitted Successfully!")

        return redirect(
            url_for(
                "view_result",
                result_id=result.id
            )
        )

    return render_template(
        "take_exam.html",
        exam=exam,
        questions=questions
    )
@app.route("/view_result/<int:result_id>")
@login_required
def view_result(result_id):
    result = Result.query.get_or_404(result_id)
    if current_user.role == 'student' and result.student_id != current_user.id:
        flash("Unauthorized access to result", "danger")
        return redirect(url_for('dashboard'))
    exam = Exam.query.get_or_404(result.exam_id)

    return render_template(
        "view_result.html",
        result=result,
        exam=exam
    )
@app.route('/download_result/<int:result_id>')
@login_required
def download_result(result_id):
    result = Result.query.get_or_404(result_id)
    if current_user.role == 'student' and result.student_id != current_user.id:
        flash("Unauthorized access to result", "danger")
        return redirect(url_for('dashboard'))
    exam = Exam.query.get_or_404(result.exam_id)

    buffer = io.BytesIO()

    pdf = canvas.Canvas(buffer)

    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawString(180, 800, "ONLINE EXAM RESULT")

    pdf.setFont("Helvetica", 12)

    pdf.drawString(50, 750, f"Student : {result.student.name}")
    pdf.drawString(50, 730, f"Exam : {exam.title}")
    pdf.drawString(50, 710, f"Subject : {exam.subject}")

    pdf.drawString(50, 680, f"Marks : {result.marks}")
    pdf.drawString(50, 660, f"Total Questions : {result.total_questions}")
    pdf.drawString(50, 640, f"Percentage : {result.percentage:.2f}%")
    pdf.drawString(50, 620, f"Status : {result.status}")

    pdf.save()

    buffer.seek(0)

    return send_file(
        buffer,
        as_attachment=True,
        download_name="Exam_Result.pdf",
        mimetype="application/pdf"
    )
@app.route('/result')
@login_required
def result():
    if current_user.role not in ['faculty', 'admin']:
        flash("Unauthorized access", "danger")
        return redirect(url_for('dashboard'))
    results = Result.query.all()
    return render_template('result.html', results=results)

@app.route('/analytics')
@login_required
def analytics():
    if current_user.role not in ['faculty', 'admin']:
        flash("Unauthorized access", "danger")
        return redirect(url_for('dashboard'))
    exams = Exam.query.all()
    results = Result.query.all()
    return render_template('analytics.html', exams=exams, results=results)
@app.route("/leaderboard")
@login_required
def leaderboard():

    results = Result.query.order_by(Result.marks.desc()).all()

    return render_template(
        "leaderboard.html",
        results=results
    )
@app.route('/forgot', methods=['GET', 'POST'])
def forgot():

    if request.method == 'POST':

        name = request.form['name']
        email = request.form['email']
        password = request.form['password']
        confirm = request.form['confirm_password']

        if password != confirm:
            flash("Passwords do not match!", "danger")
            return redirect(url_for('forgot'))

        user = User.query.filter_by(email=email, name=name).first()

        if user:

            user.password = generate_password_hash(password)

            db.session.commit()

            flash("Password reset successful. Please login.", "success")

            return redirect(url_for('login'))

        else:

            flash("Email and Name combination not found.", "danger")

    return render_template('forgot.html')
@app.route("/instructions/<int:exam_id>")
@login_required
def instructions(exam_id):
    if current_user.role != 'student':
        flash("Only students can take exams.", "warning")
        return redirect(url_for('dashboard'))

    exam = Exam.query.get_or_404(exam_id)
    
    if exam.get_status() != "active":
        flash("This exam is not active currently.", "danger")
        return redirect(url_for('student_dashboard'))

    # Already attempted?
    existing = Result.query.filter_by(
        student_id=current_user.id,
        exam_id=exam.id
    ).first()

    if existing:
        flash("Warning: You have already taken this exam!", "warning")
        return redirect(url_for('student_dashboard'))

    return render_template(
        "instructions.html",
        exam=exam
    )
@app.route("/certificate/<int:exam_id>")
@login_required
def certificate(exam_id):

    exam = Exam.query.get_or_404(exam_id)

    return render_template(
        "certificate.html",
        exam=exam
    )
@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Logged out successfully!', 'info')
    return redirect(url_for('index'))

with app.app_context():
    db.create_all()

    if not User.query.filter_by(email='admin@example.com').first():
        admin = User(
            name='Admin',
            email='admin@example.com',
            password=generate_password_hash('admin123'),
            role='admin'
        )

        faculty = User(
            name='Faculty',
            email='faculty@example.com',
            password=generate_password_hash('faculty123'),
            role='faculty'
        )

        student = User(
            name='Student',
            email='student@example.com',
            password=generate_password_hash('student123'),
            role='student'
        )

        db.session.add(admin)
        db.session.add(faculty)
        db.session.add(student)
        db.session.commit()

@app.route('/report_violation/<int:exam_id>', methods=['POST'])
@login_required
def report_violation(exam_id):
    if current_user.role != 'student':
        return {"status": "error", "message": "Only students can report violations"}, 403
    
    data = request.get_json()
    if not data:
        return {"status": "error", "message": "Invalid request payload"}, 400
        
    violation_type = data.get("violation_type")
    details = data.get("details")
    
    if not violation_type:
        return {"status": "error", "message": "violation_type is required"}, 400
        
    violation = Violation(
        student_id=current_user.id,
        exam_id=exam_id,
        violation_type=violation_type,
        details=details
    )
    db.session.add(violation)
    db.session.commit()
    return {"status": "success", "message": "Violation logged successfully"}, 200

@app.route('/faculty/violations')
@login_required
def faculty_violations():
    if current_user.role not in ['faculty', 'admin']:
        flash("Access denied.", "danger")
        return redirect(url_for('dashboard'))
    
    from collections import defaultdict
    grouped_dict = defaultdict(list)
    violations = Violation.query.order_by(Violation.timestamp.desc()).all()
    for v in violations:
        key = (v.student_id, v.exam_id)
        grouped_dict[key].append(v)
        
    grouped_list = []
    for key, v_list in grouped_dict.items():
        if not v_list:
            continue
        first = v_list[0]
        grouped_list.append({
            'student_name': first.student.name,
            'student_email': first.student.email,
            'exam_title': first.exam.title,
            'count': len(v_list),
            'list': v_list
        })
        
    return render_template('violations.html', grouped_violations=grouped_list)

@app.route('/publish_exam/<int:exam_id>/<string:action>', methods=['POST'])
@login_required
def publish_exam(exam_id, action):
    if current_user.role not in ['faculty', 'admin']:
        flash("Access denied.", "danger")
        return redirect(url_for('dashboard'))
    exam = Exam.query.get_or_404(exam_id)
    if action == 'publish':
        exam.status = 'published'
        # Force exam date/times to today/now so it is active immediately on student dashboards
        from datetime import datetime, timedelta
        now = datetime.now()
        exam.date = now.strftime("%Y-%m-%d")
        exam.start_time = (now - timedelta(minutes=5)).time()
        exam.end_time = (now + timedelta(minutes=exam.duration + 5)).time()
        flash('Exam published successfully! It is now active for students.', 'success')
    else:
        exam.status = 'draft'
        flash('Exam saved as draft successfully!', 'success')
    db.session.commit()
    return redirect(url_for('faculty_dashboard'))

if __name__ == '__main__':
    app.run(debug=True)