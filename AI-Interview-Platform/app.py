from flask import Flask, render_template, request, session, redirect, url_for, jsonify, flash, send_from_directory
import pandas as pd
import sqlite3
import os
import random
import re
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from PyPDF2 import PdfReader
from docx import Document

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATA_PATH = os.path.join(BASE_DIR, 'dataset', 'interview_questions.csv')
DB_PATH = os.path.join(BASE_DIR, 'database.db')
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'uploads')
ALLOWED_EXTENSIONS = {'pdf', 'docx'}

app = Flask(__name__)
app.secret_key = 'SuperStrongSecretKey2026!'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


def init_database():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        '''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            full_name TEXT NOT NULL,
            password_hash TEXT NOT NULL
        )
        '''
    )
    conn.commit()
    cursor.execute('SELECT id FROM users WHERE email = ?', ('demo@aiinterview.com',))
    if cursor.fetchone() is None:
        cursor.execute(
            'INSERT INTO users (email, full_name, password_hash) VALUES (?, ?, ?)',
            ('demo@aiinterview.com', 'Demo Candidate', generate_password_hash('Demo1234!'))
        )
        conn.commit()
    conn.close()


def load_questions():
    if not os.path.exists(DATA_PATH):
        raise FileNotFoundError('The interview dataset was not found. Please add dataset/interview_questions.csv and restart the app.')

    df = pd.read_csv(
    DATA_PATH,
    dtype=str,
    engine="python",
    on_bad_lines="skip"
).fillna('')
    required_columns = {'role', 'question', 'answer', 'difficulty'}
    if not required_columns.issubset(df.columns):
        raise ValueError('The dataset format is invalid. Expected columns: role, question, answer, difficulty.')

    questions = df.to_dict(orient='records')
    for item in questions:
        item['role'] = item['role'].strip()
    return questions


def get_unique_roles():
    questions = load_questions()
    return sorted({item['role'] for item in questions})


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def extract_resume_text(path, extension):
    extension = extension.lower()
    if extension == 'pdf':
        reader = PdfReader(path)
        text = ''
        for page in reader.pages:
            page_text = page.extract_text()
            if page_text:
                text += page_text + '\n'
        return text

    if extension == 'docx':
        document = Document(path)
        return '\n'.join([paragraph.text for paragraph in document.paragraphs])

    return ''


def get_keywords(text):
    text = re.sub(r'[^a-z0-9 ]', ' ', text.lower())
    words = [word for word in text.split() if len(word) > 4]
    stop_words = {'please', 'thanks', 'their', 'which', 'about', 'these', 'would', 'could', 'there', 'other'}
    return [word for word in words if word not in stop_words]


def score_answer(sample_answer, user_answer):
    sample_keywords = get_keywords(sample_answer)
    user_text = user_answer.lower()
    unique_keywords = []
    [unique_keywords.append(word) for word in sample_keywords if word not in unique_keywords]
    matched = [keyword for keyword in unique_keywords if keyword in user_text]
    total = max(len(unique_keywords), 1)
    score = int(round((len(matched) / total) * 100))
    missed = [kw for kw in unique_keywords if kw not in matched][:8]
    return {
        'score': score,
        'matched': matched,
        'missed': missed,
        'suggestions': 'Try to include keywords such as {}.'.format(', '.join(missed)) if missed else 'Great coverage!'
    }


def analyze_resume_text(resume_text):
    normalized = resume_text.lower()
    skill_map = [
        ('Python', ['python', 'flask', 'django', 'pandas']),
        ('JavaScript', ['javascript', 'react', 'node', 'vue']),
        ('HTML/CSS', ['html', 'css', 'bootstrap', 'tailwind']),
        ('SQL', ['sql', 'mysql', 'postgresql', 'sqlite', 'database']),
        ('AWS', ['aws', 'lambda', 's3', 'ec2']),
        ('Docker', ['docker', 'container', 'kubernetes', 'k8s']),
        ('Communication', ['communication', 'collaborate', 'teamwork', 'stakeholder']),
        ('Leadership', ['leadership', 'manage', 'mentor', 'ownership']),
        ('Problem Solving', ['problem solving', 'analysis', 'debugging', 'optimization'])
    ]
    detected = [name for name, keywords in skill_map if any(keyword in normalized for keyword in keywords)]
    required_skills = ['Python', 'JavaScript', 'SQL', 'Communication', 'Problem Solving', 'Leadership']
    missing = [skill for skill in required_skills if skill not in detected]
    score = min(95, 55 + len(detected) * 6)
    suggestions = []
    if 'Python' not in detected:
        suggestions.append('Add Python or Flask experience to improve your ATS score.')
    if 'SQL' not in detected:
        suggestions.append('Include SQL, database, or PostgreSQL keywords in your resume.')
    if 'Communication' not in detected:
        suggestions.append('Highlight team collaboration and stakeholder communication experience.')
    if not suggestions:
        suggestions.append('Your resume looks polished; consider adding specific project metrics.')

    return {
        'ats_score': score,
        'detected_skills': detected or ['AI Interview Readiness'],
        'missing_skills': missing,
        'suggestions': suggestions,
        'summary': 'This resume demonstrates strong practical experience. Focus on role-specific keywords to increase ATS match.'
    }


def evaluate_answers(questions, answers):
    results = []
    total_score = 0
    for index, question in enumerate(questions):
        user_answer = answers.get(str(index), '')
        evaluation = score_answer(question.get('answer', ''), user_answer)
        total_score += evaluation['score']
        results.append({
            'question': question.get('question', ''),
            'sample_answer': question.get('answer', ''),
            'difficulty': question.get('difficulty', 'Medium'),
            'user_answer': user_answer,
            'score': evaluation['score'],
            'matched_keywords': evaluation['matched'],
            'missing_keywords': evaluation['missed'],
            'suggestions': evaluation['suggestions']
        })

    average = int(round(total_score / max(len(results), 1)))
    grade = 'Excellent' if average >= 85 else 'Good' if average >= 70 else 'Needs Improvement'
    commentary = 'Strong interview performance. Keep refining your examples and keyword usage.'
    if average < 70:
        commentary = 'Focus on structure and keyword matching to improve your score.'
    elif average < 85:
        commentary = 'Nice work. Add a few more technical keywords for higher accuracy.'

    return {
        'score': average,
        'grade': grade,
        'commentary': commentary,
        'results': results,
        'questions_count': len(results)
    }


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_email' in session:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        if not email or not password:
            flash('Please enter both email and password.', 'error')
            return render_template('login.html')

        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute('SELECT full_name, password_hash FROM users WHERE email = ?', (email,))
        row = cursor.fetchone()
        conn.close()

        if row and check_password_hash(row[1], password):
            session['user_email'] = email
            session['user_name'] = row[0]
            return redirect(url_for('dashboard'))

        flash('Invalid email or password. Use demo@aiinterview.com / Demo1234!.', 'error')
        return render_template('login.html')

    return render_template('login.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if 'user_email' in session:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        full_name = request.form.get('full_name', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')

        if not full_name or not email or not password or not confirm_password:
            flash('All fields are required to create an account.', 'error')
            return render_template('register.html')

        if password != confirm_password:
            flash('Passwords do not match. Please try again.', 'error')
            return render_template('register.html')

        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        try:
            cursor.execute(
                'INSERT INTO users (email, full_name, password_hash) VALUES (?, ?, ?)',
                (email, full_name, generate_password_hash(password))
            )
            conn.commit()
            flash('Account created successfully. Please sign in.', 'success')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('This email is already registered. Please use a different email or login.', 'error')
            return render_template('register.html')
        finally:
            conn.close()

    return render_template('register.html')


@app.route('/demo-login')
def demo_login():
    session['user_email'] = 'demo@aiinterview.com'
    session['user_name'] = 'Demo Candidate'
    return redirect(url_for('dashboard'))


@app.route('/dashboard')
def dashboard():
    if 'user_email' not in session:
        return redirect(url_for('login'))

    stats = {
        'interviews_taken': 24,
        'average_score': 82,
        'best_score': 96,
        'practice_hours': 18.5,
        'recent': [
            {'title': 'Frontend Developer Interview', 'score': 92},
            {'title': 'Python Developer Interview', 'score': 78},
            {'title': 'React Developer Interview', 'score': 88},
            {'title': 'HR Round Interview', 'score': 65}
        ],
        'skills': [
            {'name': 'HTML/CSS', 'value': 90},
            {'name': 'JavaScript', 'value': 85},
            {'name': 'React', 'value': 80},
            {'name': 'Problem Solving', 'value': 75},
            {'name': 'Communication', 'value': 70}
        ]
    }
    profile_image_url = None
    if session.get('profile_image'):
        try:
            profile_image_url = url_for('uploaded_file', filename=session.get('profile_image'))
        except Exception:
            profile_image_url = None

    return render_template('dashboard.html', user_name=session.get('user_name', 'Candidate'), stats=stats, profile_image_url=profile_image_url)


@app.route('/uploads/<path:filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)


@app.route('/update_profile', methods=['POST'])
def update_profile():
    if 'user_email' not in session:
        return jsonify({'status': 'error', 'message': 'Authentication required.'}), 401

    email = session['user_email']
    full_name = request.form.get('full_name', '').strip()
    current_password = request.form.get('current_password', '')
    new_password = request.form.get('new_password', '')
    avatar = request.files.get('avatar')

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('SELECT password_hash FROM users WHERE email = ?', (email,))
    row = cursor.fetchone()
    if row is None:
        conn.close()
        return jsonify({'status': 'error', 'message': 'User not found.'}), 404

    # Update password if requested
    if new_password:
        if not current_password or not check_password_hash(row[0], current_password):
            conn.close()
            return jsonify({'status': 'error', 'message': 'Current password is incorrect.'}), 400
        cursor.execute('UPDATE users SET password_hash = ? WHERE email = ?', (generate_password_hash(new_password), email))

    # Update full name
    if full_name:
        cursor.execute('UPDATE users SET full_name = ? WHERE email = ?', (full_name, email))
        session['user_name'] = full_name

    # Save avatar if provided
    if avatar and avatar.filename:
        filename = secure_filename(avatar.filename)
        filename = f"{random.randint(10000,99999)}_{filename}"
        save_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        avatar.save(save_path)
        session['profile_image'] = filename

    conn.commit()
    conn.close()

    profile_image_url = None
    if session.get('profile_image'):
        profile_image_url = url_for('uploaded_file', filename=session.get('profile_image'))

    return jsonify({'status': 'success', 'message': 'Profile updated.', 'profile_image_url': profile_image_url, 'full_name': session.get('user_name')})


@app.route('/interview')
def interview():
    if 'user_email' not in session:
        return redirect(url_for('login'))
    roles = get_unique_roles()
    return render_template('interview.html', roles=roles)


@app.route('/get_questions')
def get_questions():
    if 'user_email' not in session:
        return jsonify({'status': 'error', 'message': 'Authentication required.'}), 401

    role = request.args.get('role', '').strip()
    if not role:
        return jsonify({'status': 'error', 'message': 'Role parameter is required.'}), 400

    try:
        questions = [item for item in load_questions() if item['role'].lower() == role.lower()]
    except (FileNotFoundError, ValueError) as error:
        return jsonify({'status': 'error', 'message': str(error)}), 500

    if not questions:
        return jsonify({'status': 'error', 'message': 'No questions found for this role.'}), 404

    random.shuffle(questions)
    selected = questions[:5]
    return jsonify({'status': 'success', 'questions': selected})


@app.route('/submit_answers', methods=['POST'])
def submit_answers():
    if 'user_email' not in session:
        return jsonify({'status': 'error', 'message': 'Authentication required.'}), 401

    data = request.get_json() or {}
    questions = data.get('questions', [])
    answers = data.get('answers', {})

    if not questions or not isinstance(answers, dict):
        return jsonify({'status': 'error', 'message': 'Invalid submission data.'}), 400

    evaluation = evaluate_answers(questions, answers)
    session['last_result'] = evaluation
    return jsonify({'status': 'success', 'redirect_url': url_for('result')})


@app.route('/result')
def result():
    if 'user_email' not in session:
        return redirect(url_for('login'))
    if 'last_result' not in session:
        return redirect(url_for('interview'))
    return render_template('result.html', result=session.get('last_result', {}))


@app.route('/resume', methods=['GET'])
def resume():
    if 'user_email' not in session:
        return redirect(url_for('login'))
    return render_template('resume.html', analysis=session.get('resume_analysis'))


@app.route('/upload_resume', methods=['POST'])
def upload_resume():
    if 'user_email' not in session:
        return redirect(url_for('login'))

    file = request.files.get('resume_file')
    if not file or file.filename == '':
        flash('Please upload a resume in PDF or DOCX format.', 'error')
        return redirect(url_for('resume'))

    filename = secure_filename(file.filename)
    if not allowed_file(filename):
        flash('The file type is not supported. Use PDF or DOCX.', 'error')
        return redirect(url_for('resume'))

    upload_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(upload_path)
    extension = filename.rsplit('.', 1)[1].lower()
    parsed_text = extract_resume_text(upload_path, extension)
    analysis = analyze_resume_text(parsed_text)
    session['resume_analysis'] = analysis
    return render_template('resume.html', analysis=analysis, uploaded_filename=filename)


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))


if __name__ == '__main__':
    init_database()
    app.run(host='127.0.0.1', port=5000, debug=True)
