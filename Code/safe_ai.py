"""Use any AI safely: remove personal data from a document before the student pastes it into
ChatGPT or any other AI, and put it back into the AI's reply afterwards, locally.

No model is called here. Detection, replacement and restoration all run in this process with
the rules in ``privacy.py`` (the same rules and send check as the study planner), adapted from
the author's BriefSafe project. Nothing is stored.
"""
from __future__ import annotations

from collections import Counter

from .privacy import Finding, redact, restore, send_gate

KIND_NAMES = {
    "name": "name", "student_id": "student number", "birth_date": "date of birth",
    "address": "address", "email": "e-mail address", "phone": "phone number",
    "iban": "bank account (IBAN)", "social_security": "social security number",
    "custom": "word you added",
}
PLURALS = {"name": "names", "student_id": "student numbers", "birth_date": "dates of birth",
           "address": "addresses", "email": "e-mail addresses", "phone": "phone numbers",
           "iban": "bank accounts (IBAN)", "social_security": "social security numbers",
           "custom": "words you added"}

PROMPT_HINT = ("The text below has personal details replaced by placeholders such as [NAME_1]. "
               "Keep the placeholders unchanged in your answer.\n\n")


def protect(text: str, extra: list[str] | tuple[str, ...] = ()) -> dict:
    """The safe version of a text, what was replaced, and the send check on the safe version."""
    safe, findings = redact(text, extra=tuple(extra), numbered=True)
    gate = send_gate(safe, findings)
    counts = Counter(f.kind for f in findings)
    replaced = {}
    for f in findings:
        replaced.setdefault(f.placeholder, (f.kind, f.value))
    return {"safe": safe, "findings": findings, "gate": gate,
            "summary": [((KIND_NAMES if n == 1 else PLURALS).get(k, k), n) for k, n in counts.most_common()],
            "replaced": replaced, "prompt": PROMPT_HINT + safe}


def put_back(reply: str, findings: list[Finding]) -> tuple[str, int]:
    return restore(reply, findings)


SAMPLE_LETTER = """\
FICTIONAL SAMPLE - Universität Klagenfurt, Studienabteilung
Frau Maria Beispiel
Musterstraße 12, 9020 Klagenfurt
Matrikelnummer: 12345678
Tel.: +43 660 1234567

Klagenfurt, 2 December 2026
Subject: Tuition fee for the summer semester 2027 (Studienbeitrag)

Dear Ms Beispiel,

our records show that the tuition fee of EUR 363.36 for the summer semester 2027 has not been
paid yet. Please transfer the amount by 31 January 2027, quoting your student number 12345678.
If the payment arrives later, a late fee of 10 % applies and your admission may expire.

If you qualify for an exemption (for example a semester abroad), submit the form with proof
by 15 January 2027.

A refund, if applicable, will be paid to your account AT61 1904 3002 3457 3201.
Questions: studienabteilung@example.org

Kind regards,
Petra Muster
Studienabteilung
"""
