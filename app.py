import os
import cv2
import face_recognition
import numpy as np
import sqlite3
from flask import Flask, render_template, request, redirect, url_for, flash, Response, session
from datetime import datetime
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = "supersecretkey"

# Load known faces and their names from the database
def load_known_faces():
    conn = sqlite3.connect('security_logs.db')
    c = conn.cursor()
    c.execute("SELECT name, image_path FROM registered_users")
    data = c.fetchall()
    conn.close()
    known_faces = []
    known_names = []
    for name, img_path in data:
        image = face_recognition.load_image_file(img_path)
        encodings = face_recognition.face_encodings(image)
        if encodings:
            known_faces.append(encodings[0])
            known_names.append(name)
    return known_faces, known_names

known_faces, known_names = load_known_faces()

# Initialize SQLite database
def init_db():
    conn = sqlite3.connect('security_logs.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS security_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT,
                    user_id TEXT,
                    time TEXT
                )''')
    c.execute('''CREATE TABLE IF NOT EXISTS registered_users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT,
                    user_id TEXT,
                    image_path TEXT
                )''')
    conn.commit()
    conn.close()

init_db()

@app.route('/')
def index():
    conn = sqlite3.connect('security_logs.db')
    c = conn.cursor()
    c.execute("SELECT name, user_id, time FROM security_logs ORDER BY id DESC")
    logs = c.fetchall()
    c.execute("SELECT COUNT(*) FROM registered_users")
    totalreg = c.fetchone()[0]
    conn.close()
    return render_template('index.html', logs=logs, totalreg=totalreg)

@app.route('/register', methods=['POST'])
def register():
    name = request.form['name']
    user_id = request.form['id']
    file = request.files['image']
    if file:
        filename = secure_filename(file.filename)
        file_path = os.path.join("static/uploads", filename)
        file.save(file_path)
        conn = sqlite3.connect('security_logs.db')
        c = conn.cursor()
        c.execute("INSERT INTO registered_users (name, user_id, image_path) VALUES (?, ?, ?)", (name, user_id, file_path))
        conn.commit()
        conn.close()
        flash("User registered successfully!", "success")
        global known_faces, known_names
        known_faces, known_names = load_known_faces()
    return redirect(url_for('index'))

@app.route('/detect')
def detect():
    def generate_frames():
        cap = cv2.VideoCapture(0)
        while True:
            success, frame = cap.read()
            if not success:
                break
            small_frame = cv2.resize(frame, (0, 0), fx=0.25, fy=0.25)
            rgb_frame = cv2.cvtColor(small_frame, cv2.COLOR_BGR2RGB)
            face_locations = face_recognition.face_locations(rgb_frame)
            face_encodings = face_recognition.face_encodings(rgb_frame, face_locations)
            for face_encoding, face_location in zip(face_encodings, face_locations):
                matches = face_recognition.compare_faces(known_faces, face_encoding)
                name = "Unknown"
                if True in matches:
                    first_match_index = matches.index(True)
                    name = known_names[first_match_index]
                top, right, bottom, left = face_location
                top, right, bottom, left = top * 4, right * 4, bottom * 4, left * 4
                color = (0, 255, 0) if name != "Unknown" else (0, 0, 255)
                cv2.rectangle(frame, (left, top), (right, bottom), color, 2)
                cv2.putText(frame, name, (left, top - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)
                conn = sqlite3.connect('security_logs.db')
                c = conn.cursor()
                c.execute("INSERT INTO security_logs (name, user_id, time) VALUES (?, ?, ?)",
                          (name, name if name != "Unknown" else "N/A", datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
                conn.commit()
                conn.close()
            ret, buffer = cv2.imencode('.jpg', frame)
            frame = buffer.tobytes()
            yield (b'--frame\r\n' b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n')
        cap.release()

    return Response(generate_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

if __name__ == '__main__':
    app.run(debug=True)
