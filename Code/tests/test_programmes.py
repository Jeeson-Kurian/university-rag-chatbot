"""The programme registry (data/programmes.json) must match the data folders."""
from Code.course_core import DEPARTMENTS, EXAMPLES, ROOT, SHORT_NAMES


def test_every_programme_has_a_document_folder():
    for programme in DEPARTMENTS:
        folder = ROOT / "data" / programme
        assert folder.is_dir(), f"data/{programme}/ is missing"
        assert any(p.suffix.lower() in {".pdf", ".txt"} for p in folder.iterdir())


def test_registry_fields():
    assert set(DEPARTMENTS) == set(SHORT_NAMES) == set(EXAMPLES)
    assert all(len(examples) <= 3 for examples in EXAMPLES.values())
