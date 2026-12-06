"""Flattened PDF tables: detection, ranking, prompt marking and the page-image re-read."""
import json

import pytest

from Code import ai_steps
from Code.course_core import ROOT, CourseAssistant, load_passages
from Code.tests.test_course_core import FakeClient
from Code.text_tools import looks_like_table

DATA = ROOT / "data"
INFORMATICS = "EN_MA_Informatics.pdf"


@pytest.fixture(scope="module")
def passages():
    return load_passages(DATA)


def informatics(passages, page):
    return [p for p in passages if p.department == "Informatics" and p.page == page]


def test_table_pages_are_detected_and_prose_is_not(passages):
    # Page 18 is the recommended study route (a semester table), page 12 holds Table 2.
    assert any(p.table for p in informatics(passages, 18))
    assert any(p.table for p in informatics(passages, 12))
    # Page 14 states the thesis rule in running text.
    thesis = [p for p in informatics(passages, 14) if "comprises 25 ECTS" in p.text]
    assert thesis and not any(p.table for p in thesis)
    # Text files (no page layout) are never marked as tables.
    assert not any(p.table for p in passages if p.page is None)


def test_looks_like_table_on_small_examples():
    table = "\n".join(["1.1 Data Engineering VC 2 4", "1.2 Distributed Computing VC 2 4",
                       "1.3 Software Engineering VC 2 4", "Total: 22", "2.1 Writing SE 2 4",
                       "Total: 12", "3 Electives 8 ECTS", "4 Thesis 30 ECTS"])
    prose = ("The Master's thesis comprises 25 ECTS credits. In relation to the Master's "
             "thesis, the research seminar (2 ECTS credits) must be completed with the "
             "supervisor.\n") * 4
    assert looks_like_table(table)
    assert not looks_like_table(prose)


def test_running_text_outranks_the_table_row():
    assistant = CourseAssistant(DATA, use_environment_key=False)
    ranking = assistant.lexical_ranking("How many ECTS credits does the Master's thesis comprise?",
                                        "Informatics")
    assert ranking[0][0].page == 14 and not ranking[0][0].table
    first_table = next(i for i, (p, _, _) in enumerate(ranking) if p.table)
    assert first_table >= 2


def ai_assistant(answer, table_reply, **kwargs):
    def reply(call):
        system = call["messages"][0]["content"]
        return table_reply if system == ai_steps.TABLE_CHECK_SYSTEM else answer

    client = FakeClient(message=reply)
    assistant = CourseAssistant(DATA, client=client, use_environment_key=False,
                                vector_enabled=False, daily_budget_usd=None, **kwargs)
    return assistant, client


def only_table_page(assistant, passages):
    table_passage = next(p for p in informatics(passages, 18) if p.table)
    assistant.retrieve = lambda question, department, k=4, understood=None: (
        [table_passage], "lexical", None)
    return table_passage


DIFFERS = json.dumps({"verdict": "differs",
                      "table_says": "Master's thesis (incl. research seminar): 30 ECTS, 4th semester",
                      "reason": "The row includes the research seminar."})
MATCHES = json.dumps({"verdict": "matches", "table_says": "30 ECTS", "reason": "ok"})


def test_answer_prompt_marks_table_excerpts(passages):
    assistant, client = ai_assistant("The thesis is worth 30 ECTS credits [S1].", MATCHES)
    only_table_page(assistant, passages)
    assistant.ask("How many ECTS credits is the thesis worth?", "Informatics")
    prompt = client.answer_calls[0]["messages"][1]["content"]
    assert "TABLE (flattened from a PDF table)" in prompt


def test_misread_table_is_labelled_check_and_looked_at_again(passages):
    assistant, client = ai_assistant("The thesis is worth 30 ECTS credits [S1].", DIFFERS)
    only_table_page(assistant, passages)
    result = assistant.ask("How many ECTS credits is the thesis worth?", "Informatics")
    assert result["verdict"] == "check"
    assert "page 18" in result["verdict_text"] and "research seminar" in result["verdict_text"]
    assert result["table_check"]["checks"][0]["verdict"] == "differs"
    assert assistant.stats["second_looks"] == 1
    vision = client.step_calls(ai_steps.TABLE_CHECK_SYSTEM)
    assert vision, "the page image must be sent to the second reader"
    image = vision[0]["messages"][1]["content"][1]["image_url"]["url"]
    assert image.startswith("data:image/png;base64,")
    assert result["table_check"]["usage"]["estimated_cost_usd"] > 0


def test_matching_table_reading_keeps_checked_twice(passages):
    assistant, _ = ai_assistant("The recommended route lists 30 ECTS credits for the "
                                "Master's thesis including the research seminar [S1].", MATCHES)
    only_table_page(assistant, passages)
    result = assistant.ask("How many ECTS credits does the thesis row of the route list?",
                           "Informatics")
    assert result["table_check"]["checks"][0]["verdict"] == "matches"
    assert result["verdict"] in {"verified", "check"}  # never lowered by a matching read
    # A table-only answer gets one wider look; here it finds only the same table, so the
    # first answer stays.
    assert assistant.stats["second_looks"] == 1
    assert "30 ECTS" in result["answer"]
    # ... but an answer that rests on a table row alone is never labelled "checked twice".
    assert result["verdict"] == "check" and result.get("table_only")


def test_table_reader_can_be_switched_off(passages):
    assistant, client = ai_assistant("The thesis is worth 30 ECTS credits [S1].", DIFFERS,
                                     table_reader=False)
    only_table_page(assistant, passages)
    result = assistant.ask("How many ECTS credits is the thesis worth?", "Informatics")
    assert result["table_check"] is None
    assert client.step_calls(ai_steps.TABLE_CHECK_SYSTEM) == []


def test_parse_table_check_rejects_unknown_verdicts():
    assert ai_steps.parse_table_check({"verdict": "maybe"}) is None
    assert ai_steps.parse_table_check(None) is None
    parsed = ai_steps.parse_table_check({"verdict": "DIFFERS", "table_says": "x" * 500})
    assert parsed["verdict"] == "differs" and len(parsed["table_says"]) == 240


def test_table_only_answer_is_replaced_when_running_text_states_the_rule(passages):
    table_passage = next(p for p in informatics(passages, 18) if p.table)
    prose = next(p for p in informatics(passages, 14) if "comprises 25 ECTS" in p.text)

    def answer(call):
        system = call["messages"][0]["content"]
        if system == ai_steps.TABLE_CHECK_SYSTEM:
            return MATCHES
        prompt = call["messages"][1]["content"] if len(call["messages"]) > 1 else ""
        if isinstance(prompt, str) and "comprises 25 ECTS" in prompt:
            return "The Master's thesis comprises 25 ECTS credits [S1]."
        return "The thesis is worth 30 ECTS credits [S1]."

    client = FakeClient(message=answer)
    assistant = CourseAssistant(DATA, client=client, use_environment_key=False,
                                vector_enabled=False, daily_budget_usd=None)
    assistant.retrieve = lambda question, department, k=4, understood=None: (
        ([table_passage] if k == 4 else [prose, table_passage]), "lexical", None)
    result = assistant.ask("How many ECTS credits is the thesis worth?", "Informatics")
    assert "25 ECTS" in result["answer"] and result["second_look"]
    assert not result["sources"][0]["table"]


def test_the_wider_look_after_a_table_only_answer_reads_running_text_only(passages):
    """The supplementary-subject case: the semester plan says 12 (1st semester) + 6 (2nd);
    the rule in running text says 18. Given both again, the model would repeat the table."""
    table_passage = next(p for p in informatics(passages, 18) if p.table)
    prose = next(p for p in informatics(passages, 13) if "totalling 18 ECTS" in p.text)
    prompts = []

    def answer(call):
        system = call["messages"][0]["content"]
        if system == ai_steps.TABLE_CHECK_SYSTEM:
            return MATCHES
        prompt = call["messages"][1]["content"] if len(call["messages"]) > 1 else ""
        if system == ai_steps.ANSWER_SYSTEM:
            prompts.append(prompt)
        if isinstance(prompt, str) and "TABLE" in prompt:
            return "The supplementary subject requires 12 ECTS credits [S1]."
        return "The supplementary subject totals 18 ECTS credits [S1]."

    client = FakeClient(message=answer)
    assistant = CourseAssistant(DATA, client=client, use_environment_key=False,
                                vector_enabled=False, daily_budget_usd=None)
    assistant.retrieve = lambda question, department, k=4, understood=None: (
        ([table_passage] if k == 4 else [table_passage, prose]), "lexical", None)
    result = assistant.ask("How many ECTS credits does the supplementary subject require?",
                           "Informatics")
    assert "18 ECTS" in result["answer"] and result["second_look"]
    assert "TABLE" not in prompts[-1]
