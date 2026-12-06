"""Remove personal data from a transcript before anything reaches a language model.

The idea comes from BriefSafe (the author's privacy-first explainer for official letters):
detect personal data with rules first, replace it with placeholders, show the student what
the model will receive, and re-run the high-risk detectors on the exact payload before it is
sent ("send gate"). The planner then sends even less: course titles and credits only.

Rules, not a model: they run without a network and their behaviour is testable. They are
tuned to transcripts (labels such as "Matrikelnummer", "Date of birth") and are a screen, not
a guarantee; the send gate is the last line.
"""
from __future__ import annotations

from dataclasses import dataclass
import re

DATE = r"\d{1,2}[./-]\s?\d{1,2}[./-]\s?(?:19|20)\d{2}"
NAME_WORD = r"[A-ZÄÖÜ][a-zäöüßéèáàíóúñç'-]+"
NAME = rf"{NAME_WORD}(?:[ -]{NAME_WORD}){{0,3}}"
LINE_END = r"(?=[ \t]*(?:\n|$|[,;|]|\s{2,}))"
TITLES = r"(?:(?:Dr|Prof|Mag|DI|Dipl\.-Ing|Ing)\.?[ \t]+)*"   # academic titles before a name

# (kind, placeholder, pattern, group holding the personal value)
LABELLED = [
    ("name", "[NAME]", re.compile(
        rf"(?im)^[ \t]*(?:(?:full[ \t]+)?name|student|studierende[rn]?|vor-?[ \t]*und[ \t]+zuname|"
        rf"nachname|vorname|familienname|surname|first[ \t]+name|last[ \t]+name)[ \t]*[:=][ \t]*({NAME}){LINE_END}"), 1),
    ("name", "[NAME]", re.compile(rf"\b(?:Herr|Frau|Mr\.?|Ms\.?|Mrs\.?)[ \t]+{TITLES}({NAME})"), 1),
    # Greetings and sign-offs in letters and e-mails: "Dear Maria Beispiel," / "Kind regards,\nPetra Muster"
    ("name", "[NAME]", re.compile(
        rf"\b(?:Dear|Hello|Hallo|Liebe|Lieber|Sehr geehrte[rs]?)[ \t]+"
        rf"(?:(?:Mr|Ms|Mrs|Miss|Herr|Frau)\.?[ \t]+)?{TITLES}({NAME})(?=[ \t]*[,!\n])"), 1),
    ("name", "[NAME]", re.compile(
        rf"(?im)^[ \t]*(?:kind regards|best regards|regards|sincerely|yours sincerely|best|"
        rf"mit freundlichen gr(?:ü|ue)(?:ß|ss)en|freundliche gr(?:ü|ue)(?:ß|ss)e|liebe gr(?:ü|ue)(?:ß|ss)e|"
        rf"viele gr(?:ü|ue)(?:ß|ss)e|lg|mfg)[ \t]*,?[ \t]*\n[ \t]*({NAME}){LINE_END}"), 1),
    ("student_id", "[STUDENT_ID]", re.compile(
        r"(?i)\b(?:matrikel(?:-?nummer|-?nr\.?)?|matr\.?[ \t]*-?[ \t]*nr\.?|student[ \t]*(?:id|number|no\.?)|"
        r"matriculation[ \t]*(?:number|no\.?)|registration[ \t]*number)[ \t]*[:#]?[ \t]*([A-Z]?\d{7,9})\b"), 1),
    ("birth_date", "[BIRTH_DATE]", re.compile(
        rf"(?i)\b(?:geburtsdatum|geb\.(?:[ \t]*am)?|geboren[ \t]+am|date[ \t]+of[ \t]+birth|"
        rf"birth[ \t]*date|born(?:[ \t]+on)?|dob)[ \t]*[:]?[ \t]*({DATE})"), 1),
    ("social_security", "[SOCIAL_SECURITY_NO]", re.compile(
        r"(?i)\b(?:sv-?(?:nummer|nr\.?)|sozialversicherungs-?nummer|social[ \t]+security[ \t]+(?:no\.?|number))"
        r"[ \t]*[:]?[ \t]*(\d{4}[ \t]?\d{6})\b"), 1),
]
UNLABELLED = [
    ("email", "[EMAIL]", re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b"), 0),
    ("iban", "[IBAN]", re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){3,7}(?:[ ]?[A-Z0-9]{1,4})?\b"), 0),
    ("phone", "[PHONE]", re.compile(r"(?<![\w.])(?:\+|00)\d{2,3}[ /-]?\(?\d{1,4}\)?(?:[ /-]?\d{2,4}){2,4}\b"), 0),
    ("phone", "[PHONE]", re.compile(r"(?<![\w.])0[67]\d{2}[ /-]?\d{3,4}[ /-]?\d{3,4}\b"), 0),
    ("address", "[ADDRESS]", re.compile(
        r"\b[A-ZÄÖÜ][a-zäöüß-]+(?:straße|strasse|str\.|gasse|weg|platz|allee)[ \t]+\d+[a-z]?(?:/\d+)*(?![.,]\d)"
        r"(?:,?[ \t]+\d{4,5}[ \t]+[A-ZÄÖÜ][a-zäöüß]+(?:[ \t]am[ \t][A-ZÄÖÜ][a-zäöüß]+)?)?"), 0),
    ("address", "[ADDRESS]", re.compile(
        r"\b\d{1,4}[a-z]?[ \t]+(?:[A-Z][a-z]+[ \t]){1,3}(?:Street|St\.|Road|Rd\.|Avenue|Ave\.|Lane|Drive)\b"), 0),
    ("address", "[ADDRESS]", re.compile(
        r"(?im)^[ \t]*(?:address|adresse|anschrift|wohnadresse)[ \t]*:[ \t]*([^\n]{4,120})$"), 1),
]
HIGH_RISK = {"student_id", "birth_date", "social_security", "email", "iban", "phone", "address"}
# Words that make a "name" an organisation (a signature such as "Ihre Studienabteilung").
NOT_A_PERSON = re.compile(r"(?i)\b(?:universit\w*|abteilung|studienabteilung|team|office|department|"
                          r"service|institut\w*|amt|bank|gmbh|faculty|fakult\w*|ihre|ihr|your|students?|colleagues|"
                          r"all|everyone|sir|madam|kolleg\w*|studierende\w*|damen|herren)\b")


@dataclass(frozen=True)
class Finding:
    kind: str
    placeholder: str
    value: str          # stays in this process: shown to the student, never sent
    start: int
    end: int
    group: str = ""     # for a name part repeated elsewhere: the full name it came from


def find_personal_data(text: str, extra: tuple[str, ...] | list[str] = ()) -> list[Finding]:
    """All personal values in a text. A name or student number found once next to its label
    is also removed wherever else it appears (e.g. in a footer). ``extra`` are words the
    student wants removed as well (e.g. a name the rules did not recognise)."""
    findings: list[Finding] = []
    for kind, placeholder, pattern, group in LABELLED + UNLABELLED:
        for match in pattern.finditer(text):
            value = match.group(group).strip()
            if len(value) < 2 or (kind == "name" and NOT_A_PERSON.search(value)):
                continue
            start = match.start(group) + match.group(group).find(value)
            findings.append(Finding(kind, placeholder, value, start, start + len(value), value))
    for term in {t.strip() for t in extra if len(t.strip()) >= 2}:
        for m in re.finditer(rf"(?<!\w){re.escape(term)}(?!\w)", text, flags=re.I):
            findings.append(Finding("custom", "[REMOVED]", m.group(0), m.start(), m.end(), term.lower()))
    # Everywhere else the same name parts or numbers occur.
    repeated = []
    for f in list(findings):
        if f.kind == "name":
            parts = [p for p in re.split(r"[ -]", f.value) if len(p) >= 3]
            for part in parts:
                for m in re.finditer(rf"\b{re.escape(part)}\b", text):
                    repeated.append(Finding("name", "[NAME]", part, m.start(), m.end(), f.value))
        elif f.kind in {"student_id", "social_security"}:
            for m in re.finditer(rf"(?<!\d){re.escape(f.value)}(?!\d)", text):
                repeated.append(Finding(f.kind, f.placeholder, f.value, m.start(), m.end(), f.value))
    findings += repeated
    # Keep the longest finding where two overlap.
    findings.sort(key=lambda f: (f.start, -(f.end - f.start)))
    kept: list[Finding] = []
    for f in findings:
        if kept and f.start < kept[-1].end:
            continue
        kept.append(f)
    return kept


def number_placeholders(findings: list[Finding]) -> list[Finding]:
    """[NAME] -> [NAME_1], [NAME_2] ...: the same person or value keeps the same number, so an AI
    can still tell people apart. A first or last name used alone gets [NAME_1_FIRST] /
    [NAME_1_LAST] of the full name it belongs to. Every placeholder stands for one value."""
    numbers: dict[tuple[str, str], int] = {}
    counters: dict[str, int] = {}
    out: list[Finding] = []
    # A single name ("Dear Ms Beispiel") belongs to the full name it is part of, if one was found.
    full_names = [f.value for f in findings if f.kind == "name" and len(re.split(r"[ -]", f.value)) > 1]
    linked = []
    for f in findings:
        if f.kind == "name" and f.group.lower() == f.value.lower():
            owner = next((n for n in full_names if f.value in re.split(r"[ -]", n) and n != f.value), None)
            if owner:
                f = Finding(f.kind, f.placeholder, f.value, f.start, f.end, owner)
        linked.append(f)
    for f in linked:
        base = f.placeholder.strip("[]")
        key = (base, (f.group or f.value).lower())
        if key not in numbers:
            counters[base] = counters.get(base, 0) + 1
            numbers[key] = counters[base]
        label = f"{base}_{numbers[key]}"
        if f.kind == "name" and f.group and f.value.lower() != f.group.lower():
            parts = [p for p in re.split(r"[ -]", f.group) if len(p) >= 3]
            if parts and f.value == parts[0]:
                label += "_FIRST"
            elif parts and f.value == parts[-1]:
                label += "_LAST"
            else:
                label += f"_PART{parts.index(f.value) + 1 if f.value in parts else ''}"
        out.append(Finding(f.kind, f"[{label}]", f.value, f.start, f.end, f.group))
    return out


def redact(text: str, extra: tuple[str, ...] | list[str] = (),
           numbered: bool = False) -> tuple[str, list[Finding]]:
    """Text with every finding replaced by its placeholder, and the findings."""
    findings = find_personal_data(text, extra)
    if numbered:
        findings = number_placeholders(findings)
    out, position = [], 0
    for f in findings:
        out.append(text[position:f.start])
        out.append(f.placeholder)
        position = f.end
    out.append(text[position:])
    return "".join(out), findings


def restore(reply: str, findings: list[Finding]) -> tuple[str, int]:
    """Put the real values back into an AI's reply, locally: [NAME_1] (or NAME_1 without its
    brackets) becomes the value it replaced. Returns the text and how many were restored."""
    mapping = {f.placeholder.strip("[]"): f.value for f in findings}
    count = 0

    def put_back(match: re.Match) -> str:
        nonlocal count
        count += 1
        return mapping[match.group(1)]
    if not mapping:
        return reply, 0
    names = "|".join(re.escape(k) for k in sorted(mapping, key=len, reverse=True))
    return re.sub(rf"\[?\b({names})\b\]?", put_back, reply), count


def send_gate(payload: str, known: list[Finding] | None = None) -> list[str]:
    """Reasons to block a payload: a high-risk detector fires on the exact text that would be
    sent, or a value found in the original transcript still occurs in it. Empty = safe."""
    reasons = sorted({f.kind for f in find_personal_data(payload) if f.kind in HIGH_RISK | {"name"}})
    lowered = payload.lower()
    for f in known or []:
        if len(f.value) >= 3 and re.search(rf"(?<![\w]){re.escape(f.value.lower())}(?![\w])", lowered):
            reasons.append(f"{f.kind.replace('_', ' ')} from your text")
    return sorted(set(reasons))
