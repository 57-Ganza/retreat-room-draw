from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, send_file
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
import random
import os
import tempfile

app = Flask(__name__, instance_relative_config=True)
app.secret_key = "change-this-secret-key-before-hosting"

os.makedirs(app.instance_path, exist_ok=True)

app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + os.path.join(app.instance_path, "rooms.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "admin123"

db = SQLAlchemy(app)


class Room(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    room_number = db.Column(db.String(80), unique=True, nullable=False)
    capacity = db.Column(db.Integer, nullable=False)

    assignments = db.relationship("Assignment", backref="room", cascade="all, delete-orphan")

    @property
    def occupied(self):
        return len(self.assignments)

    @property
    def remaining(self):
        return self.capacity - self.occupied

    @property
    def status(self):
        if self.occupied == 0:
            return "Empty"
        if self.remaining <= 0:
            return "Full"
        return "Available"


class Assignment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    participant_name = db.Column(db.String(120), unique=True, nullable=False)
    room_id = db.Column(db.Integer, db.ForeignKey("room.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


with app.app_context():
    db.create_all()


def admin_required(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        if not session.get("admin_logged_in"):
            return redirect(url_for("login"))
        return func(*args, **kwargs)
    return wrapper


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/draw", methods=["POST"])
def draw():
    name = request.form.get("name", "").strip()

    if not name:
        flash("Please enter your full name.", "error")
        return redirect(url_for("index"))

    existing = Assignment.query.filter(
        db.func.lower(Assignment.participant_name) == name.lower()
    ).first()

    if existing:
        return render_template(
            "result.html",
            name=existing.participant_name,
            room=existing.room.room_number,
            message="You already drew your room."
        )

    available_rooms = [room for room in Room.query.all() if room.remaining > 0]

    if not available_rooms:
        return render_template(
            "result.html",
            name=name,
            room="No room available",
            message="All rooms are currently full."
        )

    chosen_room = random.choice(available_rooms)

    assignment = Assignment(
        participant_name=name,
        room_id=chosen_room.id
    )

    db.session.add(assignment)
    db.session.commit()

    return render_template(
        "result.html",
        name=name,
        room=chosen_room.room_number,
        message="Your room has been assigned."
    )


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("admin_logged_in"):
        return redirect(url_for("admin"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()

        if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
            session["admin_logged_in"] = True
            flash("Welcome back, admin.", "success")
            return redirect(url_for("admin"))

        flash("Invalid username or password.", "error")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/admin")
@admin_required
def admin():
    rooms = Room.query.order_by(Room.room_number.asc()).all()
    assignments = Assignment.query.order_by(Assignment.created_at.desc()).all()

    total_rooms = len(rooms)
    total_capacity = sum(room.capacity for room in rooms)
    total_assigned = len(assignments)
    remaining_spaces = total_capacity - total_assigned
    occupancy_percent = round((total_assigned / total_capacity) * 100, 1) if total_capacity > 0 else 0

    return render_template(
        "admin.html",
        rooms=rooms,
        assignments=assignments,
        total_rooms=total_rooms,
        total_capacity=total_capacity,
        total_assigned=total_assigned,
        remaining_spaces=remaining_spaces,
        occupancy_percent=occupancy_percent
    )


@app.route("/room/add", methods=["POST"])
@admin_required
def add_room():
    room_number = request.form.get("room_number", "").strip()
    capacity_raw = request.form.get("capacity", "").strip()

    if not room_number or not capacity_raw:
        flash("Room number and capacity are required.", "error")
        return redirect(url_for("admin"))

    try:
        capacity = int(capacity_raw)
    except ValueError:
        flash("Capacity must be a number.", "error")
        return redirect(url_for("admin"))

    if capacity < 1:
        flash("Capacity must be at least 1.", "error")
        return redirect(url_for("admin"))

    existing = Room.query.filter(
        db.func.lower(Room.room_number) == room_number.lower()
    ).first()

    if existing:
        flash("That room already exists.", "error")
        return redirect(url_for("admin"))

    db.session.add(Room(room_number=room_number, capacity=capacity))
    db.session.commit()

    flash("Room added successfully.", "success")
    return redirect(url_for("admin"))


@app.route("/room/<int:room_id>/edit", methods=["POST"])
@admin_required
def edit_room(room_id):
    room = Room.query.get_or_404(room_id)

    room_number = request.form.get("room_number", "").strip()
    capacity_raw = request.form.get("capacity", "").strip()

    try:
        capacity = int(capacity_raw)
    except ValueError:
        flash("Capacity must be a number.", "error")
        return redirect(url_for("admin"))

    if capacity < room.occupied:
        flash("Capacity cannot be lower than the number of people already assigned.", "error")
        return redirect(url_for("admin"))

    duplicate = Room.query.filter(
        db.func.lower(Room.room_number) == room_number.lower(),
        Room.id != room.id
    ).first()

    if duplicate:
        flash("Another room already uses that room number.", "error")
        return redirect(url_for("admin"))

    room.room_number = room_number
    room.capacity = capacity
    db.session.commit()

    flash("Room updated successfully.", "success")
    return redirect(url_for("admin"))


@app.route("/room/<int:room_id>/delete", methods=["POST"])
@admin_required
def delete_room(room_id):
    room = Room.query.get_or_404(room_id)

    if room.occupied > 0:
        flash("You cannot delete a room that already has people assigned.", "error")
        return redirect(url_for("admin"))

    db.session.delete(room)
    db.session.commit()

    flash("Room deleted.", "success")
    return redirect(url_for("admin"))


@app.route("/assignment/<int:assignment_id>/delete", methods=["POST"])
@admin_required
def delete_assignment(assignment_id):
    assignment = Assignment.query.get_or_404(assignment_id)

    db.session.delete(assignment)
    db.session.commit()

    flash("Assignment removed.", "success")
    return redirect(url_for("admin"))


@app.route("/reset-assignments", methods=["POST"])
@admin_required
def reset_assignments():
    Assignment.query.delete()
    db.session.commit()

    flash("All assignments were reset. Rooms are still saved.", "success")
    return redirect(url_for("admin"))


@app.route("/reset-all", methods=["POST"])
@admin_required
def reset_all():
    Assignment.query.delete()
    Room.query.delete()
    db.session.commit()

    flash("Everything was reset.", "success")
    return redirect(url_for("admin"))


@app.route("/export")
@admin_required
def export_pdf():
    assignments = Assignment.query.order_by(Assignment.created_at.desc()).all()

    temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf")
    pdf_path = temp_file.name
    temp_file.close()

    c = canvas.Canvas(pdf_path, pagesize=A4)
    width, height = A4

    y = height - 60

    c.setFont("Helvetica-Bold", 22)
    c.drawString(50, y, "Retreat Room Assignment Report")

    y -= 35
    c.setFont("Helvetica", 10)
    c.drawString(50, y, f"Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M')}")

    y -= 40
    c.setFont("Helvetica-Bold", 11)
    c.drawString(50, y, "Participant")
    c.drawString(260, y, "Room")
    c.drawString(390, y, "Date Assigned")

    y -= 15
    c.line(50, y, width - 50, y)
    y -= 25

    c.setFont("Helvetica", 10)

    for assignment in assignments:
        if y < 70:
            c.showPage()
            y = height - 60

            c.setFont("Helvetica-Bold", 11)
            c.drawString(50, y, "Participant")
            c.drawString(260, y, "Room")
            c.drawString(390, y, "Date Assigned")

            y -= 15
            c.line(50, y, width - 50, y)
            y -= 25
            c.setFont("Helvetica", 10)

        c.drawString(50, y, assignment.participant_name[:30])
        c.drawString(260, y, assignment.room.room_number[:18])
        c.drawString(390, y, assignment.created_at.strftime("%Y-%m-%d %H:%M"))

        y -= 22

    c.save()

    return send_file(
        pdf_path,
        as_attachment=True,
        download_name="room_assignments_report.pdf",
        mimetype="application/pdf"
    )


if __name__ == "__main__":
    app.run(debug=True)