"""Retrieval evals: does search bring back the pages that actually answer the question?

A case is one JSON object per line (JSONL):

    {"question": "When is the dentist appointment?",
     "expected": [{"notebook": "Personal", "page": 4}],
     "must_include": ["dentist"]}

- ``expected``: the page(s) that contain the answer. A case passes retrieval if
  any expected page shows up in the top-k results.
- ``must_include`` (optional): substrings the generated answer must contain,
  checked only when answers are evaluated (``--answers``).

Metrics:
- hit@k: share of cases with at least one expected page in the top k.
- MRR: mean reciprocal rank of the first expected page (0 when it's missing).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


PageRef = tuple[str, int]  # (notebook name, page number)


@dataclass
class EvalCase:
    question: str
    expected: list[PageRef]
    must_include: list[str] = field(default_factory=list)


@dataclass
class CaseResult:
    case: EvalCase
    retrieved: list[PageRef]
    rank: int | None  # 1-based rank of the first expected page, None if not retrieved
    answer: str | None = None
    missing_terms: list[str] = field(default_factory=list)

    @property
    def hit(self) -> bool:
        return self.rank is not None

    @property
    def answer_ok(self) -> bool | None:
        return None if self.answer is None else not self.missing_terms


def load_cases(path: Path) -> list[EvalCase]:
    cases = []
    for line_no, line in enumerate(path.read_text().splitlines(), start=1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            raw = json.loads(line)
            expected = [(e["notebook"], int(e["page"])) for e in raw["expected"]]
        except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"{path}:{line_no}: invalid eval case ({exc})") from exc
        if not expected:
            raise ValueError(f"{path}:{line_no}: 'expected' must list at least one page")
        cases.append(EvalCase(raw["question"], expected, list(raw.get("must_include", []))))
    return cases


def first_hit_rank(expected: list[PageRef], retrieved: list[PageRef]) -> int | None:
    wanted = {(nb.casefold(), page) for nb, page in expected}
    for rank, (nb, page) in enumerate(retrieved, start=1):
        if (nb.casefold(), page) in wanted:
            return rank
    return None


def missing_terms(answer: str, must_include: list[str]) -> list[str]:
    lowered = answer.casefold()
    return [term for term in must_include if term.casefold() not in lowered]


def score(
    case: EvalCase, retrieved: list[PageRef], answer: str | None = None
) -> CaseResult:
    return CaseResult(
        case=case,
        retrieved=retrieved,
        rank=first_hit_rank(case.expected, retrieved),
        answer=answer,
        missing_terms=missing_terms(answer, case.must_include) if answer is not None else [],
    )


def summarize(results: list[CaseResult]) -> dict:
    n = len(results)
    if n == 0:
        return {"cases": 0, "hit_rate": 0.0, "mrr": 0.0, "answer_pass_rate": None}
    answered = [r for r in results if r.answer is not None]
    return {
        "cases": n,
        "hit_rate": sum(r.hit for r in results) / n,
        "mrr": sum(1 / r.rank for r in results if r.rank) / n,
        "answer_pass_rate": (
            sum(bool(r.answer_ok) for r in answered) / len(answered) if answered else None
        ),
    }
