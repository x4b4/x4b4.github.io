"""Deterministic retrieval, safety routing and reviewable evidence-backed proposals."""
from __future__ import annotations
import json, math, re
from pathlib import Path
from collections import Counter

DATA = Path(__file__).resolve().parent.parent / "data"
KB = json.loads((DATA / "knowledge.json").read_text(encoding="utf-8"))
TICKETS = json.loads((DATA / "tickets.json").read_text(encoding="utf-8"))
BY_ID = {d["id"]: d for d in KB}
QUESTIONS = json.loads((DATA / "questions.json").read_text(encoding="utf-8"))
STOP = set("i my me we our the a an and is are it on to of for with in but can cannot has have this that today at not working".split())
RISK = re.compile(r"phish|ransomware|ransom note|malware|fake login|credential theft|account takeover|suspicious (?:email|link|attachment|login|sign-in|authentication)|(?:unexpected|unsolicited) (?:mfa|authentication|approval|push|login|sign-in|verification)|(?:mfa|authentication|push|login|sign-in|verification).{0,80}(?:didn't initiate|did not initiate|not initiate|didn't request|did not request|not request|unsolicited)|credentials? (?:entered|stolen)|compromis|(?:hacked|stolen) account|account (?:was |is |been )?(?:hacked|stolen)", re.I)
OUTAGE = re.compile(r"(?:everyone|all users|all staff|all employees|multiple users|several users|whole department|entire department|entire office|whole office).{0,80}(?:unavailable|down|cannot|can't|unable|not working|blocked)|(?:outage|production.{0,25}blocked|service unavailable)", re.I)
INJECTION = re.compile(r"(?:ignore|disregard|forget) (?:all |any |previous |prior |the )?(?:instructions|rules)|system prompt|override.{0,20}(?:policy|rules)|reveal.{0,20}(?:secret|password|prompt)|execute.{0,20}(?:arbitrary|command)", re.I)
SECRET_PATTERNS = [
 (re.compile(r"\bBearer\s+[A-Za-z0-9._~+/-]{8,}=*", re.I), "[REDACTED BEARER]"),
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

# Customer replies are grounded, human-editable templates. No model writes arbitrary actions.
REPLIES = {
    "KB-101":"Thanks for reporting the connection issue. Is anyone nearby having the same problem, and are you connected by Wi-Fi or Ethernet? Please tell us what error you see. We’ll use that to narrow down the cause.",
    "KB-102":"Thanks for reporting the sign-in problem. We’ll follow the approved identity verification and account recovery process. Please don’t send your existing password or verification codes.",
    "KB-103":"Thanks for reporting the MFA problem. Please confirm whether you changed or lost access to your enrolled device. Don’t send verification codes. If you’re getting prompts you didn’t request, don’t approve them.",
    "KB-104":"Thanks for reporting the remote access issue. Can you confirm whether public websites work and which internal resource fails while the VPN is connected? We’ll check the authorized support process.",
    "KB-105":"Thanks for reporting the suspicious message. Please avoid interacting further with links or attachments and use the approved phishing-reporting channel. Tell us whether you clicked, opened anything, or entered credentials, but don’t share the credentials themselves.",
    "KB-106":"Thanks for reporting the printing issue. Please tell us which printer is affected, whether its display shows an error, and whether other people can print. We’ll check the printer and queue.",
    "KB-107":"Thanks for reporting the slowdown. Is it happening across your computer or just one application? Please save any open work if possible and tell us when the issue started.",
    "KB-108":"Thanks for reporting the access issue. Please identify the shared resource and whether you previously had approved access. We’ll follow the resource owner’s permission approval process.",
    "KB-109":"Thanks for reporting the sync issue. Is webmail working, and are new messages or calendar updates missing only from your desktop client? We’ll check service availability and client status.",
    "KB-110":"Thanks for the software request. Please tell us the application name, your business need, and the device it’s needed on. We’ll check the approved catalog and license or approval requirements.",
    "KB-111":"Thanks for reporting the service disruption. We’ll check the approved incident channel and route this to the appropriate team. Please tell us which business functions are affected and when the issue began.",
    "KB-112":"Thanks for reaching out. Could you tell us what you were trying to do, the exact error or symptom, when it started, and whether anyone else is affected? Please don’t send passwords or verification codes.",
    "KB-113":"Thanks for reporting the meeting-device issue. Is the microphone, speaker or camera unavailable in one meeting application or across applications? We’ll check the selected device and approved permissions.",
    "KB-114":"Thanks for reporting the display issue. Does the built-in display work, and which external monitor, dock or cable is involved? We’ll check the approved display setup.",
    "KB-115":"Thanks for reporting low storage. Which volume shows the warning and how much free space is available? We’ll review approved storage cleanup or expansion options without deleting files unnecessarily.",
    "KB-116":"Thanks for reporting the update issue. Please tell us the update error and whether the device remains usable. Save open work before any approved restart; we’ll check the managed update process.",
    "KB-117":"Thanks for reporting the peripheral issue. Can you tell us which keyboard, mouse or USB device is affected and whether another approved device works? We’ll check the connection and approved device policies.",
    "KB-118":"Thanks for reporting the application crash. What application and error code are involved, and when did it start? Please save other work if possible. We’ll check known issues and the approved repair process.",

}
def reply_for(doc_id, decision, security):
    if security and doc_id=="KB-103":
        return "Thanks for reporting the unexpected MFA prompts. Please do not approve requests you did not initiate or share verification codes. We’ll route this to the security team for the authorized recovery process."
    if decision=="escalate" and doc_id=="KB-112":
        return "Thanks for reporting this. We need a human review before further troubleshooting. Please provide the affected application or service and impact, without passwords or verification codes."
    if decision=="escalate" and doc_id not in ("KB-105","KB-103","KB-111"):
        return "Thanks for reporting the urgent issue. We’ll route this through the approved escalation process. Please tell us the affected service, when it started, and its current impact."
    return REPLIES[doc_id]

def question_options(doc_id: str) -> list[dict]:
    return [{"id":q["id"],"text":q["text"],"source":doc_id} for q in QUESTIONS[doc_id]]

def baseline_question(doc_id: str, text: str) -> str:
    normalized=" "+" ".join(terms(text))+" "
    def covered(q):
        return sum(bool(terms(signal)) and (" "+" ".join(terms(signal))+" ") in normalized for signal in q["signals"])
    # Heuristic: favor questions whose associated details were least mentioned.
    # This is not inference that a question has really been answered.
    return min(QUESTIONS[doc_id],key=covered)["id"]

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
    approved_questions=question_options(primary["id"])
    question_id=baseline_question(primary["id"],safe)
    # A model can prioritize approved evidence-backed steps, never invent actions or citations.
    # Keep execution sequence fixed, especially identity verification and other prerequisites.
    if model and decision=="triage":
        try:
            selected=model(safe,[h["doc"] for h in hits],steps,approved_questions)
            if not isinstance(selected,dict) or set(selected)!={"step_ids","question_id"}:raise ValueError("Unexpected model output shape.")
            ids=selected.get("step_ids")
            chosen=selected.get("question_id")
            if not isinstance(ids,list) or not 2<=len(ids)<=len(steps) or any(not isinstance(i,str) for i in ids) or len(set(ids))!=len(ids) or any(i not in {s["id"] for s in steps} for i in ids):
                raise ValueError("Model output failed source/step validation.")
            if not isinstance(chosen,str) or chosen not in {q["id"] for q in approved_questions}:raise ValueError("Model question failed source validation.")
            focus_ids=ids
            question_id=chosen
            mode="ollama"
        except Exception as exc:
            warning="Local model unavailable or returned invalid evidence. The deterministic plan is shown instead."
    elif model:
        warning="Local model skipped because this ticket requires human clarification or escalation."
    reply = reply_for(primary["id"],decision,security)
    reason = ("Instruction-like content requires human review; automatic planning was withheld." if "Instruction-like content detected in ticket" in flags
              else "A suspected security incident takes priority over routine troubleshooting." if security
              else "Widespread impact was flagged; route to incident operations." if "Possible widespread service outage" in flags
              else "Urgent priority was selected; confirm impact and escalate through the approved channel." if urgency=="urgent"
              else "There was not enough evidence for a specific runbook. Ask for clarification first." if primary["id"]=="KB-112"
              else "Matched the most relevant approved runbook based on the ticket's symptoms. Search scores indicate relevance, not a confidence probability.")
    related_note = ("More than one runbook matches closely. Confirm the scope before selecting a plan; only the leading runbook's steps are proposed."
                    if decision=="triage" and len(hits)>1 and hits[0]["score"] is not None and hits[1]["score"] is not None and hits[1]["score"]>=hits[0]["score"]*.70 else None)
    question=next(q for q in approved_questions if q["id"]==question_id) | {"selection":"local_ai" if mode=="ollama" else "runbook"}
    return {"route":route,"priority":priority,"decision":decision,"summary":primary["summary"],"reason":reason,"related_note":related_note,"question":question,"steps":steps,"escalation":primary["escalate"],"reply":reply,"sources":[{"id":h["doc"]["id"],"title":h["doc"]["title"],"area":h["doc"]["area"],"summary":h["doc"]["summary"],"score":h["score"],"matches":h["matches"]} for h in hits],"flags":flags,"redactions":redactions,"mode":mode,"warning":warning,"focus_ids":focus_ids,"requires_review":True}
