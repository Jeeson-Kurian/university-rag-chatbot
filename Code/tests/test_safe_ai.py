"""Use any AI safely: personal data out before an AI sees the text, back in afterwards."""
from Code.privacy import redact, restore, send_gate
from Code.safe_ai import SAMPLE_LETTER, protect, put_back

SECRETS = ["Maria", "Beispiel", "Musterstraße", "9020", "12345678", "+43 660 1234567",
           "AT61 1904 3002 3457 3201", "studienabteilung@example.org", "Petra", "Muster "]


def test_sample_letter_is_fully_protected_and_still_useful():
    result = protect(SAMPLE_LETTER)
    safe = result["safe"]
    for secret in SECRETS:
        assert secret not in safe, secret
    assert result["gate"] == []
    # What the AI needs to help is kept: amount, dates, rules.
    for kept in ["EUR 363.36", "31 January 2027", "15 January 2027", "late fee of 10 %"]:
        assert kept in safe
    # One student number, one person: the same placeholder everywhere.
    assert safe.count("[STUDENT_ID_1]") == 2
    assert "Frau [NAME_1]" in safe and "Dear Ms [NAME_1_LAST]," in safe
    assert "[NAME_2]" in safe          # the sender is a different person
    assert "Studienabteilung" in safe  # an organisation is not a person
    assert result["prompt"].startswith("The text below has personal details replaced")


def test_reply_gets_the_real_values_back_locally():
    result = protect(SAMPLE_LETTER)
    reply = ("Dear [NAME_1_LAST]: NAME_1 must pay by 31 January 2027. The refund goes to "
             "[IBAN_1]; write to [EMAIL_1] and quote [STUDENT_ID_1]. [NAME_9] is unknown.")
    text, count = put_back(reply, result["findings"])
    assert count == 5
    assert "Dear Beispiel: Maria Beispiel must pay" in text
    assert "AT61 1904 3002 3457 3201" in text and "12345678" in text
    assert "[NAME_9]" in text          # placeholders that were never used stay as they are


def test_greetings_titles_and_sign_offs():
    cases = {
        "Sehr geehrte Frau Dr. Anna Lena Huber,\nbitte melden Sie sich.": ["Anna Lena Huber"],
        "Dear Prof. Smith,\nthank you.": ["Smith"],
        "Herr Mag. Johann Gruber hat angerufen.": ["Johann Gruber"],
        "Thanks for your help!\n\nKind regards,\nLukas Probst": ["Lukas Probst"],
        "Mit freundlichen Grüßen\nSofia Esempio": ["Sofia Esempio"],
    }
    for text, names in cases.items():
        safe, findings = redact(text, numbered=True)
        assert [f.value for f in findings if f.kind == "name"] == names, text
        assert all(n not in safe for n in names)


def test_groups_and_organisations_are_not_people():
    for text in ["Dear Students,\nthe exam is on Monday.", "Kind regards,\nIhre Studienabteilung",
                 "Dear all,\nwelcome."]:
        _, findings = redact(text)
        assert findings == [], text


def test_words_the_student_adds_are_removed_everywhere_and_restored():
    text = "Meeting with Professor Kowalczyk about project Nightjar. Kowalczyk agreed."
    safe, findings = redact(text, extra=["kowalczyk", "Nightjar"], numbered=True)
    assert "Kowalczyk" not in safe and "Nightjar" not in safe
    assert safe.count("[REMOVED_1]") == 2 and "[REMOVED_2]" in safe
    assert restore(safe, findings)[0] == text
    assert send_gate("Kowalczyk said yes", findings)   # a value the student removed blocks a send


def test_numbering_is_stable_and_one_placeholder_means_one_value():
    text = "Name: Maria Beispiel\nE-Mail: a@example.org\nCC: b@example.org\nAgain: a@example.org"
    safe, findings = redact(text, numbered=True)
    assert safe.count("[EMAIL_1]") == 2 and safe.count("[EMAIL_2]") == 1
    by_placeholder = {}
    for f in findings:
        by_placeholder.setdefault(f.placeholder, set()).add(f.value)
    assert all(len(values) == 1 for values in by_placeholder.values())


def test_plain_redaction_used_by_the_planner_is_unchanged():
    safe, _ = redact("Name: Maria Beispiel\nMatrikelnummer: 12345678")
    assert safe == "Name: [NAME]\nMatrikelnummer: [STUDENT_ID]"


def test_text_without_personal_data_passes_through():
    text = "How many ECTS credits is the thesis worth in Informatics?"
    result = protect(text)
    assert result["safe"] == text and result["findings"] == [] and result["gate"] == []


def test_summary_counts_read_naturally():
    summary = dict((kind, n) for kind, n in protect(SAMPLE_LETTER)["summary"])
    assert summary == {"names": 3, "student numbers": 2, "address": 1, "phone number": 1,
                       "bank account (IBAN)": 1, "e-mail address": 1}
