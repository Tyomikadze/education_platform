from flask import Flask, render_template, request, redirect, url_for, session, flash, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import os
from datetime import datetime
from sqlalchemy import or_

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your_secret_key_change_in_production'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'
app.config['UPLOAD_FOLDER'] = 'uploads'
db = SQLAlchemy(app)

# Создаём папку для загрузок
if not os.path.exists(app.config['UPLOAD_FOLDER']):
    os.makedirs(app.config['UPLOAD_FOLDER'])

# === МОДЕЛИ БД ===
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    last_name = db.Column(db.String(80), nullable=False)     # Фамилия
    first_name = db.Column(db.String(80), nullable=False)    # Имя
    username = db.Column(db.String(80), unique=True, nullable=False)  # Логин
    password = db.Column(db.String(120), nullable=False)     # Пароль
    phone = db.Column(db.String(20), nullable=False)         # Телефон
    group = db.Column(db.String(20), nullable=False)         # Группа
    direction = db.Column(db.String(100), nullable=False)    # Направление
    role = db.Column(db.String(20), nullable=False, default='student')
    approved = db.Column(db.Boolean, default=False)

class Event(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), nullable=False)
    date = db.Column(db.DateTime, nullable=False)
    description = db.Column(db.Text)

class Attendance(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    event_id = db.Column(db.Integer, db.ForeignKey('event.id'))
    intending = db.Column(db.Boolean, default=False)
    present = db.Column(db.Boolean, default=False)

class Content(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey('event.id'))
    content = db.Column(db.Text)
    description = db.Column(db.Text)

class ContentPhotos(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    content_id = db.Column(db.Integer, db.ForeignKey('content.id'))
    photo_path = db.Column(db.Text)

class Access(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    content_id = db.Column(db.Integer, db.ForeignKey('content.id'))
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))

#ИНИЦИАЛИЗАЦИЯ БД И ТЕСТОВЫЕ ЮЗЕРЫ
with app.app_context():
    db.create_all()
    if not User.query.filter_by(username='Fedwall').first():
        teacher = User(
            last_name='Крутейший',
            first_name='Хирург',
            username='Fedwall',
            password=generate_password_hash('Urk2ZioII'),
            phone='+79371814979',
            group='Админ',
            direction='Администрирование',
            role='teacher',
            approved=True
        )
        db.session.add(teacher)
        db.session.commit()

#МАРШРУТЫ
@app.route('/')
def index():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return redirect(url_for('dashboard'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password, password) and user.approved:
            session['user_id'] = user.id
            session['role'] = user.role
            session['username'] = user.username
            return redirect(url_for('dashboard'))
        flash('Неверные данные или аккаунт не подтверждён')
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        last_name = request.form['last_name'].strip()
        first_name = request.form['first_name'].strip()
        username = request.form['username'].strip()
        password = request.form['password']
        phone = request.form['phone'].strip()
        group = request.form['group'].strip()
        direction = request.form['direction'].strip()

        # ПРОВЕРКА ГАЛОЧКИ
        if 'privacy_policy' not in request.form:
            flash('Вы должны согласиться на обработку персональных данных!')
            return render_template('register.html')

        # Валидация остальных полей
        if not all([last_name, first_name, username, password, phone, group, direction]):
            flash('Все поля обязательны!')
            return render_template('register.html')

        if User.query.filter_by(username=username).first():
            flash('Логин уже занят')
            return render_template('register.html')

        # Сохранение
        new_user = User(
            last_name=last_name,
            first_name=first_name,
            username=username,
            password=generate_password_hash(password),
            phone=phone,
            group=group,
            direction=direction,
            role='student',
            approved=False
        )
        db.session.add(new_user)
        db.session.commit()
        flash('Регистрация успешна. Ожидайте подтверждения для входа на платформу.')
        return redirect(url_for('login'))

    return render_template('register.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    events = Event.query.order_by(Event.date).all()
    
    # Словарь: event_id → Attendance (только для студентов)
    attendances = {}
    if session.get('role') == 'student':
        user_id = session['user_id']
        for event in events:
            att = Attendance.query.filter_by(user_id=user_id, event_id=event.id).first()
            attendances[event.id] = att
    
    return render_template(
        'dashboard.html',
        events=events,
        attendances=attendances
    )

# Подтверждение пользователей
@app.route('/approve_users')
def approve_users():
    if session.get('role') != 'teacher':
        return redirect(url_for('dashboard'))
    pending = User.query.filter_by(approved=False).all()
    return render_template('approve_users.html', pending=pending)

@app.route('/approve/<int:user_id>')
def approve(user_id):
    if session.get('role') != 'teacher':
        return redirect(url_for('dashboard'))
    user = User.query.get(user_id)
    if user:
        user.approved = True
        db.session.commit()
    return redirect(url_for('approve_users'))

@app.route('/reject/<int:user_id>')
def reject(user_id):
    if session.get('role') != 'teacher':
        return redirect(url_for('dashboard'))
    user = User.query.get(user_id)
    if user:
        db.session.delete(user)
        db.session.commit()
    return redirect(url_for('approve_users'))


# Статистика
@app.route('/statistics')
def statistics():
    if session.get('role') != 'teacher':
        return redirect(url_for('dashboard'))

    search = request.args.get('search', '').strip()
    
    # Студенты с поиском
    students_query = User.query.filter_by(role='student', approved=True)
    if search:
        students_query = students_query.filter(
            or_(
                User.last_name.ilike(f'%{search}%'),
                User.first_name.ilike(f'%{search}%')
            )
        )
    students = students_query.all()

    # Все мероприятия
    events = Event.query.order_by(Event.date).all()

    # Подготовка event_details (только словари)
    event_details = []
    for event in events:
        intending = Attendance.query.filter_by(event_id=event.id, intending=True).all()
        present = Attendance.query.filter_by(event_id=event.id, present=True).all()

        intending_names = []
        present_names = []

        for att in intending:
            user = db.session.get(User, att.user_id)
            if user:
                intending_names.append(f"{user.last_name} {user.first_name}")

        for att in present:
            user = db.session.get(User, att.user_id)
            if user:
                present_names.append(f"{user.last_name} {user.first_name}")

        event_details.append({
            'event': {
                'id': event.id,
                'title': event.title,
                'date': event.date.strftime('%d.%m.%Y %H:%M')
            },
            'intending_count': len(intending),
            'intending_names': intending_names,
            'present_count': len(present),
            'present_names': present_names
        })

    # Статистика по студентам 
    student_stats = []
    for student in students:
        attendances = []
        for event in events:
            att = Attendance.query.filter_by(user_id=student.id, event_id=event.id).first()
            attendances.append({
                'event': {
                    'id': event.id,
                    'title': event.title
                },
                'intending': att.intending if att else False,
                'present': att.present if att else False
            })
        
        intending_count = sum(1 for a in attendances if a['intending'])
        present_count = sum(1 for a in attendances if a['present'])
        
        student_stats.append({
            'student': {
                'id': student.id,
                'last_name': student.last_name,
                'first_name': student.first_name,
                'group': student.group,
                'direction': student.direction
            },
            'intending_count': intending_count,
            'present_count': present_count,
            'attendances': attendances
        })

    # Группировка 
    direction_counts = {}
    group_counts = {}
    for s in User.query.filter_by(role='student', approved=True).all():
        direction_counts[s.direction] = direction_counts.get(s.direction, 0) + 1
        group_counts[s.group] = group_counts.get(s.group, 0) + 1

    return render_template(
        'statistics.html',
        event_details=event_details,
        student_stats=student_stats,
        direction_counts=direction_counts,
        group_counts=group_counts
    )

@app.route('/add_event', methods=['GET', 'POST'])
def add_event():
    if session.get('role') != 'teacher':
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        title = request.form['title']
        date_str = request.form['date']
        description = request.form['description']
        try:
            date = datetime.strptime(date_str, '%Y-%m-%dT%H:%M')
        except ValueError:
            flash('Неверный формат даты')
            return redirect(url_for('add_event'))
        new_event = Event(title=title, date=date, description=description)
        db.session.add(new_event)
        db.session.commit()
        flash('Событие добавлено')
        return redirect(url_for('dashboard'))
    return render_template('add_event.html')

@app.route('/intend/<int:event_id>/<int:intend>')
def intend(event_id, intend):
    if session.get('role') != 'student':
        return redirect(url_for('dashboard'))
    att = Attendance.query.filter_by(user_id=session['user_id'], event_id=event_id).first()
    if not att:
        att = Attendance(user_id=session['user_id'], event_id=event_id)
        db.session.add(att)
    att.intending = bool(intend)
    db.session.commit()
    return redirect(url_for('dashboard'))

@app.route('/mark_presence/<int:event_id>')
def mark_presence(event_id):
    if session.get('role') != 'teacher':
        return redirect(url_for('dashboard'))
    students = User.query.filter_by(role='student', approved=True).all()
    attendances = {s.id: Attendance.query.filter_by(user_id=s.id, event_id=event_id).first() for s in students}
    return render_template('mark_presence.html', event_id=event_id, students=students, attendances=attendances)

@app.route('/set_presence/<int:event_id>/<int:user_id>/<int:present>')
def set_presence(event_id, user_id, present):
    if session.get('role') != 'teacher':
        return redirect(url_for('dashboard'))
    att = Attendance.query.filter_by(user_id=user_id, event_id=event_id).first()
    if not att:
        att = Attendance(user_id=user_id, event_id=event_id)
        db.session.add(att)
    att.present = bool(present)
    db.session.commit()
    return redirect(url_for('mark_presence', event_id=event_id))

@app.route('/add_content/<int:event_id>', methods=['GET', 'POST'])
def add_content(event_id):
    if session.get('role') != 'teacher':
        return redirect(url_for('dashboard'))
    
    event = Event.query.get_or_404(event_id)
    all_students = User.query.filter_by(role='student', approved=True).all()

    if request.method == 'POST':
        description = request.form['description']
        content_text = request.form.get('content', '')
        files = request.files.getlist('files')

        # Создание контента
        new_content = Content(
            event_id=event_id,
            content=content_text,
            description=description
        )
        db.session.add(new_content)
        db.session.flush()  # Чтобы получить new_content.id

        # Загружаем файлы
        for file in files:
            if file and file.filename:
                filename = secure_filename(file.filename)
                file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
                db.session.add(ContentPhotos(content_id=new_content.id, photo_path=filename))

        # Автоматически: присутствующие
        present_attendances = Attendance.query.filter_by(
            event_id=event_id, present=True
        ).all()
        present_user_ids = [att.user_id for att in present_attendances]

        # Ручной выбор
        manual_user_ids = [
            int(uid) for uid in request.form.getlist('access')
            if uid.isdigit()
        ]

        # Объединяем без дубликатов ===
        all_access_ids = set(present_user_ids) | set(manual_user_ids)

        # Добавляем доступ ===
        for user_id in all_access_ids:
            if not Access.query.filter_by(content_id=new_content.id, user_id=user_id).first():
                db.session.add(Access(content_id=new_content.id, user_id=user_id))

        db.session.commit()
        flash('Контент добавлен. Доступ предоставлен присутствующим и выбранным студентам.')
        return redirect(url_for('view_content', event_id=event_id))

    # GET: форма 
    present_students = User.query.join(Attendance).filter(
        Attendance.event_id == event_id,
        Attendance.present == True
    ).all()

    other_students = [
        s for s in all_students
        if s not in present_students
    ]

    return render_template(
        'add_content.html',
        event=event,
        event_id=event_id,
        present_students=present_students,
        other_students=other_students
    )

@app.route('/view_content/<int:event_id>')
def view_content(event_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    event = Event.query.get_or_404(event_id)
    user_id = session['user_id']
    role = session['role']

    # Все контенты мероприятия
    contents = Content.query.filter_by(event_id=event_id).all()
    accessible_contents = []

    for content in contents:
        # Преподаватель видит всё
        if role == 'teacher':
            has_access = True
        else:
            # Студент: проверяем Access ИЛИ присутствие
            has_access = (
                Access.query.filter_by(content_id=content.id, user_id=user_id).first() is not None
                or
                Attendance.query.filter_by(
                    user_id=user_id,
                    event_id=event_id,
                    present=True
                ).first() is not None
            )
        
        if has_access:
            content.photos = ContentPhotos.query.filter_by(content_id=content.id).all()
            accessible_contents.append(content)

    return render_template(
        'view_content.html',
        event=event,
        contents=accessible_contents
    )

@app.route('/delete_content/<int:content_id>')
def delete_content(content_id):
    if session.get('role') != 'teacher':
        return redirect(url_for('dashboard'))
    content = Content.query.get(content_id)
    if content:
        for photo in ContentPhotos.query.filter_by(content_id=content_id).all():
            try:
                os.remove(os.path.join(app.config['UPLOAD_FOLDER'], photo.photo_path))
            except: pass
            db.session.delete(photo)
        Access.query.filter_by(content_id=content_id).delete()
        db.session.delete(content)
        db.session.commit()
        flash('Контент удалён')
    return redirect(url_for('view_content', event_id=content.event_id))



@app.route('/edit_content/<int:content_id>', methods=['GET', 'POST'])
def edit_content(content_id):
    if session.get('role') != 'teacher':
        return redirect(url_for('dashboard'))
    
    content = Content.query.get_or_404(content_id)
    event = Event.query.get_or_404(content.event_id)

    all_students = User.query.filter_by(role='student', approved=True).all()

    if request.method == 'POST':
        content.description = request.form['description']
        content.content = request.form.get('content', '')

        files = request.files.getlist('files')
        for file in files:
            if file and file.filename:
                filename = secure_filename(file.filename)
                file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
                db.session.add(ContentPhotos(content_id=content.id, photo_path=filename))

        # Обновление доступа
        Access.query.filter_by(content_id=content_id).delete()
        present_user_ids = [att.user_id for att in Attendance.query.filter_by(event_id=event.id, present=True).all()]
        manual_user_ids = [int(uid) for uid in request.form.getlist('access') if uid.isdigit()]
        all_access_ids = set(present_user_ids + manual_user_ids)

        for user_id in all_access_ids:
            db.session.add(Access(content_id=content_id, user_id=user_id))

        db.session.commit()
        flash('Контент успешно обновлён')
        return redirect(url_for('view_content', event_id=event.id))

    # GET: Форма с данными
    photos = ContentPhotos.query.filter_by(content_id=content_id).all()
    access_users = [a.user_id for a in Access.query.filter_by(content_id=content_id).all()]

    present_students = User.query.join(Attendance).filter(
        Attendance.event_id == event.id, Attendance.present == True
    ).all()

    other_students = [s for s in all_students if s not in present_students]

    return render_template(
        'edit_content.html',
        content=content,
        event=event,
        photos=photos,
        access_users=access_users,
        present_students=present_students,
        other_students=other_students
    )

# Удаление фото (только teacher)
@app.route('/delete_photo/<int:photo_id>')
def delete_photo(photo_id):
    if session.get('role') != 'teacher':
        return redirect(url_for('dashboard'))
    
    photo = ContentPhotos.query.get_or_404(photo_id)
    content_id = photo.content_id

    try:
        os.remove(os.path.join(app.config['UPLOAD_FOLDER'], photo.photo_path))
    except OSError:
        pass

    db.session.delete(photo)
    db.session.commit()
    flash('Фото удалено')
    return redirect(url_for('edit_content', content_id=content_id))





# НОВАЯ МОДЕЛЬ: Учебные материалы
class Material(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), nullable=False)
    text = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))  # Преподаватель

class MaterialFiles(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    material_id = db.Column(db.Integer, db.ForeignKey('material.id'))
    file_path = db.Column(db.Text)
    file_type = db.Column(db.String(20))  # 'photo', 'video', 'file'



# Новый раздел: Просмотр материалов (для всех)
@app.route('/materials')
def materials():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    all_materials = Material.query.order_by(Material.created_at.desc()).all()
    materials_data = []
    
    for m in all_materials:
        files = MaterialFiles.query.filter_by(material_id=m.id).all()
        photos = [f.file_path for f in files if f.file_type == 'photo']
        videos = [f.file_path for f in files if f.file_type == 'video']
        files_list = [f.file_path for f in files if f.file_type == 'file']
        
        creator = User.query.get(m.user_id)
        
        materials_data.append({
            'material': m,
            'creator': creator,
            'photos': photos,
            'videos': videos,
            'files': files_list
        })
    
    return render_template('materials.html', materials_data=materials_data)

# Новый маршрут: Добавление материала (только teacher)
@app.route('/add_material', methods=['GET', 'POST'])
def add_material():
    if session.get('role') != 'teacher':
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        title = request.form['title']
        text = request.form.get('text', '')
        
        new_material = Material(
            title=title,
            text=text,
            user_id=session['user_id']
        )
        db.session.add(new_material)
        db.session.commit()
        
        files = request.files.getlist('files')
        for file in files:
            if file and file.filename:
                filename = secure_filename(file.filename)
                file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
                
                ext = filename.lower().rsplit('.', 1)[-1]
                if ext in ['jpg', 'jpeg', 'png', 'gif']:
                    file_type = 'photo'
                elif ext in ['mp4', 'avi', 'mov']:
                    file_type = 'video'
                else:
                    file_type = 'file'
                
                db.session.add(MaterialFiles(
                    material_id=new_material.id,
                    file_path=filename,
                    file_type=file_type
                ))
        
        db.session.commit()
        flash('Материал успешно добавлен и доступен всем пользователям')
        return redirect(url_for('materials'))
    
    return render_template('add_material.html')


@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

if __name__ == '__main__':
    # app.run(host='0.0.0.0', port=5000)
    app.run(debug=False)
