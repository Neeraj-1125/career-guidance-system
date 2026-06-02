from flask import Flask, render_template, request, redirect, session
import sqlite3
import hashlib
from dotenv import load_dotenv
load_dotenv()
import os
from groq import Groq
from database import init_db
from careers_data import CAREERS

app = Flask(__name__)
app.secret_key = 'career_guidance_secret_key'

init_db()

groq_client = Groq(api_key=os.environ.get("GROQ_API_KEY"))

def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def get_db():
    conn = sqlite3.connect('career_guidance.db')
    conn.row_factory = sqlite3.Row
    return conn

@app.route('/')
def home():
    return render_template('index.html', error=None)

@app.route('/register', methods=['GET', 'POST'])
def register():
    error = None
    if request.method == 'POST':
        name     = request.form['full_name'].strip()
        email    = request.form['email'].strip()
        password = request.form['password'].strip()
        if not name or not email or not password:
            error = "All fields are required."
        elif len(password) < 6:
            error = "Password must be at least 6 characters."
        elif "@" not in email or "." not in email:
            error = "Please enter a valid email address."
        else:
            password = hash_password(password)
            conn = get_db()
            try:
                conn.execute(
                    "INSERT INTO users (full_name, email, password) VALUES (?, ?, ?)",
                    (name, email, password)
                )
                conn.commit()
                return redirect('/login')
            except sqlite3.IntegrityError:
                error = "Email already registered. Please login."
            finally:
                conn.close()
    return render_template('register.html', error=error)

@app.route('/login', methods=['GET', 'POST'])
def login():
    error = None
    if request.method == 'POST':
        email    = request.form['email'].strip()
        password = request.form['password'].strip()
        if not email or not password:
            error = "Both email and password are required."
        else:
            password = hash_password(password)
            conn = get_db()
            user = conn.execute(
                "SELECT * FROM users WHERE email=? AND password=?",
                (email, password)
            ).fetchone()
            conn.close()
            if user:
                session['user_id']   = user['id']
                session['user_name'] = user['full_name']
                return redirect('/dashboard')
            else:
                error = "Invalid email or password. Try again."
    return render_template('index.html', error=error)

@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect('/')
    conn = get_db()
    history = conn.execute(
        "SELECT * FROM career_history WHERE user_id=? ORDER BY created_at DESC LIMIT 5",
        (session['user_id'],)
    ).fetchall()
    conn.close()
    return render_template('dashboard.html', name=session['user_name'], history=history)

@app.route('/logout')
def logout():
    session.clear()
    return redirect('/')

@app.route('/career-input')
def career_input():
    if 'user_id' not in session:
        return redirect('/')
    return render_template('career_input.html')

@app.route('/result', methods=['POST'])
def result():
    if 'user_id' not in session:
        return redirect('/')

    career = request.form['career'].strip().lower()
    user_skills = [s.strip().lower() for s in request.form['skills'].split(',')]

    matched_career = None
    for key in CAREERS:
        if key in career or any(word in career for word in key.split()):
            matched_career = key
            break

    if matched_career:
        data = CAREERS[matched_career]
        required = [s.lower() for s in data['required_skills']]
        missing = [s for s in required if s not in user_skills]
        known = [s for s in required if s in user_skills]
        match_score = int((len(known) / len(required)) * 100)
    else:
        data = {
            "roadmap": ["Research your chosen career", "Find required skills online", "Start learning fundamentals"],
            "market_insight": "Research needed for this career"
        }
        missing = ["Research required skills"]
        known = []
        match_score = 0

    # Save to history
    conn = get_db()
    conn.execute(
        "INSERT INTO career_history (user_id, career_goal, match_score, missing_skills) VALUES (?, ?, ?, ?)",
        (session['user_id'], career, match_score, ', '.join(missing))
    )
    conn.commit()
    conn.close()

    return render_template('result.html',
        career=matched_career.title() if matched_career else career.title(),
        match_score=match_score,
        missing_skills=missing,
        known_skills=known,
        roadmap=data['roadmap'],
        market_insight=data['market_insight']
    )

@app.route('/profile', methods=['GET', 'POST'])
def profile():
    if 'user_id' not in session:
        return redirect('/')
    
    conn = get_db()
    success = None
    error = None

    if request.method == 'POST':
        full_name = request.form['full_name'].strip()
        education = request.form['education'].strip()

        if not full_name:
            error = "Name cannot be empty."
        else:
            conn.execute(
                "UPDATE users SET full_name=?, education_level=? WHERE id=?",
                (full_name, education, session['user_id'])
            )
            conn.commit()
            session['user_name'] = full_name
            success = "Profile updated successfully!"

    user = conn.execute(
        "SELECT * FROM users WHERE id=?",
        (session['user_id'],)
    ).fetchone()
    conn.close()

    return render_template('profile.html', user=user, success=success, error=error)

@app.route('/explore', methods=['GET', 'POST'])
def explore():
    if 'user_id' not in session:
        return redirect('/')
    
    recommended = []
    
    if request.method == 'POST':
        interests = request.form.getlist('interests')
        work_type = request.form.get('work_type')
        education = request.form.get('education')

        # Scoring system
        scores = {
            "tech": ["web developer", "data scientist", "android developer",
                     "full stack developer", "devops engineer", "cloud engineer",
                     "machine learning engineer", "cybersecurity analyst",
                     "data analyst", "ios developer", "blockchain developer", "game developer"],
            "government": ["ias officer", "bank po", "ssc cgl officer",
                          "police officer", "railway employee", "teacher", "defense officer"],
            "medical": ["doctor", "nurse", "pharmacist"],
            "business": ["chartered accountant", "business analyst",
                        "entrepreneur", "stock market trader"],
            "creative": ["graphic designer", "content creator",
                        "journalist", "fashion designer", "ui ux designer"],
            "engineering": ["civil engineer", "mechanical engineer", "electrical engineer"],
            "sports": ["sports person"],
            "law": ["lawyer"],
            "hospitality": ["hotel management"]
        }

        interest_map = {
            "programming": ["web developer", "android developer", "full stack developer",
                           "backend developer", "machine learning engineer", "devops engineer"],
            "design": ["ui ux designer", "graphic designer", "fashion designer", "game developer"],
            "science": ["doctor", "nurse", "pharmacist", "mechanical engineer",
                       "electrical engineer", "civil engineer"],
            "business": ["entrepreneur", "chartered accountant", "business analyst",
                        "stock market trader", "hotel management"],
            "government": ["ias officer", "bank po", "ssc cgl officer",
                          "police officer", "railway employee", "defense officer"],
            "arts": ["journalist", "content creator", "fashion designer", "graphic designer"],
            "sports": ["sports person", "defense officer", "police officer"],
            "teaching": ["teacher", "journalist", "content creator"],
            "law": ["lawyer", "ias officer", "police officer"]
        }

        work_type_map = {
            "technical": ["web developer", "data scientist", "devops engineer",
                         "cloud engineer", "machine learning engineer", "data analyst",
                         "civil engineer", "mechanical engineer", "electrical engineer"],
            "creative": ["graphic designer", "ui ux designer", "content creator",
                        "fashion designer", "journalist", "game developer"],
            "people": ["teacher", "doctor", "nurse", "hotel management",
                      "lawyer", "police officer", "defense officer"],
            "business": ["entrepreneur", "chartered accountant", "business analyst",
                        "stock market trader", "bank po", "ssc cgl officer"]
        }

        education_map = {
            "10th": ["railway employee", "police officer", "sports person"],
            "intermediate": ["defense officer", "nurse", "hotel management",
                            "content creator", "graphic designer", "fashion designer"],
            "diploma": ["civil engineer", "mechanical engineer", "electrical engineer",
                       "android developer", "web developer"],
            "btech": ["web developer", "data scientist", "devops engineer",
                     "cloud engineer", "machine learning engineer", "full stack developer",
                     "android developer", "civil engineer", "mechanical engineer"],
            "degree": ["ias officer", "bank po", "ssc cgl officer", "lawyer",
                      "teacher", "journalist", "business analyst", "chartered accountant"],
            "pg": ["ias officer", "doctor", "data scientist", "machine learning engineer",
                  "lawyer", "chartered accountant"],
            "ms": ["machine learning engineer", "data scientist", "cloud engineer",
                  "devops engineer", "doctor"]
        }

        # Calculate score for each career
        career_scores = {}
        for career in CAREERS:
            career_scores[career] = 0

        # Add points based on interests
        for interest in interests:
            if interest in interest_map:
                for career in interest_map[interest]:
                    if career in career_scores:
                        career_scores[career] += 3

        # Add points based on work type
        if work_type and work_type in work_type_map:
            for career in work_type_map[work_type]:
                if career in career_scores:
                    career_scores[career] += 2

        # Add points based on education
        if education and education in education_map:
            for career in education_map[education]:
                if career in career_scores:
                    career_scores[career] += 2

        # Sort by score and get top 5
        sorted_careers = sorted(career_scores.items(), key=lambda x: x[1], reverse=True)
        top_careers = [(career, score) for career, score in sorted_careers if score > 0][:5]

        for career, score in top_careers:
            recommended.append({
                "name": career.title(),
                "data": CAREERS[career],
                "score": min(score * 10, 95)
            })

    return render_template('explore.html', recommended=recommended)

@app.route('/careers')
def careers():
    if 'user_id' not in session:
        return redirect('/')
    
    category = request.args.get('category', 'all')
    search = request.args.get('search', '').lower().strip()

    categories = {
        "all": "All Careers",
        "tech": "Tech",
        "government": "Government",
        "medical": "Medical & Healthcare",
        "business": "Business & Finance",
        "creative": "Creative",
        "engineering": "Engineering",
        "other": "Other"
    }

    category_map = {
        "tech": ["web developer", "data scientist", "android developer",
                 "full stack developer", "devops engineer", "cloud engineer",
                 "machine learning engineer", "cybersecurity analyst",
                 "data analyst", "blockchain developer", "game developer",
                 "backend developer", "ios developer", "ui ux designer"],
        "government": ["ias officer", "bank po", "ssc cgl officer",
                      "police officer", "railway employee", "teacher", "defense officer"],
        "medical": ["doctor", "nurse", "pharmacist"],
        "business": ["chartered accountant", "business analyst",
                    "entrepreneur", "stock market trader"],
        "creative": ["graphic designer", "content creator",
                    "journalist", "fashion designer"],
        "engineering": ["civil engineer", "mechanical engineer", "electrical engineer"],
        "other": ["lawyer", "hotel management", "sports person"]
    }

    if category == 'all':
        filtered = list(CAREERS.keys())
    else:
        filtered = category_map.get(category, list(CAREERS.keys()))

    if search:
        filtered = [c for c in filtered if search in c or
                   any(search in s.lower() for s in CAREERS.get(c, {}).get('required_skills', []))]

    career_list = []
    for key in filtered:
        if key in CAREERS:
            career_list.append({
                "key": key,
                "name": key.title(),
                "data": CAREERS[key]
            })

    return render_template('careers.html',
        career_list=career_list,
        categories=categories,
        active_category=category,
        search=search
    )


@app.route('/chatbot')
def chatbot():
    if 'user_id' not in session:
        return redirect('/')
    return render_template('chatbot.html', name=session['user_name'])

@app.route('/chat', methods=['POST'])
def chat():
    if 'user_id' not in session:
        return {'error': 'Not logged in'}, 401
    
    user_message = request.json.get('message', '')
    
    system_prompt = """You are SmartPath Career Assistant, an expert career guidance chatbot for Indian students.

Your job is to help students with:
1. Career advice and guidance for all fields (tech, government, medical, business, arts etc.)
2. Salary information in Indian context (LPA, monthly)
3. Required skills and qualifications for any career
4. Learning resources - suggest YouTube channels, websites, books
5. Exam information (UPSC, NEET, JEE, IBPS, SSC etc.)
6. Career roadmaps and step by step guidance
7. Comparing different career options

Rules:
- Always give salary in Indian Rupees (₹)
- Keep responses concise and helpful
- Use bullet points for clarity
- Focus on Indian job market
- Be encouraging and motivating
- If asked about non-career topics, politely redirect to career guidance
"""

    try:
        response = groq_client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message}
            ],
            max_tokens=1024
        )
        return {'reply': response.choices[0].message.content}
    except Exception as e:
        return {'reply': f'Error: {str(e)}'}
    
@app.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    error = None
    success = None

    if request.method == 'POST':
        email = request.form['email'].strip()
        new_password = request.form['new_password'].strip()
        confirm_password = request.form['confirm_password'].strip()

        if not email or not new_password or not confirm_password:
            error = "All fields are required."
        elif new_password != confirm_password:
            error = "Passwords do not match."
        elif len(new_password) < 6:
            error = "Password must be at least 6 characters."
        else:
            conn = get_db()
            user = conn.execute(
                "SELECT * FROM users WHERE email=?", (email,)
            ).fetchone()

            if user:
                conn.execute(
                    "UPDATE users SET password=? WHERE email=?",
                    (hash_password(new_password), email)
                )
                conn.commit()
                conn.close()
                success = "Password reset successful! You can now login."
            else:
                conn.close()
                error = "No account found with this email."

    return render_template('forgot_password.html', error=error, success=success)

if __name__ == '__main__':
    app.run(debug=True)