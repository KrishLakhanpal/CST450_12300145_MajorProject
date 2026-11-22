from app.resume_matcher import extract_text, match_skills


def test_basic_match():
    score, matched = match_skills("Skilled in Python, Flask and SQL.", ["python", "sql", "aws"])
    assert matched == ["python", "sql"]
    assert score == 66.7


def test_multi_word_and_symbols():
    text = "Experience with C++, C#, Node.js and machine learning."
    score, matched = match_skills(text, ["c++", "c#", "node.js", "machine learning", "java"])
    assert matched == ["c++", "c#", "node.js", "machine learning"]
    assert score == 80.0


def test_no_partial_word_match():
    assert match_skills("javascript developer", ["java"]) == (0.0, [])


def test_empty_inputs():
    assert match_skills("", ["python"]) == (0.0, [])
    assert match_skills("python", []) == (0.0, [])
    assert match_skills(None, ["python"]) == (0.0, [])


def test_extract_txt(tmp_path):
    path = tmp_path / "cv.txt"
    path.write_text("Python developer")
    assert extract_text(str(path)) == "Python developer"


def test_extract_docx(tmp_path):
    from docx import Document
    doc = Document()
    doc.add_paragraph("Java and SQL")
    path = tmp_path / "cv.docx"
    doc.save(path)
    assert "Java and SQL" in extract_text(str(path))


def test_extract_bad_file(tmp_path):
    path = tmp_path / "broken.pdf"
    path.write_bytes(b"not a pdf")
    assert extract_text(str(path)) == ""
