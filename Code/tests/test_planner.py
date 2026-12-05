"""Study planner: requirement evidence, transcript parsing, redaction, send gate, arithmetic."""
import json
import re

import pytest
from pypdf import PdfReader

from Code import planner
from Code.course_core import ROOT, CourseAssistant
from Code.privacy import redact, send_gate
from Code.tests.test_course_core import FakeClient

DATA = ROOT / "data"
PROGRAMMES = planner.available_programmes(DATA, ["AIandCybersecurity", "Informatics", "English", "Business"])


def norm(text: str) -> str:
    text = re.sub(r"(\w)-[ \t]*\n\s*(\w)", r"\1\2", text)   # words hyphenated at a line break
    return re.sub(r"\s+", " ", text.replace("’", "'")).strip().lower()


@pytest.fixture(scope="module")
def pages():
    cache = {}

    def page(programme, document, number):
        key = (programme, document)
        if key not in cache:
            cache[key] = PdfReader(str(DATA / programme / document)).pages
        return norm(cache[key][number - 1].extract_text())
    return page


def test_planner_covers_all_four_programmes():
    assert PROGRAMMES == ["AIandCybersecurity", "Informatics", "English", "Business"]


@pytest.mark.parametrize("programme", ["AIandCybersecurity", "Informatics", "English", "Business"])
def test_every_requirement_is_quoted_from_its_page(programme, pages):
    req = planner.load_requirements(programme, DATA)
    expected = 180 if programme == "Business" else 120     # bachelor / master
    assert sum(s["ects"] for s in req["subjects"]) == req["total_ects"] == expected
    for subject in req["subjects"]:
        quotes = []
        for evidence in subject["evidence"]:
            text = pages(programme, evidence["document"], evidence["page"])
            assert norm(evidence["quote"]) in text, (subject["id"], evidence["page"])
            quotes.append(evidence["quote"])
        joined = " ".join(quotes)
        parts = subject.get("parts") or [subject["ects"]]
        assert sum(parts) == subject["ects"]
        assert all(re.search(rf"(?<!\d){p}(?!\d)", joined) for p in parts), subject["id"]
        # Named courses appear on the page that lists them.
        if subject.get("courses_evidence"):
            ev = subject["courses_evidence"]
            text = pages(programme, ev["document"], ev["page"])
            for course in subject["courses"]:
                words = [w for w in re.findall(r"[a-z]{4,}", course["title"].lower())]
                # letters only: hyphenation at line breaks differs between pypdf versions
                compact = re.sub(r"[^a-zäöüß]", "", text)
                assert all(w in compact for w in words), (subject["id"], course["title"])


def test_required_course_credits_add_up():
    for programme in PROGRAMMES:
        req = planner.load_requirements(programme, DATA)
        fixed = next(s for s in req["subjects"] if s["kind"] == "fixed_courses")
        assert sum(c["ects"] for c in fixed["courses"]) == fixed["ects"]


def test_sample_transcript_is_parsed_without_grades_or_codes():
    rows = planner.parse_transcript(planner.sample_transcript("AIandCybersecurity"))
    titles = [r.title for r in rows]
    assert "Introduction to Artificial Intelligence 1" in titles
    assert "Advanced Topics in Cybersecurity 1" in titles
    assert not any(re.search(r"\d{3}\.\d{3}|ECTS|sehr gut|WS 20", t) for t in titles)
    assert sum(r.ects for r in rows) == 76
    failed = [r for r in rows if r.failed]
    assert [r.title for r in failed] == ["Applied Cryptography"]


def test_simple_semicolon_lines_are_accepted():
    rows = planner.parse_transcript("Linear Algebra; 6\nDatabases\t5,5\nnot a course\n")
    assert [(r.title, r.ects) for r in rows] == [("Linear Algebra", 6.0), ("Databases", 5.5)]


def test_redaction_removes_personal_data_everywhere():
    text = planner.sample_transcript("AIandCybersecurity")
    redacted, findings = redact(text)
    kinds = {f.kind for f in findings}
    assert {"name", "student_id", "birth_date", "address", "email"} <= kinds
    for secret in ["Maria", "Beispiel", "12345678", "14.03.2000", "Musterstraße", "9020",
                   "maria.beispiel@example.org"]:
        assert secret not in redacted, secret
    # Course lines are left alone (no false address/phone hits on credits and codes).
    assert "Data" not in {f.value for f in findings}
    assert "Machine Learning and Deep Learning  6,0 ECTS" in redacted


def test_course_lines_do_not_trigger_detectors():
    text = planner.sample_transcript("Informatics")
    _, findings = redact(text)
    assert {f.kind for f in findings} == {"name", "student_id", "birth_date", "email"}


def test_send_gate_blocks_personal_data_in_the_payload():
    _, findings = redact("Name: Maria Beispiel\nMatrikelnummer: 12345678\n")
    assert send_gate("1. Machine Learning (6 ECTS)", findings) == []
    assert send_gate("1. Thesis by Maria Beispiel (6 ECTS)", findings)
    assert "student_id" in " ".join(send_gate("Matrikelnummer 12345678", findings))
    assert "email" in send_gate("contact maria@example.org")
    assert "iban" in send_gate("AT61 1904 3002 3457 3201")


def test_free_mode_plan_counts_only_title_matches_and_passed_courses():
    result = planner.plan(planner.sample_transcript("AIandCybersecurity"), "AIandCybersecurity",
                          DATA, use_ai=False)
    by_id = {s["id"]: s for s in result.subjects}
    assert by_id["required"]["done"] == 30 and by_id["required"]["remaining"] == 4
    assert [c["code"] for c in by_id["required"]["missing_courses"]] == ["1.2"]
    assert by_id["specialisation"]["done"] == 22
    assert by_id["responsible_innovation"]["done"] == 2
    assert result.total_done == 54 and result.total_required == 120
    assert result.ai is None and result.payload == ""


def ai_plan(reply, programme="AIandCybersecurity"):
    client = FakeClient(message=lambda call: reply)
    assistant = CourseAssistant(DATA, client=client, use_environment_key=False,
                                vector_enabled=False, daily_budget_usd=None)
    result = planner.plan(planner.sample_transcript(programme), programme, DATA, assistant)
    return result, client


def test_model_sees_only_titles_and_credits_and_its_choices_are_validated():
    # The model sees the open courses numbered 1..3 (rows 11, 12 and 14 of the transcript).
    reply = json.dumps({"assignments": [
        {"n": 1, "subject": "specialisation", "reason": "robotics, AI application"},
        {"n": 2, "subject": "specialisation", "reason": "advanced AI"},
        {"n": 3, "subject": "made_up_subject", "reason": "x"},
        {"n": 4, "subject": "open_electives", "reason": "not a course that was sent"},
    ]})
    result, client = ai_plan(reply)
    sent = client.step_calls(planner.PLANNER_SYSTEM)[0]["messages"][1]["content"]
    for secret in ["Maria", "Beispiel", "12345678", "14.03.2000", "Musterstraße", "sehr gut", "623.4"]:
        assert secret not in sent, secret
    assert "1. Mobile Robots (6 ECTS)" in sent and "3. Spanish A1 (4 ECTS)" in sent
    assert "Applied Cryptography" not in sent           # failed: not counted, not sent
    rows = {r.n: r for r in result.rows}
    assert rows[11].subject == "specialisation" and rows[11].method == "ai"
    assert rows[14].subject is None                      # invented subject rejected
    assert rows[1].method == "title"                     # a title match is not overridden
    by_id = {s["id"]: s for s in result.subjects}
    assert by_id["specialisation"]["done"] == 34
    assert result.total_done == 30 + 34 + 2


def test_student_corrections_replay_without_a_model_call():
    result = planner.plan(planner.sample_transcript("AIandCybersecurity"), "AIandCybersecurity",
                          DATA, use_ai=False)
    assignments = {r.n: (r.subject, r.method, r.reason) for r in result.rows}
    assignments[14] = ("open_electives", "student", "chosen by you")
    replay = planner.plan(planner.sample_transcript("AIandCybersecurity"), "AIandCybersecurity",
                          DATA, assistant=None, assignments=assignments)
    by_id = {s["id"]: s for s in replay.subjects}
    assert by_id["open_electives"]["done"] == 4 and by_id["open_electives"]["remaining"] == 2
    assert {r.n: r.method for r in replay.rows}[14] == "student"


def test_surplus_credits_are_not_counted_twice():
    transcript = "\n".join(f"Elective course {i}; 6" for i in range(3))
    req = planner.load_requirements("AIandCybersecurity", DATA)
    rows = planner.parse_transcript(transcript)
    for row in rows:
        row.subject, row.method = "open_electives", "student"
    subjects, _, done = planner.summarise(rows, req)
    open_electives = next(s for s in subjects if s["id"] == "open_electives")
    assert open_electives["done"] == 18 and open_electives["surplus"] == 12
    assert done == 6


def test_model_replies_naming_subjects_differently_are_understood():
    subjects = {"specialisation": "Guided elective: Specialisation in AI", "open_electives": "Open electives"}
    reply = {"assignments": [{"n": "11.", "subject": "id=specialisation"},
                             {"n": 14, "subject": "Open electives"},
                             {"n": 12, "subject": "unknown"},
                             {"n": 13, "subject": "Astrophysics"},
                             {"n": 99, "subject": "open_electives"}]}
    assert planner.parse_assignments(reply, subjects, {11, 12, 13, 14}) == {
        11: ("specialisation", ""), 14: ("open_electives", ""), 12: ("unknown", "")}


def test_business_titles_match_without_their_series_prefix():
    result = planner.plan(planner.sample_transcript("Business"), "Business", DATA, use_ai=False)
    rows = {r.title: r for r in result.rows}
    assert rows["BUS 1: Financial Reporting"].matched_course == "1.2 Financial Reporting"
    assert rows["Methodology 1: Mathematics I"].matched_course == "6.1 Mathematics I"
    assert rows["ECON 1: Introduction to Economics II"].matched_course == "2.2 Introduction to Economics II"
    assert rows["Introduction to Economics I"].matched_course == "2.1 Introduction to Economics I"
    assert rows["BUS 6: Marketing"].failed
    by_id = {s["id"]: s for s in result.subjects}
    assert by_id["required"]["done"] == 42 and by_id["guided_electives_1"]["done"] == 8
    assert result.total_required == 180


def test_german_curriculum_planner_uses_the_binding_section_values():
    # The appendix's recommended plan lists Research Colloquium with 6 and Thesis Writing
    # with 4 ECTS; the binding table in section 8 says 4 and 6. The planner follows section 8.
    req = planner.load_requirements("English", DATA)
    courses = {c["code"]: c["ects"] for c in req["subjects"][0]["courses"]}
    assert courses["1.1"] == 4 and courses["1.4"] == 6
    result = planner.plan(planner.sample_transcript("English"), "English", DATA, use_ai=False)
    by_id = {s["id"]: s for s in result.subjects}
    assert by_id["required"]["remaining"] == 4
    assert [c["code"] for c in by_id["required"]["missing_courses"]] == ["1.3"]


@pytest.mark.parametrize("programme", ["AIandCybersecurity", "Informatics", "English", "Business"])
def test_every_sample_transcript_is_fully_redacted(programme):
    text = planner.sample_transcript(programme)
    prepared = planner.prepare(text, programme, DATA)
    assert {"name", "student_id", "birth_date"} <= {f.kind for f in prepared["findings"]}
    assert prepared["gate"] == []
    for f in prepared["findings"]:
        assert f.value not in prepared["payload"]
