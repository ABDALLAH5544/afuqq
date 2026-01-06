from flask import Flask, render_template, request, redirect, url_for, session, jsonify, flash
import json
import os
import base64
import re
from datetime import datetime
from functools import wraps

app = Flask(__name__)
app.secret_key = 'your-secret-key-here-change-in-production'

# --- Time Helper Functions ---
def get_relative_time(timestamp_str):
    """Convert ISO timestamp to relative time in Arabic"""
    try:
        if not timestamp_str or timestamp_str == 'الآن':
            return 'الآن'
        
        timestamp = datetime.fromisoformat(timestamp_str)
        now = datetime.now()
        diff = now - timestamp
        
        seconds = diff.total_seconds()
        
        if seconds < 60:
            return 'الآن'
        elif seconds < 3600:  # Less than 1 hour
            minutes = int(seconds / 60)
            if minutes == 1:
                return 'منذ دقيقة'
            elif minutes == 2:
                return 'منذ دقيقتين'
            elif minutes <= 10:
                return f'منذ {minutes} دقائق'
            else:
                return f'منذ {minutes} دقيقة'
        elif seconds < 86400:  # Less than 1 day
            hours = int(seconds / 3600)
            if hours == 1:
                return 'منذ ساعة'
            elif hours == 2:
                return 'منذ ساعتين'
            elif hours <= 10:
                return f'منذ {hours} ساعات'
            else:
                return f'منذ {hours} ساعة'
        elif seconds < 2592000:  # Less than 30 days
            days = int(seconds / 86400)
            if days == 1:
                return 'منذ يوم'
            elif days == 2:
                return 'منذ يومين'
            elif days <= 10:
                return f'منذ {days} أيام'
            else:
                return f'منذ {days} يوم'
        elif seconds < 31536000:  # Less than 1 year
            months = int(seconds / 2592000)
            if months == 1:
                return 'منذ شهر'
            elif months == 2:
                return 'منذ شهرين'
            elif months <= 10:
                return f'منذ {months} أشهر'
            else:
                return f'منذ {months} شهر'
        else:
            years = int(seconds / 31536000)
            if years == 1:
                return 'منذ سنة'
            elif years == 2:
                return 'منذ سنتين'
            else:
                return f'منذ {years} سنوات'
    except:
        return timestamp_str

def format_duration(seconds):
    """Convert seconds to MM:SS or HH:MM:SS format"""
    try:
        seconds = int(seconds)
        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        secs = seconds % 60
        
        if hours > 0:
            return f'{hours}:{minutes:02d}:{secs:02d}'
        else:
            return f'{minutes}:{secs:02d}'
    except:
        return '0:00'

# Add functions to Jinja context
app.jinja_env.globals.update(encrypt_video_id=lambda vid: encrypt_video_id(vid))
app.jinja_env.filters['relative_time'] = get_relative_time
app.jinja_env.filters['duration'] = format_duration

# Custom Jinja2 filter for formatting dates
def format_date(value, format='%d/%m/%Y'):
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            return value  # Return the original value if it cannot be parsed
    return value.strftime(format) if value else ''

# Register the updated custom filter
app.jinja_env.filters['format_date'] = format_date

# --- Helper Functions ---
def get_data_path(filename):
    return os.path.join(os.path.dirname(__file__), 'data', filename)

def load_json(filename):
    path = get_data_path(filename)
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []

def save_json(filename, data):
    path = get_data_path(filename)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=4)

# Video ID Encryption/Decryption
def encrypt_video_id(video_id):
    """Encode video ID using Base64 to hide it from URL"""
    return base64.urlsafe_b64encode(video_id.encode()).decode()

def decrypt_video_id(encrypted_id):
    """Decode Base64 encoded video ID"""
    try:
        return base64.urlsafe_b64decode(encrypted_id.encode()).decode()
    except:
        return None

# Extract YouTube Video ID from URL
def extract_youtube_id(url):
    """Extract video ID from various YouTube URL formats"""
    patterns = [
        r'(?:youtube\.com\/watch\?v=|youtu\.be\/|youtube\.com\/embed\/)([a-zA-Z0-9_-]{11})',
        r'youtube\.com\/watch\?.*v=([a-zA-Z0-9_-]{11})',
    ]
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    # If no pattern matches, assume it's already just the ID
    if re.match(r'^[a-zA-Z0-9_-]{11}$', url):
        return url
    return None

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('يجب تسجيل الدخول أولاً', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        users = load_json('users.json')
        user = next((u for u in users if u['id'] == session['user_id']), None)
        if not user or user['role'] != 'admin':
            flash('غير مصرح لك بالوصول لهذه الصفحة', 'danger')
            return redirect(url_for('home'))
        return f(*args, **kwargs)
    return decorated_function

def get_current_user():
    if 'user_id' in session:
        users = load_json('users.json')
        return next((u for u in users if u['id'] == session['user_id']), None)
    return None

def get_all_videos():
    """Get all videos from all courses"""
    courses = load_json('courses.json')
    all_videos = []
    for course in courses:
        for video in course.get('videos', []):
            video['course_id'] = course['id']
            video['course'] = course['title']
            video['teacher'] = course['teacher']
            all_videos.append(video)
    return all_videos

def find_video_by_id(video_id):
    """Find a video by its ID across all courses"""
    courses = load_json('courses.json')
    for course in courses:
        for video in course.get('videos', []):
            if video['id'] == video_id:
                video['course_id'] = course['id']
                video['course'] = course['title']
                video['teacher'] = course['teacher']
                return video
    return None

# --- Public Routes ---
@app.route('/')
def home():
    courses = load_json('courses.json')
    user = get_current_user()
    return render_template('index.html', courses=courses, user=user)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        # Login by phone number and password
        phone = request.form.get('phone')
        password = request.form.get('password')

        users = load_json('users.json')
        user = next((u for u in users if u.get('phone') == phone and u.get('password') == password), None)

        if user:
            session['user_id'] = user['id']
            session['user_name'] = user['name']
            session['user_role'] = user['role']

            if user['role'] == 'admin':
                return redirect(url_for('admin_dashboard'))
            return redirect(url_for('home'))
        else:
            flash('رقم الهاتف أو كلمة المرور غير صحيحة', 'danger')

    return render_template('login.html')

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        # Gather fields
        name = request.form.get('name')
        phone = request.form.get('phone')
        guardian_phone = request.form.get('guardian_phone')
        education_level = request.form.get('education_level')
        password = request.form.get('password')
        confirm = request.form.get('confirm_password')

        users = load_json('users.json')

        # Basic validation (all fields required)
        if not name or not phone or not guardian_phone or not education_level or not password or not confirm:
            flash('يرجى ملء جميع الحقول المطلوبة', 'danger')
            return redirect(url_for('signup'))

        if password != confirm:
            flash('كلمتا المرور غير متطابقتين', 'danger')
            return redirect(url_for('signup'))

        if guardian_phone == phone:
            flash('رقم ولي الأمر لا يمكن أن يكون نفس رقم الطالب', 'danger')
            return redirect(url_for('signup'))

        # Check if phone exists
        if any(u.get('phone') == phone for u in users):
            flash('هذا الرقم مسجل مسبقاً', 'danger')
            return redirect(url_for('signup'))

        # Create new user
        new_user = {
            'id': max([u['id'] for u in users], default=0) + 1,
            'name': name,
            'email': request.form.get('email') or '',
            'phone': phone,
            'guardian_phone': guardian_phone or '',
            'education_level': education_level,
            'password': password,  # In production, hash this!
            'role': 'student',
            'avatar': 'https://cdn-icons-png.flaticon.com/512/3135/3135715.png',
            'joined': datetime.now().isoformat(),
            'enrolled_courses': [],
            'completed_courses': 0,
            'points': 0
        }

        users.append(new_user)
        save_json('users.json', users)

        # Auto-login after signup
        session['user_id'] = new_user['id']
        session['user_name'] = new_user['name']
        session['user_role'] = new_user['role']

        flash('تم إنشاء الحساب وتسجيل الدخول بنجاح', 'success')
        return redirect(url_for('home'))

    return render_template('signup.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('تم تسجيل الخروج بنجاح', 'success')
    return redirect(url_for('home'))

@app.route('/courses')
@login_required
def courses():
    all_courses = load_json('courses.json')
    user = get_current_user()
    return render_template('courses.html', courses=all_courses, user=user)

@app.route('/profile')
@login_required
def profile():
    user = get_current_user()
    courses_data = load_json('courses.json')
    enrolled = [c for c in courses_data if c['id'] in user.get('enrolled_courses', [])]
    return render_template('profile.html', user=user, enrolled_courses=enrolled)

@app.route('/watch/<encrypted_id>')
@login_required
def watch_video(encrypted_id):
    # Decrypt the video ID
    video_id = decrypt_video_id(encrypted_id)
    if not video_id:
        flash('رابط الفيديو غير صحيح', 'danger')
        return redirect(url_for('courses'))
    
    video = find_video_by_id(video_id)
    
    if not video:
        flash('الفيديو غير موجود', 'danger')
        return redirect(url_for('courses'))
    
    # Get all videos from the same course
    courses = load_json('courses.json')
    course = next((c for c in courses if c['id'] == video['course_id']), None)
    course_videos = course.get('videos', []) if course else []
    
    user = get_current_user()
    
    # Add course to user's enrolled courses if not already enrolled
    if course and course['id'] not in user.get('enrolled_courses', []):
        user.setdefault('enrolled_courses', []).append(course['id'])

        # Load all users, update the current user, and save back to JSON
        users = load_json('users.json')
        for u in users:
            if u['id'] == user['id']:
                u['enrolled_courses'] = user['enrolled_courses']
                break
        save_json('users.json', users)

    return render_template('watch.html', video=video, all_videos=course_videos, user=user, encrypted_id=encrypted_id)

@app.route('/add_comment', methods=['POST'])
@login_required
def add_comment():
    encrypted_id = request.form.get('encrypted_id')
    text = request.form.get('text')
    user = get_current_user()
    
    if not encrypted_id or not text:
        return redirect(request.referrer)
    
    video_id = decrypt_video_id(encrypted_id)
    if not video_id:
        return redirect(request.referrer)
    
    courses = load_json('courses.json')
    
    # Find and update the video
    for course in courses:
        for video in course.get('videos', []):
            if video['id'] == video_id:
                new_comment = {
                    'user': user['name'],
                    'avatar': user['avatar'],
                    'text': text,
                    'date': datetime.now().isoformat()
                }
                if 'comments' not in video:
                    video['comments'] = []
                video['comments'].append(new_comment)
                save_json('courses.json', courses)
                break
    
    return redirect(url_for('watch_video', encrypted_id=encrypted_id))

# AJAX Comment Endpoint
@app.route('/api/add_comment', methods=['POST'])
@login_required
def api_add_comment():
    data = request.get_json()
    encrypted_id = data.get('encrypted_id')
    text = data.get('text')
    user = get_current_user()
    
    if not encrypted_id or not text:
        return jsonify({'success': False, 'message': 'بيانات غير كاملة'}), 400
    
    video_id = decrypt_video_id(encrypted_id)
    if not video_id:
        return jsonify({'success': False, 'message': 'معرف الفيديو غير صحيح'}), 400
    
    courses = load_json('courses.json')
    
    # Find and update the video
    for course in courses:
        for video in course.get('videos', []):
            if video['id'] == video_id:
                new_comment = {
                    'user': user['name'],
                    'avatar': user['avatar'],
                    'text': text,
                    'date': datetime.now().isoformat()
                }
                if 'comments' not in video:
                    video['comments'] = []
                video['comments'].append(new_comment)
                save_json('courses.json', courses)
                return jsonify({
                    'success': True,
                    'comment': new_comment
                })
    
    return jsonify({'success': False, 'message': 'الفيديو غير موجود'}), 404

# --- Admin Routes ---
@app.route('/admin')
@admin_required
def admin_dashboard():
    users = load_json('users.json')
    courses = load_json('courses.json')
    
    total_videos = sum(len(course.get('videos', [])) for course in courses)
    
    stats = {
        'total_students': len([u for u in users if u['role'] == 'student']),
        'total_courses': len(courses),
        'total_videos': total_videos
    }
    
    return render_template('admin/dashboard.html', stats=stats, user=get_current_user())

@app.route('/admin/students')
@admin_required
def admin_students():
    users = load_json('users.json')
    students = [u for u in users if u['role'] == 'student']
    courses = load_json('courses.json')
    return render_template('admin/students.html', students=students, courses=courses, user=get_current_user())

@app.route('/admin/students/delete/<int:student_id>', methods=['POST'])
@admin_required
def delete_student(student_id):
    users = load_json('users.json')
    users = [u for u in users if u['id'] != student_id]
    save_json('users.json', users)
    flash('تم حذف الطالب بنجاح', 'success')
    return redirect(url_for('admin_students'))

@app.route('/admin/courses')
@admin_required
def admin_courses():
    courses = load_json('courses.json')
    return render_template('admin/courses.html', courses=courses, user=get_current_user())

@app.route('/admin/courses/add', methods=['POST'])
@admin_required
def add_course():
    courses = load_json('courses.json')
    
    new_course = {
        'id': max([c['id'] for c in courses], default=0) + 1,
        'title': request.form.get('title'),
        'description': request.form.get('description'),
        'teacher': {
            'name': request.form.get('teacher_name'),
            'role': request.form.get('teacher_role'),
            'avatar': request.form.get('teacher_avatar') or 'https://cdn-icons-png.flaticon.com/512/3135/3135715.png'
        },
        'image': request.form.get('image') or 'https://placehold.co/600x400/6366f1/FFF?text=Course',
        'videos': [],
        'students_count': 0,
        'duration': request.form.get('duration') or '0 ساعة',
        'level': request.form.get('level') or 'مبتدئ'
    }
    
    courses.append(new_course)
    save_json('courses.json', courses)
    flash('تم إضافة الكورس بنجاح', 'success')
    return redirect(url_for('admin_courses'))

@app.route('/admin/courses/delete/<int:course_id>', methods=['POST'])
@admin_required
def delete_course(course_id):
    courses = load_json('courses.json')
    courses = [c for c in courses if c['id'] != course_id]
    save_json('courses.json', courses)
    flash('تم حذف الكورس بنجاح', 'success')
    return redirect(url_for('admin_courses'))

@app.route('/admin/videos/add', methods=['POST'])
@admin_required
def add_video():
    courses = load_json('courses.json')
    
    course_id = int(request.form.get('course_id'))
    youtube_url = request.form.get('youtube_url')
    title = request.form.get('title')
    
    # Extract video ID from URL
    video_id = extract_youtube_id(youtube_url)
    
    if not video_id:
        flash('رابط YouTube غير صحيح', 'danger')
        return redirect(url_for('admin_courses'))
    
    course = next((c for c in courses if c['id'] == course_id), None)
    
    if course:
        new_video = {
            'id': video_id,
            'title': title,
            'comments': []
        }
        
        if 'videos' not in course:
            course['videos'] = []
        
        course['videos'].append(new_video)
        save_json('courses.json', courses)
        flash('تم إضافة الفيديو بنجاح', 'success')
    else:
        flash('الكورس غير موجود', 'danger')
    
    return redirect(url_for('admin_courses'))

@app.route('/admin/videos/delete/<int:course_id>/<video_id>', methods=['POST'])
@admin_required
def delete_video(course_id, video_id):
    courses = load_json('courses.json')
    
    for course in courses:
        if course['id'] == course_id:
            course['videos'] = [v for v in course.get('videos', []) if v['id'] != video_id]
            break
    
    save_json('courses.json', courses)
    flash('تم حذف الفيديو بنجاح', 'success')
    return redirect(url_for('admin_courses'))

@app.route('/update_profile', methods=['POST'])
@login_required
def update_profile():
    user = get_current_user()

    # Get form data
    name = request.form.get('name')
    phone = request.form.get('phone')
    current_password = request.form.get('current_password')
    new_password = request.form.get('new_password')
    confirm_password = request.form.get('confirm_password')

    # Update only changed fields
    if name and name != user['name']:
        user['name'] = name

    if phone and phone != user['phone']:
        user['phone'] = phone

    if current_password and new_password and confirm_password:
        if current_password == user['password'] and new_password == confirm_password:
            user['password'] = new_password
        else:
            flash('كلمة المرور الحالية غير صحيحة أو كلمات المرور الجديدة غير متطابقة', 'danger')
            return redirect(url_for('profile'))

    # Save updated user data
    users_data = load_json('users.json')
    for u in users_data:
        if u['id'] == user['id']:
            u.update(user)
            break
    save_json('users.json', users_data)

    flash('تم تحديث الملف الشخصي بنجاح', 'success')
    return redirect(url_for('profile'))

if __name__ == '__main__':
    app.run(debug=True, port=5000)
