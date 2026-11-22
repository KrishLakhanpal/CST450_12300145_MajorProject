import os
import uuid
import zipfile

from flask import current_app

RESUME_TYPES = {"pdf", "docx", "txt"}
PHOTO_TYPES = {"png", "jpg", "jpeg"}
MAX_PHOTO_SIZE = 2 * 1024 * 1024
MAX_RESUME_SIZE = 5 * 1024 * 1024


def file_ext(filename):
    return filename.rsplit(".", 1)[-1].lower() if "." in filename else ""


def _content_matches(file, ext):
    """Checks the first bytes of the upload, so a renamed file of another type is refused."""
    head = file.stream.read(2048)
    file.stream.seek(0)
    if ext == "png":
        return head.startswith(b"\x89PNG\r\n\x1a\n")
    if ext in ("jpg", "jpeg"):
        return head.startswith(b"\xff\xd8\xff")
    if ext == "pdf":
        return head.startswith(b"%PDF")
    if ext == "docx":
        if not head.startswith(b"PK\x03\x04"):
            return False
        try:
            ok = "word/document.xml" in zipfile.ZipFile(file.stream).namelist()
        except zipfile.BadZipFile:
            ok = False
        file.stream.seek(0)
        return ok
    if ext == "txt":
        try:
            head.decode("utf-8")
        except UnicodeDecodeError:
            return False
        return b"\x00" not in head
    return False


def _size(file):
    file.stream.seek(0, os.SEEK_END)
    size = file.stream.tell()
    file.stream.seek(0)
    return size


def check_upload(file, allowed, label, max_size):
    """Validates an uploaded file without saving it. Raises ValueError with a message for the user."""
    ext = file_ext(file.filename)
    if ext not in allowed:
        raise ValueError(f"{label} must be a " + ", ".join(sorted(allowed)).upper() + " file.")
    size = _size(file)
    if size == 0:
        raise ValueError(f"{label} file is empty.")
    if size > max_size:
        raise ValueError(f"{label} must be smaller than {max_size // (1024 * 1024)} MB.")
    if not _content_matches(file, ext):
        raise ValueError(f"{label} does not look like a real {ext.upper()} file.")
    return ext


def save_upload(file, allowed, label="File", max_size=MAX_RESUME_SIZE):
    ext = check_upload(file, allowed, label, max_size)
    name = f"{uuid.uuid4().hex}.{ext}"
    file.save(upload_path(name))
    return name


def upload_path(name):
    return os.path.join(current_app.config["UPLOAD_FOLDER"], name)


def delete_upload(name):
    if name and os.path.exists(upload_path(name)):
        os.remove(upload_path(name))
