# app.py - Main Flask Application (Corrected - No Duplicate Routes)
import os
import csv
import io
from datetime import datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, send_file, jsonify
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy import func, desc
import base64
from io import BytesIO

app = Flask(__name__)
app.secret_key = 'your-secret-key-here-change-in-production'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///result_management.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# Database Models
class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # 'admin' or 'student'
    student_id = db.Column(db.Integer, db.ForeignKey('students.id'), nullable=True)

class Student(db.Model):
    __tablename__ = 'students'
    id = db.Column(db.Integer, primary_key=True)
    roll_number = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(100), nullable=False)
    department = db.Column(db.String(50), nullable=False)
    semester = db.Column(db.Integer, nullable=False)
    user = db.relationship('User', backref='student', uselist=False)

class Subject(db.Model):
    __tablename__ = 'subjects'
    id = db.Column(db.Integer, primary_key=True)
    subject_code = db.Column(db.String(20), unique=True, nullable=False)
    subject_name = db.Column(db.String(100), nullable=False)
    department = db.Column(db.String(50), nullable=False)
    semester = db.Column(db.Integer, nullable=False)
    credits = db.Column(db.Integer, nullable=False)

class Marks(db.Model):
    __tablename__ = 'marks'
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('students.id'), nullable=False)
    subject_id = db.Column(db.Integer, db.ForeignKey('subjects.id'), nullable=False)
    marks_obtained = db.Column(db.Float, nullable=False)
    student = db.relationship('Student', backref='marks')
    subject = db.relationship('Subject', backref='marks')

class Attendance(db.Model):
    __tablename__ = 'attendance'
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('students.id'), nullable=False)
    subject_id = db.Column(db.Integer, db.ForeignKey('subjects.id'), nullable=False)
    total_classes = db.Column(db.Integer, default=0)
    attended_classes = db.Column(db.Integer, default=0)
    student = db.relationship('Student', backref='attendances')
    subject = db.relationship('Subject', backref='attendances')

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please login first', 'danger')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if session.get('role') != 'admin':
            flash('Admin access required', 'danger')
            return redirect(url_for('student_dashboard'))
        return f(*args, **kwargs)
    return decorated_function

def get_grade_point(marks):
    if marks >= 90:
        return 10, 'O', 'Outstanding'
    elif marks >= 80:
        return 9, 'A+', 'Excellent'
    elif marks >= 70:
        return 8, 'A', 'Very Good'
    elif marks >= 60:
        return 7, 'B+', 'Good'
    elif marks >= 50:
        return 6, 'B', 'Average'
    elif marks >= 40:
        return 5, 'C', 'Pass'
    else:
        return 0, 'F', 'Fail'

def calculate_cgpa(student_id):
    marks_list = Marks.query.filter_by(student_id=student_id).all()
    if not marks_list:
        return 0, 'No Data', 'No Grades'
    
    total_grade_points = 0
    total_credits = 0
    
    for mark in marks_list:
        grade_point, grade, classification = get_grade_point(mark.marks_obtained)
        credits = mark.subject.credits
        total_grade_points += grade_point * credits
        total_credits += credits
    
    if total_credits == 0:
        return 0, 'No Data', 'No Grades'
    
    cgpa = total_grade_points / total_credits
    
    if cgpa >= 9:
        classification = 'Distinction'
    elif cgpa >= 8:
        classification = 'First Class'
    elif cgpa >= 7:
        classification = 'Second Class'
    elif cgpa >= 6:
        classification = 'Pass Class'
    else:
        classification = 'Needs Improvement'
    
    return round(cgpa, 2), classification, classification

@app.route('/')
def index():
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password, password):
            session['user_id'] = user.id
            session['role'] = user.role
            session['username'] = user.username
            
            if user.role == 'admin':
                return redirect(url_for('admin_dashboard'))
            else:
                return redirect(url_for('student_dashboard'))
        else:
            flash('Invalid username or password', 'danger')
    
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully', 'success')
    return redirect(url_for('login'))

@app.route('/admin/dashboard')
@login_required
@admin_required
def admin_dashboard():
    total_students = Student.query.count()
    total_subjects = Subject.query.count()
    total_marks = Marks.query.count()
    return render_template('admin_dashboard.html', 
                         total_students=total_students,
                         total_subjects=total_subjects,
                         total_marks=total_marks)

@app.route('/admin/students')
@login_required
@admin_required
def manage_students():
    students = Student.query.all()
    return render_template('students.html', students=students)

@app.route('/admin/student/add', methods=['GET', 'POST'])
@login_required
@admin_required
def add_student():
    if request.method == 'POST':
        roll_number = request.form['roll_number']
        name = request.form['name']
        email = request.form['email']
        department = request.form['department']
        semester = request.form['semester']
        
        # Check if student already exists
        existing = Student.query.filter_by(roll_number=roll_number).first()
        if existing:
            flash('Student with this roll number already exists!', 'danger')
            return redirect(url_for('add_student'))
        
        student = Student(roll_number=roll_number, name=name, email=email,
                         department=department, semester=semester)
        db.session.add(student)
        db.session.commit()
        
        # Create user account for student
        user = User(username=roll_number, 
                   password=generate_password_hash(roll_number),
                   role='student',
                   student_id=student.id)
        db.session.add(user)
        db.session.commit()
        
        flash('Student added successfully', 'success')
        return redirect(url_for('manage_students'))
    
    return render_template('add_student.html')

@app.route('/admin/student/edit/<int:id>', methods=['GET', 'POST'])
@login_required
@admin_required
def edit_student(id):
    student = Student.query.get_or_404(id)
    if request.method == 'POST':
        student.name = request.form['name']
        student.email = request.form['email']
        student.department = request.form['department']
        student.semester = request.form['semester']
        db.session.commit()
        flash('Student updated successfully', 'success')
        return redirect(url_for('manage_students'))
    
    return render_template('edit_student.html', student=student)

@app.route('/admin/student/delete/<int:id>')
@login_required
@admin_required
def delete_student(id):
    student = Student.query.get_or_404(id)
    # Delete associated marks and user
    Marks.query.filter_by(student_id=id).delete()
    Attendance.query.filter_by(student_id=id).delete()
    User.query.filter_by(student_id=id).delete()
    db.session.delete(student)
    db.session.commit()
    flash('Student deleted successfully', 'success')
    return redirect(url_for('manage_students'))

@app.route('/admin/subjects')
@login_required
@admin_required
def manage_subjects():
    subjects = Subject.query.all()
    return render_template('subjects.html', subjects=subjects)

@app.route('/admin/subject/add', methods=['GET', 'POST'])
@login_required
@admin_required
def add_subject():
    if request.method == 'POST':
        subject_code = request.form['subject_code']
        subject_name = request.form['subject_name']
        department = request.form['department']
        semester = request.form['semester']
        credits = request.form['credits']
        
        # Check if subject already exists
        existing = Subject.query.filter_by(subject_code=subject_code).first()
        if existing:
            flash('Subject with this code already exists!', 'danger')
            return redirect(url_for('add_subject'))
        
        subject = Subject(subject_code=subject_code, subject_name=subject_name,
                         department=department, semester=semester, credits=credits)
        db.session.add(subject)
        db.session.commit()
        flash('Subject added successfully', 'success')
        return redirect(url_for('manage_subjects'))
    
    return render_template('add_subject.html')

@app.route('/admin/subject/edit/<int:id>', methods=['GET', 'POST'])
@login_required
@admin_required
def edit_subject(id):
    subject = Subject.query.get_or_404(id)
    if request.method == 'POST':
        subject.subject_name = request.form['subject_name']
        subject.department = request.form['department']
        subject.semester = request.form['semester']
        subject.credits = request.form['credits']
        db.session.commit()
        flash('Subject updated successfully', 'success')
        return redirect(url_for('manage_subjects'))
    
    return render_template('edit_subject.html', subject=subject)

@app.route('/admin/subject/delete/<int:id>')
@login_required
@admin_required
def delete_subject(id):
    subject = Subject.query.get_or_404(id)
    # Delete associated marks and attendance
    Marks.query.filter_by(subject_id=id).delete()
    Attendance.query.filter_by(subject_id=id).delete()
    db.session.delete(subject)
    db.session.commit()
    flash('Subject deleted successfully', 'success')
    return redirect(url_for('manage_subjects'))

@app.route('/admin/marks')
@login_required
@admin_required
def manage_marks():
    students = Student.query.all()
    subjects = Subject.query.all()
    marks = Marks.query.all()
    return render_template('marks.html', students=students, subjects=subjects, marks=marks)

@app.route('/admin/marks/add', methods=['GET', 'POST'])
@login_required
@admin_required
def add_marks():
    if request.method == 'POST':
        student_id = request.form['student_id']
        subject_id = request.form['subject_id']
        marks_obtained = request.form['marks_obtained']
        
        # Validate marks range
        if float(marks_obtained) < 0 or float(marks_obtained) > 100:
            flash('Marks must be between 0 and 100', 'danger')
            return redirect(url_for('add_marks'))
        
        # Check if marks already exist
        existing = Marks.query.filter_by(student_id=student_id, subject_id=subject_id).first()
        if existing:
            existing.marks_obtained = marks_obtained
            flash('Marks updated successfully', 'success')
        else:
            marks = Marks(student_id=student_id, subject_id=subject_id, marks_obtained=marks_obtained)
            db.session.add(marks)
            flash('Marks added successfully', 'success')
        
        db.session.commit()
        return redirect(url_for('manage_marks'))
    
    students = Student.query.all()
    subjects = Subject.query.all()
    return render_template('add_marks.html', students=students, subjects=subjects)

@app.route('/admin/upload-csv', methods=['GET', 'POST'])
@login_required
@admin_required
def upload_csv():
    if request.method == 'POST':
        if 'csv_file' not in request.files:
            flash('No file uploaded', 'danger')
            return redirect(request.url)
        
        file = request.files['csv_file']
        if file.filename == '':
            flash('No file selected', 'danger')
            return redirect(request.url)
        
        if file and file.filename.endswith('.csv'):
            try:
                stream = io.StringIO(file.stream.read().decode("UTF8"), newline=None)
                csv_input = csv.reader(stream)
                header = next(csv_input)  # Skip header
                
                success_count = 0
                error_count = 0
                
                for row_num, row in enumerate(csv_input, start=2):
                    if len(row) < 3:
                        error_count += 1
                        continue
                    
                    roll_number, subject_code, marks_obtained = row[0].strip(), row[1].strip(), row[2].strip()
                    
                    try:
                        marks_value = float(marks_obtained)
                        if marks_value < 0 or marks_value > 100:
                            error_count += 1
                            continue
                    except ValueError:
                        error_count += 1
                        continue
                    
                    student = Student.query.filter_by(roll_number=roll_number).first()
                    subject = Subject.query.filter_by(subject_code=subject_code).first()
                    
                    if student and subject:
                        existing = Marks.query.filter_by(student_id=student.id, subject_id=subject.id).first()
                        if existing:
                            existing.marks_obtained = marks_value
                        else:
                            marks = Marks(student_id=student.id, subject_id=subject.id, marks_obtained=marks_value)
                            db.session.add(marks)
                        success_count += 1
                    else:
                        error_count += 1
                
                db.session.commit()
                flash(f'Uploaded {success_count} marks records successfully. {error_count} errors.', 'success')
                return redirect(url_for('manage_marks'))
            except Exception as e:
                flash(f'Error processing CSV: {str(e)}', 'danger')
                return redirect(request.url)
    
    return render_template('upload_csv.html')

@app.route('/student/dashboard')
@login_required
def student_dashboard():
    if session['role'] != 'admin':
        user = User.query.get(session['user_id'])
        student = user.student
        if student:
            return render_template('student_dashboard.html', student=student)
    return redirect(url_for('admin_dashboard'))

@app.route('/student/marksheet')
@login_required
def student_marksheet():
    user = User.query.get(session['user_id'])
    student = user.student
    
    marks_data = []
    total_grade_points = 0
    total_credits = 0
    
    for mark in student.marks:
        grade_point, grade, classification = get_grade_point(mark.marks_obtained)
        marks_data.append({
            'subject_name': mark.subject.subject_name,
            'subject_code': mark.subject.subject_code,
            'marks': mark.marks_obtained,
            'grade_point': grade_point,
            'grade': grade,
            'credits': mark.subject.credits,
            'classification': classification
        })
        total_grade_points += grade_point * mark.subject.credits
        total_credits += mark.subject.credits
    
    cgpa = total_grade_points / total_credits if total_credits > 0 else 0
    
    if cgpa >= 9:
        overall_grade = 'Distinction'
    elif cgpa >= 8:
        overall_grade = 'First Class'
    elif cgpa >= 7:
        overall_grade = 'Second Class'
    elif cgpa >= 6:
        overall_grade = 'Pass Class'
    else:
        overall_grade = 'Needs Improvement'
    
    # ADD THIS LINE - Get current date
    now = datetime.now()
    
    return render_template('marksheet.html', student=student, marks_data=marks_data, 
                         cgpa=round(cgpa, 2), overall_grade=overall_grade, now=now)
@app.route('/student/analytics')
@login_required
def student_analytics():
    user = User.query.get(session['user_id'])
    student = user.student
    
    # Get marks data for charts
    subjects = []
    marks_values = []
    avg_marks = []
    
    for mark in student.marks:
        subjects.append(mark.subject.subject_name)
        marks_values.append(mark.marks_obtained)
        
        # Calculate class average for this subject
        all_marks = Marks.query.filter_by(subject_id=mark.subject_id).all()
        avg = sum([m.marks_obtained for m in all_marks]) / len(all_marks) if all_marks else 0
        avg_marks.append(round(avg, 2))
    
    # Detect weak subjects (marks below 50)
    weak_subjects = []
    for mark in student.marks:
        if mark.marks_obtained < 50:
            weak_subjects.append({
                'subject': mark.subject.subject_name,
                'marks': mark.marks_obtained,
                'suggestion': 'Focus on basics and practice regularly'
            })
    
    # Calculate attendance
    attendance_data = []
    for attendance in student.attendances:
        percentage = (attendance.attended_classes / attendance.total_classes * 100) if attendance.total_classes > 0 else 0
        attendance_data.append({
            'subject': attendance.subject.subject_name,
            'percentage': round(percentage, 2),
            'status': 'Good' if percentage >= 75 else 'Needs Improvement'
        })
    
    return render_template('student_analytics.html', student=student, subjects=subjects,
                         marks_values=marks_values, avg_marks=avg_marks,
                         weak_subjects=weak_subjects, attendance_data=attendance_data)

@app.route('/api/chart-data/<int:student_id>')
def chart_data(student_id):
    student = Student.query.get_or_404(student_id)
    subjects = []
    student_marks = []
    class_avg = []
    
    for mark in student.marks:
        subjects.append(mark.subject.subject_name)
        student_marks.append(mark.marks_obtained)
        all_marks = Marks.query.filter_by(subject_id=mark.subject_id).all()
        avg = sum([m.marks_obtained for m in all_marks]) / len(all_marks) if all_marks else 0
        class_avg.append(round(avg, 2))
    
    return jsonify({
        'subjects': subjects,
        'student_marks': student_marks,
        'class_average': class_avg
    })

# PDF download function disabled - using browser print instead
# @app.route('/student/download-marksheet')
# @login_required
# def download_marksheet():
#     try:
#         from weasyprint import HTML
#         import tempfile
#         
#         user = User.query.get(session['user_id'])
#         student = user.student
#         
#         marks_data = []
#         total_grade_points = 0
#         total_credits = 0
#         
#         for mark in student.marks:
#             grade_point, grade, classification = get_grade_point(mark.marks_obtained)
#             marks_data.append({
#                 'subject_name': mark.subject.subject_name,
#                 'marks': mark.marks_obtained,
#                 'grade': grade,
#                 'credits': mark.subject.credits
#             })
#             total_grade_points += grade_point * mark.subject.credits
#             total_credits += mark.subject.credits
#         
#         cgpa = total_grade_points / total_credits if total_credits > 0 else 0
#         
#         rendered = render_template('marksheet_pdf.html', student=student, marks_data=marks_data, cgpa=round(cgpa, 2))
#         
#         with tempfile.NamedTemporaryFile(delete=True, suffix='.html', mode='w', encoding='utf-8') as tmp_html:
#             tmp_html.write(rendered)
#             tmp_html.flush()
#             pdf = HTML(filename=tmp_html.name).write_pdf()
#         
#         return send_file(BytesIO(pdf), download_name=f'marksheet_{student.roll_number}.pdf', as_attachment=True)
#     except Exception as e:
#         flash(f'Error generating PDF: {str(e)}. Please ensure weasyprint is installed correctly.', 'danger')
#         return redirect(url_for('student_marksheet'))

@app.route('/student/download-pdf')
@login_required
def download_pdf():
    try:
        import pdfkit
        from io import BytesIO
        
        user = User.query.get(session['user_id'])
        student = user.student
        
        marks_data = []
        total_grade_points = 0
        total_credits = 0
        
        for mark in student.marks:
            grade_point, grade, classification = get_grade_point(mark.marks_obtained)
            marks_data.append({
                'subject_name': mark.subject.subject_name,
                'subject_code': mark.subject.subject_code,
                'marks': mark.marks_obtained,
                'grade_point': grade_point,
                'grade': grade,
                'credits': mark.subject.credits,
                'classification': classification
            })
            total_grade_points += grade_point * mark.subject.credits
            total_credits += mark.subject.credits
        
        cgpa = total_grade_points / total_credits if total_credits > 0 else 0
        
        if cgpa >= 9:
            overall_grade = 'Distinction'
        elif cgpa >= 8:
            overall_grade = 'First Class'
        elif cgpa >= 7:
            overall_grade = 'Second Class'
        elif cgpa >= 6:
            overall_grade = 'Pass Class'
        else:
            overall_grade = 'Needs Improvement'
        
        now = datetime.now()
        
        # Render HTML
        rendered_html = render_template('marksheet_pdf.html', student=student, marks_data=marks_data,
                         cgpa=round(cgpa, 2), overall_grade=overall_grade, now=now)
        
        # Convert HTML to PDF
        config = pdfkit.configuration(wkhtmltopdf=r'C:\Program Files\wkhtmltopdf\bin\wkhtmltopdf.exe')
        pdf = pdfkit.from_string(rendered_html, False, configuration=config)
        
        # Send as downloadable file
        return send_file(
            BytesIO(pdf),
            download_name=f'marksheet_{student.roll_number}.pdf',
            as_attachment=True,
            mimetype='application/pdf'
        )
        
    except Exception as e:
        flash(f'Error generating PDF: {str(e)}. Please install wkhtmltopdf.', 'danger')
        return redirect(url_for('student_marksheet'))
if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        
        # Create admin user if not exists
        admin = User.query.filter_by(username='admin').first()
        if not admin:
            admin = User(username='admin', password=generate_password_hash('admin123'), role='admin')
            db.session.add(admin)
            db.session.commit()
            print("=" * 50)
            print("✅ Admin user created successfully!")
            print("   Username: admin")
            print("   Password: admin123")
            print("=" * 50)
        
        # Create sample data if no students exist
        if Student.query.count() == 0:
            print("\n📚 Creating sample data...")
            
            # Create sample subjects
            subjects = [
                Subject(subject_code='CS101', subject_name='Programming Fundamentals', department='CS', semester=1, credits=4),
                Subject(subject_code='CS102', subject_name='Data Structures', department='CS', semester=1, credits=4),
                Subject(subject_code='CS103', subject_name='Database Systems', department='CS', semester=1, credits=3),
                Subject(subject_code='CS104', subject_name='Web Development', department='CS', semester=1, credits=3),
            ]
            for subject in subjects:
                db.session.add(subject)
            
            # Create sample students
            students = [
                Student(roll_number='STU001', name='John Doe', email='john@example.com', department='Computer Science', semester=1),
                Student(roll_number='STU002', name='Jane Smith', email='jane@example.com', department='Computer Science', semester=1),
                Student(roll_number='STU003', name='Bob Wilson', email='bob@example.com', department='Computer Science', semester=1),
            ]
            for student in students:
                db.session.add(student)
            
            db.session.commit()
            
            # Create sample marks
            sample_marks = [
                (1, 1, 85), (1, 2, 78), (1, 3, 92), (1, 4, 88),
                (2, 1, 65), (2, 2, 70), (2, 3, 85), (2, 4, 72),
                (3, 1, 45), (3, 2, 52), (3, 3, 48), (3, 4, 55),
            ]
            for student_id, subject_id, marks in sample_marks:
                marks_entry = Marks(student_id=student_id, subject_id=subject_id, marks_obtained=marks)
                db.session.add(marks_entry)
            
            # Create sample attendance
            attendance_records = [
                Attendance(student_id=1, subject_id=1, total_classes=30, attended_classes=28),
                Attendance(student_id=1, subject_id=2, total_classes=30, attended_classes=25),
                Attendance(student_id=1, subject_id=3, total_classes=30, attended_classes=27),
                Attendance(student_id=1, subject_id=4, total_classes=30, attended_classes=29),
                Attendance(student_id=2, subject_id=1, total_classes=30, attended_classes=20),
                Attendance(student_id=2, subject_id=2, total_classes=30, attended_classes=22),
                Attendance(student_id=2, subject_id=3, total_classes=30, attended_classes=21),
                Attendance(student_id=2, subject_id=4, total_classes=30, attended_classes=23),
                Attendance(student_id=3, subject_id=1, total_classes=30, attended_classes=15),
                Attendance(student_id=3, subject_id=2, total_classes=30, attended_classes=18),
                Attendance(student_id=3, subject_id=3, total_classes=30, attended_classes=16),
                Attendance(student_id=3, subject_id=4, total_classes=30, attended_classes=17),
            ]
            for attendance in attendance_records:
                db.session.add(attendance)
            
            db.session.commit()
            
            # Create student user accounts
            for student in students:
                existing_user = User.query.filter_by(username=student.roll_number).first()
                if not existing_user:
                    user = User(username=student.roll_number, password=generate_password_hash(student.roll_number), role='student', student_id=student.id)
                    db.session.add(user)
            
            db.session.commit()
            print("✅ Sample data created successfully!")
            print("\n📋 Sample Student Logins:")
            for student in students:
                print(f"   Username: {student.roll_number}, Password: {student.roll_number}")
            print("\n📊 Sample data includes:")
            print(f"   - {len(subjects)} subjects")
            print(f"   - {len(students)} students")
            print(f"   - {len(sample_marks)} marks records")
            print(f"   - {len(attendance_records)} attendance records")
    
    print("\n" + "=" * 50)
    print("🚀 Server starting...")
    print("📍 Visit: http://127.0.0.1:5000")
    print("=" * 50)
    app.run(debug=True)