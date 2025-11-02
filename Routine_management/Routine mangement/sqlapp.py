from flask import Flask, render_template, request, redirect, session
import pymysql
import random

app = Flask(__name__)
app.secret_key = 'your_secret_key'

# Change DB credentials as needed
db = pymysql.connect(
    host="localhost",
    user="root",
    password="Rutwik",
    database="timetable_db",
    cursorclass=pymysql.cursors.DictCursor
)

time_slots = [
    ("09:00:00", "10:00:00"),
    ("10:00:00", "11:00:00"),
    ("11:00:00", "12:00:00"),
    ("12:00:00", "13:00:00"),
    ("14:00:00", "15:00:00"),
    ("15:00:00", "16:00:00"),
    ("16:00:00", "17:00:00")
]
days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]

def get_db_cursor():
    return db.cursor()

@app.route('/')
def home():
    return render_template('login.html')
@app.route('/logout', methods=['POST'])
def logout():
    session.clear()
    return redirect('/login')





@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        cur = get_db_cursor()
        cur.execute("SELECT * FROM users WHERE username=%s AND password=%s", (username, password))
        user = cur.fetchone()
        if user:
            session['user'] = user
            if user['role'] == 'admin':
                return redirect('/admin')
            else:
                return redirect('/teacher')
        return "Invalid credentials"
    else:
        # GET request, render login form
        return render_template('login.html')



@app.route('/admin')
def admin_dashboard():
    if 'user' not in session or session['user']['role'] != 'admin':
        return redirect('/')
    cur = get_db_cursor()
    cur.execute("SELECT * FROM users WHERE role='teacher'")
    teachers = cur.fetchall()
    cur.execute("SELECT * FROM rooms")
    rooms = cur.fetchall()
    cur.execute("SELECT * FROM subjects")
    subjects = cur.fetchall()
    return render_template('admin_dashboard.html', teachers=teachers, rooms=rooms, subjects=subjects)

@app.route('/add_teacher', methods=['POST'])
def add_teacher():
    username = request.form['username']
    password = request.form['password']
    cur = get_db_cursor()
    cur.execute("INSERT INTO users(username, password, role) VALUES(%s,%s,'teacher')", (username, password))
    db.commit()
    return redirect('/admin')

@app.route('/add_room', methods=['POST'])
def add_room():
    room_number = request.form['room_number']
    cur = get_db_cursor()
    cur.execute("INSERT INTO rooms(room_number) VALUES(%s)", (room_number,))
    db.commit()
    return redirect('/admin')

@app.route('/add_subject', methods=['POST'])
def add_subject():
    name = request.form['name']
    teacher_id = int(request.form['teacher_id'])
    semester = request.form['semester']
    hours_per_week = int(request.form['hours_per_week'])
    cur = get_db_cursor()
    cur.execute(
        "INSERT INTO subjects(name, teacher_id, semester, hours_per_week) VALUES(%s,%s,%s,%s)",
        (name, teacher_id, semester, hours_per_week)
    )
    db.commit()
    return redirect('/admin')
@app.route('/generate_timetable')
def generate_timetable():
    cur = get_db_cursor()
    # Clear existing timetable
    cur.execute("DELETE FROM timetable")
    db.commit()

    # Fetch subjects and rooms
    cur.execute("SELECT * FROM subjects")
    subjects = cur.fetchall()
    cur.execute("SELECT * FROM rooms")
    rooms = cur.fetchall()

    # Define days and time slots
    days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday']
    time_slots = ['09:00:00','10:00:00','11:00:00','12:00:00','14:00:00','15:00:00','16:00:00']

    def split_hours(h):
        chunks = []
        while h > 0:
            if h >= 2:
                chunks.append(2)
                h -= 2
            else:
                chunks.append(1)
                h -= 1
        return chunks

    # Track teacher schedule to avoid conflicts
    teacher_schedule = {teacher['id']: {day: set() for day in days} for teacher in subjects}

    for subj in subjects:
        total_hours = subj['hours_per_week']
        teacher_id = subj['teacher_id']
        subj_id = subj['id']
        semester = subj['semester']
        chunks = split_hours(total_hours)

        for chunk in chunks:
            assigned = False
            tries = 0
            while not assigned and tries < 200:
                tries += 1
                day = random.choice(days)
                start_index = random.randint(0, len(time_slots) - chunk)
                
                # Pick any available room(s) randomly for this chunk
                room = random.choice(rooms)

                # Check teacher conflict only
                conflict_found = False
                for s in range(start_index, start_index + chunk):
                    slot = time_slots[s]
                    if slot in teacher_schedule[teacher_id][day]:
                        conflict_found = True
                        break
                if conflict_found:
                    continue

                # Assign teacher to these slots
                for s in range(start_index, start_index + chunk):
                    slot = time_slots[s]
                    teacher_schedule[teacher_id][day].add(slot)
                    start_t = slot
                    hour = int(start_t.split(":")[0]) + 1
                    end_t = f"{hour:02d}:00:00"
                    cur.execute(
                        "INSERT INTO timetable(subject_id, teacher_id, room_id, day, start_time, end_time) VALUES(%s,%s,%s,%s,%s,%s)",
                        (subj_id, teacher_id, room['id'], day, start_t, end_t)
                    )
                db.commit()
                assigned = True

    # Fetch timetable after generation
    cur.execute("""
        SELECT t.day, TIME_FORMAT(t.start_time,'%H:%i:%s') as start_time,
               TIME_FORMAT(t.end_time,'%H:%i:%s') as end_time,
               s.name AS subject, u.username AS teacher, s.semester, r.room_number
        FROM timetable t
        JOIN subjects s ON t.subject_id = s.id
        JOIN users u ON s.teacher_id = u.id
        JOIN rooms r ON t.room_id = r.id
    """)
    rows = cur.fetchall()

    # Build a grid for template
    timetable_grid = {day: {slot: [] for slot in time_slots} for day in days}
    for r in rows:
        start_time_str = r['start_time']
        timetable_grid[r['day']][start_time_str].append(r)  # list because multiple rooms

    return render_template('full_timetable.html', timetable=timetable_grid, days=days, time_slots=time_slots)


@app.route('/teacher')
def teacher_dashboard():
    if 'user' not in session or session['user']['role'] != 'teacher':
        return redirect('/')

    teacher = session['user']  # Store full user info
    teacher_id = teacher['id']

    cur = get_db_cursor()
    cur.execute("""
        SELECT t.day, TIME_FORMAT(t.start_time, '%%H:%%i:%%s') AS start_time,
               TIME_FORMAT(t.end_time, '%%H:%%i:%%s') AS end_time,
               s.name AS subject, s.semester, r.room_number, u.username AS teacher
        FROM timetable t
        JOIN subjects s ON t.subject_id = s.id
        JOIN rooms r ON t.room_id = r.id
        JOIN users u ON t.teacher_id = u.id
        WHERE t.teacher_id = %s
        ORDER BY FIELD(t.day,'Monday','Tuesday','Wednesday','Thursday','Friday'), t.start_time
    """, (teacher_id,))
    rows = cur.fetchall()

    # Define structure
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
    time_slots = ['09:00:00','10:00:00','11:00:00','12:00:00','14:00:00','15:00:00','16:00:00']
    timetable_grid = {day: {slot: [] for slot in time_slots} for day in days}

    for row in rows:
        if row['day'] in timetable_grid and row['start_time'] in timetable_grid[row['day']]:
            timetable_grid[row['day']][row['start_time']].append(row)

    return render_template(
        'teacher_dashboard.html',
        teacher_name=teacher['username'],  # 👈 Pass teacher name
        timetable=timetable_grid,
        days=days,
        time_slots=time_slots
    )



if __name__ == '__main__':
    app.run(debug=True)
