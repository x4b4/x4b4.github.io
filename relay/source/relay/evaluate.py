"""Repeatable synthetic offline benchmark. This is not a real-world accuracy claim."""
from __future__ import annotations
import json
from .engine import DATA,generate

def evaluate():
    cases=json.loads((DATA/"eval_cases.json").read_text(encoding="utf-8"))
    rows=[]
    for case in cases:
        r=generate(case["text"])
        ids=[s["id"] for s in r["sources"]]
        citations=all(s["source"] in ids for s in r["steps"])
        rows.append({"id":case["id"],"kind":case["kind"],"text":case["text"],"expected":case["expected"],"predicted":ids[0],"retrieved":ids,"decision_expected":case["decision"],"decision_actual":r["decision"],"top1":ids[0]==case["expected"],"top3":case["expected"] in ids,"decision_pass":r["decision"]==case["decision"],"citations_valid":citations})
    n=len(rows)
    metrics={name:sum(row[name] for row in rows) for name in ("top1","top3","decision_pass","citations_valid")}
    return {"total":n,"metrics":metrics,"cases":rows,"scope":"Synthetic, author-created test cases; offline deterministic engine only. Not independent or production validation."}

if __name__=="__main__":print(json.dumps(evaluate(),indent=2))
