import os
import re

from docx import Document
from PyPDF2 import PdfReader


def extract_text(path):
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".pdf":
            return "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)
        if ext == ".docx":
            doc = Document(path)
            parts = [p.text for p in doc.paragraphs]
            for table in doc.tables:
                for row in table.rows:
                    parts.extend(cell.text for cell in row.cells)
            return "\n".join(parts)
        if ext == ".txt":
            with open(path, encoding="utf-8", errors="ignore") as f:
                return f.read()
    except Exception:
        return ""
    return ""


def _clean(text):
    # keeps terms like c++, c#, node.js intact and drops sentence punctuation
    tokens = re.findall(r"[a-z0-9+#.]+", text.lower())
    return " ".join(t.strip(".") for t in tokens if t.strip("."))


def match_skills(resume_text, skills):
    if not skills:
        return 0.0, []
    text = f" {_clean(resume_text or '')} "
    matched = [s for s in skills if _clean(s) and f" {_clean(s)} " in text]
    return round(len(matched) * 100 / len(skills), 1), matched
