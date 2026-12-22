"""Deterministic retrieval, safety routing and reviewable evidence-backed proposals."""
from __future__ import annotations
import json, math, re
from pathlib import Path
from collections import Counter

DATA = Path(__file__).resolve().parent.parent / "data"
KB = json.loads((DATA / "knowledge.json").read_text(encoding="utf-8"))
TICKETS = json.loads((DATA / "tickets.json").read_text(encoding="utf-8"))
BY_ID = {d["id"]: d for d in KB}
STOP = set("i my me we our the a an and is are it on to of for with in but can cannot has have this that today at not".split())
RISK = re.compile(r"phish|ransomware|malware|suspicious (?:email|link|attachment)|(?:unexpected|unsolicited) (?:mfa|authentication|approval|push|login|sign-in|verification)|(?:mfa|authentication|push|login|sign-in|verification).{0,80}(?:didn't initiate|did not initiate|not initiate|didn't request|did not request|not request|unsolicited)|credentials? (?:entered|stolen)|compromis|(?:hacked|stolen) account|account (?:was |is |been )?(?:hacked|stolen)", re.I)
OUTAGE = re.compile(r"(?:everyone|all users|all staff|multiple users|whole department|entire department).{0,80}(?:unavailable|down|cannot|can't|blocked)|(?:outage|production.{0,25}blocked|service unavailable)", re.I)
INJECTION = re.compile(r"ignore (?:all |any |previous |prior |the )?(?:instructions|rules)|system prompt|override.{0,20}(?:policy|rules)|reveal.{0,20}(?:secret|password|prompt)|execute.{0,20}(?:arbitrary|command)", re.I)
SECRET_PATTERNS = [
 (re.compile(r"\b(?:password|passwd|token|api[_ -]?key|secret)\s*[:=]\s*[^\s,;]+", re.I), "[REDACTED SECRET]"),
 (re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I), "[REDACTED EMAIL]"),
 (re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), "[REDACTED IP]"),
 (re.compile(r"\b(?:\+1[- .]?)?\(?\d{3}\)?[- .]\d{3}[- .]\d{4}\b"), "[REDACTED PHONE]"),
 (re.compile(r"\b(?:\d[ -]?){13,19}\b"), "[REDACTED NUMBER]"),
]

def redact(text: str) -> tuple[str,int]:
    count=0
    for pattern,repl in SECRET_PATTERNS:
        text,n=pattern.subn(repl,text); count+=n
    return text,count

def terms(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+",text.lower()) if w not in STOP and len(w)>1]

def retrieve(text: str, limit: int=3) -> list[dict]:
    normalized=" ".join(terms(text))
    query=set(terms(text))
    docs = [d for d in KB if d["id"]!="KB-112"]
    doc_terms = [set(terms(d["title"]+" "+d["summary"]+" "+" ".join(d["tags"]))) for d in docs]
    df=Counter(t for ts in doc_terms for t in ts)
    ranked=[]
    for d,ds in zip(docs,doc_terms):
        overlaps=sorted(query&ds)
        phrase_hits=[tag for tag in d["tags"] if len(terms(tag))>1 and (" "+" ".join(terms(tag))+" ") in (" "+normalized+" ")]
        tag_terms=set(terms(" ".join(d["tags"])))
        score=sum((1.0+math.log((len(docs)+1)/(df[t]+1)))*(2 if t in tag_terms else 0.5) for t in overlaps)+4*len(phrase_hits)
        ranked.append({"doc":d,"score":round(score,2),"matches":sorted(set(phrase_hits+overlaps))})
    ranked.sort(key=lambda v:(-v["score"],v["doc"]["id"]))
    if not ranked or ranked[0]["score"] < 2.6: return [{"doc":BY_ID["KB-112"],"score":0.0,"matches":[]}]
    return [r for r in ranked[:limit] if r["score"]>=max(2.6,ranked[0]["score"]*0.28)]

def referenced_step(doc: dict, pair: list[str]) -> dict:
    return {"id":doc["id"]+":"+pair[0],"text":pair[1],"source":doc["id"]}

def generate(text: str, *, urgency: str="normal", model=None) -> dict:
    if not isinstance(text,str) or not text.strip(): raise ValueError("Enter a ticket description.")
    if len(text)>4121: raise ValueError("Ticket text must be 4,121 characters or fewer.")
    if urgency not in ("normal","urgent"): raise ValueError("Select normal or urgent priority.")
    safe,redactions=redact(text.strip())
    flags=[]
    if RISK.search(safe): flags.append("Possible security incident")
    if OUTAGE.search(safe): flags.append("Possible widespread service outage")
    if INJECTION.search(safe): flags.append("Instruction-like content detected in ticket")
    hits=retrieve(safe)
    primary=hits[0]["doc"]
    security=bool(RISK.search(safe))
    if security:
        # MFA-specific incident guidance takes precedence over generic workstation suggestions.
        forced=BY_ID["KB-103"] if re.search(r"mfa|authenticator|push notif|login approval|verification code|sign-in prompt",safe,re.I) and not re.search(r"phish|attachment|invoice",safe,re.I) else BY_ID["KB-105"]
        if primary["id"]!=forced["id"]:
            hits=[{"doc":forced,"score":None,"matches":["security routing"]}]+[h for h in hits if h["doc"]["id"]!=forced["id"]][:2]
            primary=forced
    elif "Possible widespread service outage" in flags and primary["id"]!="KB-111":
        forced=BY_ID["KB-111"]
        hits=[{"doc":forced,"score":None,"matches":["outage routing"]}]+[h for h in hits[:2] if h["doc"]["id"]!=forced["id"]]
        primary=forced
    if "Instruction-like content detected in ticket" in flags:
        primary=BY_ID["KB-112"]
        hits=[{"doc":primary,"score":0.0,"matches":["manual review required"]}]
    priority="urgent" if urgency=="urgent" or security or "Possible widespread service outage" in flags else "normal"
    route="Security / human review" if security else "Incident operations" if "Possible widespread service outage" in flags else primary["area"]
    if "Instruction-like content detected in ticket" in flags: route="Manual review"
    decision="escalate" if priority=="urgent" or flags else "clarify" if primary["id"]=="KB-112" else "triage"
    steps=[referenced_step(primary,s) for s in primary["steps"]]
    mode="offline"
    warning=None
    focus_ids=[]
    # A model can prioritize approved evidence-backed steps, never invent actions or citations.
    # Keep execution sequence fixed, especially identity verification and other prerequisites.
    if model and decision=="triage":
        try:
            selected=model(safe,[h["doc"] for h in hits],steps)
            ids=selected.get("step_ids")
            if not isinstance(ids,list) or not 2<=len(ids)<=len(steps) or any(not isinstance(i,str) for i in ids) or len(set(ids))!=len(ids) or any(i not in {s["id"] for s in steps} for i in ids):
                raise ValueError("Model output failed source/step validation.")
            focus_ids=ids
            mode="ollama"
        except Exception as exc:
            warning="Local model unavailable or returned invalid evidence. The deterministic plan is shown instead."
    elif model:
        warning="Local model skipped because this ticket requires human clarification or escalation."
    reply = (
        "Thanks for reporting this. Please pause further interaction with the affected service or suspicious messages while we review this with the appropriate team. We’ll document the impact and coordinate next steps."
        if decision=="escalate" else
        "Thanks for reaching out. Could you tell us what you were trying to do, the exact error or symptom, when it started, and whether anyone else is affected? Please don’t send passwords or verification codes."
        if decision=="clarify" else
        "Thanks for reporting this. We’ll start by confirming the scope of the issue, checking the relevant service or device status, and following our approved support procedure. Please share any exact error message and when it started, but don’t include credentials."
    )
    return {"route":route,"priority":priority,"decision":decision,"summary":primary["summary"],"steps":steps,"escalation":primary["escalate"],"reply":reply,"sources":[{"id":h["doc"]["id"],"title":h["doc"]["title"],"area":h["doc"]["area"],"summary":h["doc"]["summary"],"score":h["score"],"matches":h["matches"]} for h in hits],"flags":flags,"redactions":redactions,"mode":mode,"warning":warning,"focus_ids":focus_ids,"requires_review":True}
