from pathlib import Path

import pytest

from scrawl.evals import EvalCase, first_hit_rank, load_cases, missing_terms, score, summarize

PROJECT_ROOT = Path(__file__).parent.parent


def test_example_cases_file_is_valid():
    cases = load_cases(PROJECT_ROOT / "evals" / "cases.example.jsonl")
    assert len(cases) >= 3
    assert all(c.question and c.expected for c in cases)


def test_load_cases_reports_the_bad_line(tmp_path):
    f = tmp_path / "cases.jsonl"
    f.write_text('{"question": "ok", "expected": [{"notebook": "A", "page": 1}]}\n{"question": "no pages"}\n')
    with pytest.raises(ValueError, match=r"cases.jsonl:2"):
        load_cases(f)


def test_rank_is_first_expected_page_case_insensitive():
    retrieved = [("Ideas", 1), ("journal", 4), ("Journal", 5)]
    assert first_hit_rank([("Journal", 4), ("Journal", 5)], retrieved) == 2
    assert first_hit_rank([("Work", 9)], retrieved) is None


def test_missing_terms():
    assert missing_terms("Your appointment is Tuesday at the DENTIST.", ["dentist", "Tuesday", "3pm"]) == ["3pm"]


def test_summary_metrics():
    case = EvalCase("q", [("Journal", 4)])
    results = [
        score(case, [("Journal", 4)]),               # rank 1
        score(case, [("X", 1), ("Journal", 4)]),     # rank 2
        score(case, [("X", 1)]),                     # miss
    ]
    summary = summarize(results)
    assert summary["cases"] == 3
    assert summary["hit_rate"] == pytest.approx(2 / 3)
    assert summary["mrr"] == pytest.approx((1 + 0.5 + 0) / 3)
    assert summary["answer_pass_rate"] is None


def test_answer_pass_rate_only_counts_graded_answers():
    case = EvalCase("q", [("Journal", 4)], must_include=["dentist"])
    results = [
        score(case, [("Journal", 4)], answer="See the dentist Tuesday"),
        score(case, [("Journal", 4)], answer="Not in your notes"),
    ]
    assert summarize(results)["answer_pass_rate"] == 0.5


def test_empty_summary():
    assert summarize([])["cases"] == 0
