"""Streamlit UI smoke tests in free mode (skipped when Streamlit is not installed)."""
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = Path(__file__).resolve().parents[2] / "streamlit_app.py"
THESIS = "How many ECTS credits does the Master's thesis comprise?"


@pytest.fixture
def app(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("UNIVERSITY_API_URL", raising=False)
    at = AppTest.from_file(str(APP), default_timeout=60)
    at.run()
    assert not at.exception
    return at


def click(at, label):
    [button for button in at.button if button.label == label][0].click().run()
    assert not at.exception


def markdown_text(at):
    return "\n".join(m.value for m in at.markdown)


def test_ask_shows_answer_verdict_and_evidence(app):
    app.text_area(key="question").input(THESIS).run()
    click(app, "Find the answer")
    text = markdown_text(app)
    assert "23 ECTS" in text and "cc-pill" in text and "Evidence" in text


def test_refusal_is_explicit(app):
    app.text_area(key="question").input("How much does student housing in Klagenfurt cost?").run()
    click(app, "Find the answer")
    assert "I cannot find this information" in markdown_text(app)


def test_compare_shows_each_programme(app):
    app.text_input(key="cmp_question").input(THESIS).run()
    click(app, "Compare")
    text = markdown_text(app)
    assert "23 ECTS" in text and "25 ECTS" in text


def test_planner_removes_personal_data_and_counts_credits(app):
    click(app, "Load the fictional sample transcript")
    text = markdown_text(app)
    assert '<mark title="name">Maria Beispiel</mark>' in text
    payload = "\n".join(c.value for c in app.code)
    assert "Mobile Robots (6 ECTS)" in payload
    for secret in ("Maria", "12345678", "14.03.2000", "sehr gut"):
        assert secret not in payload
    click(app, "Check my progress")
    values = [m.value for m in app.metric]
    assert "54 / 120 ECTS" in values and "66 ECTS" in values
    assert "Missing required courses" in markdown_text(app)


def test_safe_ai_tab_replaces_personal_data_and_puts_it_back(app):
    click(app, "Load a fictional sample letter")
    safe = "\n".join(c.value for c in app.code)
    assert "[NAME_1]" in safe and "[IBAN_1]" in safe and "EUR 363.36" in safe
    for secret in ("Maria", "12345678", "AT61 1904", "+43 660 1234567", "Musterstraße"):
        assert secret not in safe
    assert '<mark title="iban">AT61 1904 3002 3457 3201</mark>' in markdown_text(app)
    app.text_area(key="safe_reply").set_value("Dear [NAME_1_LAST], please pay to [IBAN_1].").run()
    restored = "\n".join(c.value for c in app.code)
    assert "Dear Beispiel, please pay to AT61 1904 3002 3457 3201." in restored
    assert not app.exception
