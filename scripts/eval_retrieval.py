"""Run retrieval evals against your Scrawl database.

    uv run python scripts/eval_retrieval.py                       # evals/cases.jsonl, top 5
    uv run python scripts/eval_retrieval.py --k 10 --answers      # also grade generated answers
    uv run python scripts/eval_retrieval.py --min-hit-rate 0.8    # exit 1 below threshold (for CI/gating)

Copy evals/cases.example.jsonl to evals/cases.jsonl and write cases about your own
notes. evals/cases.jsonl is gitignored because it describes private notes.
"""

import argparse
import json
import sys
from pathlib import Path

from scrawl.config import PROJECT_ROOT, RAG_TOP_K
from scrawl.db import get_connection, search_pages
from scrawl.embed import embed_text
from scrawl.evals import load_cases, score, summarize


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cases", type=Path, default=PROJECT_ROOT / "evals" / "cases.jsonl")
    parser.add_argument("--k", type=int, default=RAG_TOP_K, help="results to retrieve per question")
    parser.add_argument("--answers", action="store_true", help="also generate answers and check must_include terms (uses API credits)")
    parser.add_argument("--min-hit-rate", type=float, default=None, help="exit non-zero if hit@k falls below this")
    parser.add_argument("--json", action="store_true", help="print the summary as JSON")
    args = parser.parse_args()

    if not args.cases.exists():
        print(f"No eval cases at {args.cases}. Copy evals/cases.example.jsonl to get started.", file=sys.stderr)
        return 2

    cases = load_cases(args.cases)
    conn = get_connection()
    results = []
    try:
        for case in cases:
            rows = search_pages(conn, embed_text(case.question), top_k=args.k)
            retrieved = [(r["notebook_name"], r["page_number"]) for r in rows]
            answer = None
            if args.answers:
                from scrawl.rag import ask

                answer = ask(case.question, top_k=args.k)["answer"]
            results.append(score(case, retrieved, answer))
    finally:
        conn.close()

    summary = summarize(results)
    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        for r in results:
            mark = "PASS" if r.hit else "MISS"
            rank = f"rank {r.rank}" if r.rank else f"not in top {args.k}"
            line = f"[{mark}] {r.case.question}  ({rank})"
            if r.answer is not None and r.missing_terms:
                line += f"  answer missing: {', '.join(r.missing_terms)}"
            print(line)
        print()
        print(f"cases: {summary['cases']}   hit@{args.k}: {summary['hit_rate']:.0%}   MRR: {summary['mrr']:.2f}", end="")
        if summary["answer_pass_rate"] is not None:
            print(f"   answers: {summary['answer_pass_rate']:.0%}", end="")
        print()

    if args.min_hit_rate is not None and summary["hit_rate"] < args.min_hit_rate:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
