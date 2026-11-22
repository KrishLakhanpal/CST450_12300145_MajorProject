import tkinter as tk
from datetime import date, datetime
from tkinter import messagebox, ttk

from app import create_app
from app.extensions import db
from app.models import Application, Drive, Stage
from kiosk import face

NAVY = "#13294b"
GOLD = "#c8962e"


class Kiosk:
    def __init__(self, root, app):
        self.root = root
        self.app = app
        self.faces_dir = app.config["FACES_FOLDER"]
        self.drives = []
        self.rows = []

        root.title("DAV Placement Cell - Interview Check-in")
        root.geometry("760x560")
        root.configure(bg="white")

        header = tk.Frame(root, bg=NAVY, height=70)
        header.pack(fill="x")
        tk.Label(header, text="Interview Check-in", bg=NAVY, fg="white",
                 font=("Segoe UI", 18, "bold")).pack(side="left", padx=20, pady=16)
        tk.Label(header, text="DAV University", bg=NAVY, fg=GOLD,
                 font=("Segoe UI", 11, "bold")).pack(side="right", padx=20)

        top = tk.Frame(root, bg="white")
        top.pack(fill="x", padx=20, pady=(16, 6))
        tk.Label(top, text="Drive", bg="white", font=("Segoe UI", 10, "bold")).pack(side="left")
        self.drive_box = ttk.Combobox(top, state="readonly", width=50)
        self.drive_box.pack(side="left", padx=10)
        self.drive_box.bind("<<ComboboxSelected>>", lambda e: self.load_candidates())

        columns = ("roll", "name", "status", "face", "checked")
        self.table = ttk.Treeview(root, columns=columns, show="headings", height=14)
        for col, title, width in [("roll", "Roll No", 100), ("name", "Name", 220), ("status", "Stage", 110),
                                  ("face", "Face", 110), ("checked", "Checked in", 150)]:
            self.table.heading(col, text=title)
            self.table.column(col, width=width)
        self.table.pack(fill="both", expand=True, padx=20, pady=6)

        buttons = tk.Frame(root, bg="white")
        buttons.pack(fill="x", padx=20, pady=(6, 18))
        self.button(buttons, "Verify and check in", self.check_in, NAVY, "white")
        self.button(buttons, "Register face", self.register_face, GOLD, NAVY)
        self.button(buttons, "Refresh", self.load_drives, "#e8edf5", NAVY)

        self.load_drives()

    def button(self, parent, text, command, bg, fg):
        tk.Button(parent, text=text, command=command, bg=bg, fg=fg, relief="flat",
                  font=("Segoe UI", 10, "bold"), padx=16, pady=8, cursor="hand2").pack(side="left", padx=(0, 10))

    def load_drives(self):
        with self.app.app_context():
            drives = Drive.query.filter(Drive.drive_date >= date.today()).order_by(Drive.drive_date).all()
            self.drives = [(d.id, f"{d.company} - {d.role} ({d.drive_date:%d %b %Y})") for d in drives]
        self.drive_box["values"] = [label for _, label in self.drives]
        if self.drives:
            self.drive_box.current(0)
        else:
            self.drive_box.set("No upcoming drives")
        self.load_candidates()

    def load_candidates(self):
        self.table.delete(*self.table.get_children())
        self.rows = []
        index = self.drive_box.current()
        if index < 0 or not self.drives:
            return
        with self.app.app_context():
            apps = (Application.query.filter_by(drive_id=self.drives[index][0])
                    .join(Stage).filter(Stage.checkin.is_(True)).all())
            self.rows = [(a.id, a.student_id, a.student.name, a.student.roll_no, a.stage.name,
                          a.checked_in, a.checked_in_at) for a in apps]
        for app_id, student_id, name, roll, status, checked, checked_at in self.rows:
            registered = "Registered" if face.has_samples(self.faces_dir, student_id) else "Not registered"
            when = checked_at.strftime("%d %b, %I:%M %p") if checked and checked_at else "No"
            self.table.insert("", "end", iid=str(app_id), values=(roll, name, status, registered, when))

    def selected(self):
        selection = self.table.selection()
        if not selection:
            messagebox.showwarning("Select a student", "Select a student from the list first.")
            return None
        return next(r for r in self.rows if str(r[0]) == selection[0])

    def register_face(self):
        row = self.selected()
        if not row:
            return
        messagebox.showinfo("Register face", f"{row[2]}, look at the camera. Samples are captured automatically.")
        try:
            done = face.register(self.faces_dir, row[1])
        except face.CameraError as e:
            messagebox.showerror("Camera", str(e))
            return
        if done:
            messagebox.showinfo("Registered", f"Face registered for {row[2]}.")
        self.load_candidates()

    def check_in(self):
        row = self.selected()
        if not row:
            return
        app_id, student_id, name = row[0], row[1], row[2]
        if row[5]:
            messagebox.showinfo("Already checked in", f"{name} is already checked in.")
            return
        if not face.has_samples(self.faces_dir, student_id):
            messagebox.showwarning("Not registered", "Register this student's face first.")
            return
        try:
            matched = face.verify(self.faces_dir, student_id)
        except face.CameraError as e:
            messagebox.showerror("Camera", str(e))
            return
        if matched is None:
            return
        if not matched:
            messagebox.showerror("Not verified", "Face did not match. Please contact the placement desk.")
            return
        with self.app.app_context():
            application = db.session.get(Application, app_id)
            application.checked_in = True
            application.checked_in_at = datetime.now()
            db.session.commit()
        messagebox.showinfo("Checked in", f"Welcome {name}. You are checked in for your interview.")
        self.load_candidates()


def main():
    root = tk.Tk()
    Kiosk(root, create_app())
    root.mainloop()


if __name__ == "__main__":
    main()
