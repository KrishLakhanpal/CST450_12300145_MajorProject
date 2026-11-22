import os

import cv2
import numpy as np

FACE_SIZE = (200, 200)
SAMPLES = 15
MATCH_DISTANCE = 70
CASCADE = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")


class CameraError(Exception):
    pass


def largest_face(gray):
    faces = CASCADE.detectMultiScale(gray, scaleFactor=1.2, minNeighbors=5, minSize=(80, 80))
    if len(faces) == 0:
        return None, None
    x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
    return (x, y, w, h), cv2.resize(gray[y:y + h, x:x + w], FACE_SIZE)


def run_camera(title, on_face):
    """Shows the webcam and calls on_face(face) for each detected face.
    on_face returns (done, label). Returns True when done, False if cancelled with ESC."""
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        raise CameraError("Could not open the webcam.")
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                raise CameraError("Could not read from the webcam.")
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            box, face = largest_face(gray)
            label = "Looking for a face..."
            if face is not None:
                done, label = on_face(face)
                x, y, w, h = box
                cv2.rectangle(frame, (x, y), (x + w, y + h), (46, 160, 67), 2)
                if done:
                    return True
            cv2.putText(frame, label, (16, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
            cv2.putText(frame, "ESC to cancel", (16, 62), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 1)
            cv2.imshow(title, frame)
            if cv2.waitKey(1) & 0xFF == 27:
                return False
    finally:
        cap.release()
        cv2.destroyAllWindows()


def student_folder(faces_dir, student_id):
    return os.path.join(faces_dir, str(student_id))


def has_samples(faces_dir, student_id):
    folder = student_folder(faces_dir, student_id)
    return os.path.isdir(folder) and len(os.listdir(folder)) > 0


def register(faces_dir, student_id):
    samples = []
    frames = [0]

    def collect(face):
        frames[0] += 1
        if frames[0] % 3 == 0:
            samples.append(face)
        return len(samples) >= SAMPLES, f"Capturing {len(samples)}/{SAMPLES}"

    if not run_camera("Register face", collect):
        return False

    folder = student_folder(faces_dir, student_id)
    os.makedirs(folder, exist_ok=True)
    for name in os.listdir(folder):
        os.remove(os.path.join(folder, name))
    for i, sample in enumerate(samples, start=1):
        cv2.imwrite(os.path.join(folder, f"{i}.png"), sample)
    return True


def verify(faces_dir, student_id):
    folder = student_folder(faces_dir, student_id)
    images = [cv2.imread(os.path.join(folder, n), cv2.IMREAD_GRAYSCALE) for n in os.listdir(folder)]
    images = [img for img in images if img is not None]
    if not images:
        return None

    model = cv2.face.LBPHFaceRecognizer_create()
    model.train(images, np.zeros(len(images), dtype=np.int32))

    distances = []

    def check(face):
        _, distance = model.predict(face)
        distances.append(distance)
        return len(distances) >= 10, f"Verifying... {len(distances) * 10}%"

    if not run_camera("Verify identity", check):
        return None
    return float(np.median(distances)) < MATCH_DISTANCE
