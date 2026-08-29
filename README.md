# Secure Online Examination System

An AI-powered, fully proctored online examination portal designed to ensure academic integrity during remote assessments. Features biometric verification, real-time object detection (cellphone monitoring), active face tracking, and automated AI subjective grading.

---

## 🚀 Key Features

### 👤 1. Biometric Face Verification
*   **Registration**: Students register their face profile using a live webcam stream during their first login.
*   **Verification**: Before beginning a camera-enabled exam, the system takes a live snapshot and performs histogram correlation checks against the student's registered image.

### 🛡️ 2. Real-Time Webcam Proctoring & AI Audits
*   **Object Detection**: Uses a pre-trained MobileNetSSD Caffe network to identify cellphones in the webcam frame in real time.
*   **Face Tracking**: Monitors for facial presence, multiple faces, or face absence.
*   **Violation Warning System**: Automatically issues visual alerts to students for violations (maximum 4 warnings before auto-submission).
*   **Proctoring Logs**: Stores detailed timestamped event logs of all security flags for faculty review.

### 🤖 3. AI Subjective Grading (Google Gemini)
*   Supports multiple-choice, true/false, and subjective short-answer questions.
*   Uses the **Google Gemini AI API** to grade short-answer answers automatically by comparing student submissions against the faculty's answer key, providing scores and constructive feedback.

### 🏫 4. Faculty Portal
*   Configure webcam proctoring modes and schedule window ranges.
*   Create, save, and edit questions (MCQ, True/False, Short Answer) inline.
*   Grade subjective questions and **Reset Student Attempts** (purging old results, warning logs, and answers for a clean retake).

### 📊 5. Administrator Control Panel
*   Manage users (segregated into Admin, Faculty, and Student lists).
*   System-wide analytics charts (grade distribution curves, flag distributions, average submission timelines).
*   Download professional PDF performance reports (fully formatted, single-line data alignments).

---

## 🛠️ Tech Stack
*   **Backend**: Python, Flask, Flask-SQLAlchemy, Flask-Login
*   **Database**: SQLite (Local Dev) / PostgreSQL (Supabase Production)
*   **Computer Vision**: OpenCV (Face cascade tracking, MobileNetSSD object detection)
*   **Generative AI**: Google Generative AI (Gemini SDK)
*   **Frontend**: HTML5, Bootstrap 5, Chart.js, Javascript (Webcam capture API)
*   **PDF Generation**: ReportLab

---

## 📥 Local Installation & Setup

1.  **Clone the repository**:
    ```bash
    git clone https://github.com/kushal-kella/Secure-Online-Examination-System.git
    cd Secure-Online-Examination-System
    ```

2.  **Create and activate a Virtual Environment**:
    ```bash
    # Windows
    python -m venv venv
    venv\Scripts\activate

    # Linux/Mac
    python3 -m venv venv
    source venv/bin/activate
    ```

3.  **Install dependencies**:
    ```bash
    pip install -r SecureExam/requirements.txt
    ```

4.  **Seed the local database**:
    ```bash
    python SecureExam/populate_db.py
    ```

5.  **Set environment variables** (Optional for local development, required for Gemini subjective grading):
    ```bash
    # Windows Command Prompt
    set GEMINI_API_KEY=your_gemini_api_key_here
    
    # Windows PowerShell
    $env:GEMINI_API_KEY="your_gemini_api_key_here"
    
    # Linux/Mac
    export GEMINI_API_KEY="your_gemini_api_key_here"
    ```

6.  **Run the application**:
    ```bash
    python SecureExam/app.py
    ```
    Open your browser and navigate to `http://127.0.0.1:5000`.

---

## 🔑 Test Credentials

Use these seeded credentials to test different user roles:

| Role | Email | Password |
| :--- | :--- | :--- |
| **Administrator** | `admin@example.com` | `admin123` |
| **Faculty** | `faculty@example.com` | `faculty123` |
| **Student** | `student@example.com` | `student123` |

---

## ☁️ Production Deployment Configuration

Ensure the following **Environment Variables** are set on your hosting platform (e.g. Render, Railway):
*   `DATABASE_URL`: Your Supabase/PostgreSQL connection string (e.g., `postgresql://postgres:[password]@db.supabase.co:5432/postgres`).
*   `GEMINI_API_KEY`: Google AI Studio access key for subjective question grading.
*   `SECRET_KEY`: A secure random secret string for session cookies.
