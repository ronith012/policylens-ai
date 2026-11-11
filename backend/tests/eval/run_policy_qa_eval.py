"""Ask Your Policy AI eval runner (docs/TRD.md §9).

Not a pytest suite: these cases call the real LLM against real stored
policy clauses, which costs money and isn't something to run on every
commit. Run manually when changing the RAG prompt, retrieval, or model,
to check for regressions against known-correct behavior — see
policy_qa_cases.json for what was verified and when.

Usage: python tests/eval/run_policy_qa_eval.py
Requires: the policy documents named by insurer_contains already
uploaded and decoded in the local dev database (see docs/BUILD_ORDER.md
accuracy audit — these are the same 8 real test documents).
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from sqlalchemy import select

from app.core.database import SessionLocal
from app.models.policy import PolicyDocument
from app.services.llm import get_llm_client
from app.services.rag import retrieve_relevant_clauses


def run():
    cases = json.loads((Path(__file__).parent / "policy_qa_cases.json").read_text())
    db = SessionLocal()
    llm_client = get_llm_client()

    passed = 0
    for i, case in enumerate(cases, start=1):
        policy = (
            db.execute(
                select(PolicyDocument).where(PolicyDocument.insurer_name.ilike(f"%{case['insurer_contains']}%"))
            )
            .scalars()
            .first()
        )
        if policy is None:
            print(f"[{i}] SKIP — no policy matching insurer_contains={case['insurer_contains']!r}")
            continue

        clauses = retrieve_relevant_clauses(db, policy_document_id=policy.id, question=case["question"])
        answer = llm_client.answer_policy_question(case["question"], clauses)

        checks = []
        if "expect_addressed" in case:
            checks.append(("addressed", answer.addressed == case["expect_addressed"]))
        if "expect_confidence_label" in case:
            checks.append(("confidence_label", answer.confidence_label == case["expect_confidence_label"]))
        if "expect_confidence_label_any" in case:
            checks.append(
                (
                    f"confidence_label in {case['expect_confidence_label_any']}",
                    answer.confidence_label in case["expect_confidence_label_any"],
                )
            )
        if case.get("expect_zero_citations"):
            checks.append(("zero_citations", len(answer.citations) == 0))
        if "must_contain_any" in case:
            found = any(s.lower() in answer.answer.lower() for s in case["must_contain_any"])
            checks.append((f"must_contain_any={case['must_contain_any']}", found))

        ok = all(result for _, result in checks)
        passed += ok
        status = "PASS" if ok else "FAIL"
        print(f"[{i}] {status} — {case['question']!r} ({policy.insurer_name})")
        for label, result in checks:
            if not result:
                print(f"      ✗ {label}")
        if not ok:
            print(f"      answer: {answer.answer[:200]}")

    db.close()
    print(f"\n{passed}/{len(cases)} passed")


if __name__ == "__main__":
    run()
