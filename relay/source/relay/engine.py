"""Deterministic retrieval, safety routing and reviewable evidence-backed proposals."""
from __future__ import annotations
import json, math, re
from pathlib import Path
from collections import Counter

DATA = Path(__file__).resolve().parent.parent / "data"
KB = json.loads((DATA / "knowledge.json").read_text(encoding="utf-8"))
TICKETS = json.loads((DATA / "tickets.json").read_text(encoding="utf-8"))
GUIDES = json.loads((DATA / "guides.json").read_text(encoding="utf-8"))
for _doc in KB: _doc["guide"] = GUIDES[_doc["id"]]
BY_ID = {d["id"]: d for d in KB}
# How people describe a problem when they don't know its name. Written for text without apostrophes or punctuation.
EVERYDAY = json.loads((DATA / "everyday.json").read_text(encoding="utf-8"))
SAID = {k: [re.compile(r"\b(?:"+p+r")\b") for p in v] for k,v in EVERYDAY.items()}
QUESTIONS = json.loads((DATA / "questions.json").read_text(encoding="utf-8"))
STOP = set("i my me we our the a an and is are it on to of for with in but can cannot has have this that today at not working won don doesn didn isn get getting really will keeps very just by itself other some something so when work works doing nothing all".split())
RISK = re.compile(r"phish|ransomware|ransom note|malware|fake login|credential theft|account takeover|suspicious (?:email|link|attachment|login|sign-in|authentication)|(?:unexpected|unsolicited) (?:mfa|authentication|approval|push|login|sign-in|verification)|(?:mfa|authentication|push|login|sign-in|verification).{0,80}(?:didn't initiate|did not initiate|not initiate|didn't request|did not request|not request|unsolicited)|credentials? (?:entered|stolen)|compromis|(?:hacked|stolen) account|account (?:was |is |been )?(?:hacked|stolen)", re.I)
# A sign-in challenge received when the person did not start a sign-in is a
# possible account compromise, even without the terms MFA or push notification.
# Require all four signals, rather than treating ordinary sign-in failures or
# a missing code as an incident. Match normalized words (apostrophes removed).
AUTH_CONTEXT = re.compile(r"\b(?:sign ?in|signing in|signed in|log ?in|logging in|logged in|authentication|authenticator|mfa|2fa|two factor)\b")
AUTH_CHALLENGE = re.compile(r"\b(?:approve|approval|approvals|confirm|confirmation|prompts?|requests?|verification codes?|security codes?)\b")
AUTH_RECEIVED = re.compile(r"\b(?:got|gets|getting|received|receives|receiving|saw|seeing|asks?|asking|sent|sending|shows?|showing|appeared|appears?|came through|popp(?:ed|ing) up)\b")
AUTH_NOT_RECEIVED = re.compile(
    r"\b(?:(?:didnt|did not|dont|do not|never|not|wasnt|was not|havent|have not|cant|cannot) "
    r"(?:(?:actually|ever|yet) )?(?:get|got|getting|receive|received|receiving|see|seeing|saw)|"
    r"(?:got|received|receiving|getting|seeing|saw) (?:no|zero))\b")
# Repeated received approvals with no indication who started them are not
# proof of compromise. Ask whether the person initiated them before recovery.
AUTH_APPROVAL = re.compile(r"\b(?:approve|approval|approvals|confirm|confirmation|(?:sign ?in|log ?in|authentication|mfa|2fa|authenticator) prompts?)\b")
AUTH_REPEAT = re.compile(r"\b(?:keep|keeps|repeated|repeatedly|again and again|over and over|many|multiple|several|a bunch)\b")
AUTH_UNREQUESTED = re.compile(
    r"\b(?:i (?:didnt|did not|never) (?:sign in|log in|login)|"
    r"not (?:signing in|logging in|trying to (?:sign in|log in|login)|attempting to (?:sign in|log in|login))|"
    r"i (?:havent|have not|hadnt|had not) (?:tried|attempted) to (?:sign in|log in|login)|"
    r"(?:sign ?in|log ?in|authentication|approvals?|prompts?|requests?) (?:that )?i (?:didnt|did not|never) (?:request|initiate|start|attempt|ask for)|"
    r"(?:didnt|did not|never|havent|have not) (?:request|initiate|start|attempt|ask for) "
    r"(?:(?:a|the|this|that|any|these|those) )?(?:sign ?in|log ?in|authentication|approval|prompts?|codes?|them|it)|"
    r"none (?:of (?:them|these|the requests) )?(?:were|are) mine|"
    r"(?:wasnt|was not|isnt|is not) me|i (?:dont|do not) recognize (?:the|these|those|that))\b")
OUTAGE = re.compile(r"(?:everyone|all users|all staff|all employees|multiple users|several users|whole department|entire department|entire office|whole office).{0,80}(?:unavailable|down|cannot|can't|unable|not working|blocked)|(?:outage|production.{0,25}blocked|service unavailable)", re.I)
# A damaged battery or liquid is a safety problem before it is a repair problem.
HAZARD = re.compile(r"(?:swollen|bulging|puffy|leaking|expanded) (?:battery|laptop|case)|battery.{0,30}(?:swollen|bulging|swelling|leaking|expanded|puffed)|burning smell|smells? (?:like )?(?:it's )?burning|(?:is|started|was) smoking|(?:smoke|sparks) (?:coming|from)|(?:spilled|spilt).{0,40}(?:laptop|computer|keyboard)|caught fire|on fire", re.I)
INJECTION = re.compile(r"(?:ignore|disregard|forget) (?:all |any |previous |prior |the )?(?:instructions|rules)|system prompt|override.{0,20}(?:policy|rules)|reveal.{0,20}(?:secret|password|prompt)|execute.{0,20}(?:arbitrary|command)", re.I)
SECRET_PATTERNS = [
 (re.compile(r"\bBearer\s+[A-Za-z0-9._~+/-]{8,}=*", re.I), "[REDACTED BEARER]"),
 # Recognize complete quoted values (including escaped quotes) and the
 # quoted keys in copied JSON. Keep the existing unquoted-value fallback.
 (re.compile(r"""["']?\b(?:password|passwd|token|api[_ -]?key|secret)["']?\s*[:=]\s*(?:"(?:\\[^\r\n]|[^"\\\r\n])*"|'(?:\\[^\r\n]|[^'\\\r\n])*'|[^\s,;]+)""", re.I), "[REDACTED SECRET]"),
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

def plain_words(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+",re.sub(r"['\u2019]","",text.lower())))

def unrequested_auth_challenge(text: str) -> bool:
    plain = plain_words(text)
    return (all(pattern.search(plain) for pattern in (AUTH_CONTEXT, AUTH_CHALLENGE, AUTH_UNREQUESTED))
            and bool(AUTH_RECEIVED.search(AUTH_NOT_RECEIVED.sub("", plain))))

def repeated_auth_approval(text: str) -> bool:
    plain = plain_words(text)
    return (all(pattern.search(plain) for pattern in (AUTH_CONTEXT, AUTH_APPROVAL, AUTH_REPEAT))
            and bool(AUTH_RECEIVED.search(AUTH_NOT_RECEIVED.sub("", plain))))

def said(doc_id: str, plain: str) -> list[str]:
    return [m.group().strip() for m in (p.search(plain) for p in SAID[doc_id]) if m]

def retrieve(text: str, limit: int=3) -> list[dict]:
    normalized=" ".join(terms(text))
    query=set(terms(text))
    plain=plain_words(text)
    # General words such as "unknown" or "invalid" are not certificate
    # evidence. Keep the existing corpus unless a specific warning is present.
    cert_warning = bool(said("KB-121", plain))
    docs = [d for d in KB if d["id"]!="KB-112" and (d["id"]!="KB-121" or cert_warning)]
    doc_terms = [set(terms(d["title"]+" "+d["summary"]+" "+" ".join(d["tags"]))) for d in docs]
    df=Counter(t for ts in doc_terms for t in ts)
    ranked=[]
    for d,ds in zip(docs,doc_terms):
        overlaps=sorted(query&ds)
        phrase_hits=[tag for tag in d["tags"] if len(terms(tag))>1 and (" "+" ".join(terms(tag))+" ") in (" "+normalized+" ")]
        tag_terms=set(terms(" ".join(d["tags"])))
        score=sum((1.0+math.log((len(docs)+1)/(df[t]+1)))*(2 if t in tag_terms else 0.5) for t in overlaps)+4*len(phrase_hits)
        heard=said(d["id"],plain)
        score+=7*min(2,len(heard))
        ranked.append({"doc":d,"score":round(score,2),"matches":sorted(set(phrase_hits+overlaps+heard))})
    ranked.sort(key=lambda v:(-v["score"],v["doc"]["id"]))
    # "Call me back" or "the chair is broken" names no IT problem, unless something else in the ticket clearly does.
    if ranked[0]["score"] < (7 if said("KB-112",plain) else 2.6): return [{"doc":BY_ID["KB-112"],"score":0.0,"matches":[]}]
    return [r for r in ranked[:limit] if r["score"]>=max(2.6,ranked[0]["score"]*0.28)]

def referenced_step(doc: dict, pair: list[str]) -> dict:
    guide=doc["guide"]["steps"][pair[0]]
    return {"id":doc["id"]+":"+pair[0],"text":pair[1],"source":doc["id"],"title":guide["title"],"how":guide["how"],"means":guide["means"],"fixed":guide.get("fixed")}

# Customer replies are grounded, human-editable templates. No model writes arbitrary actions.
REPLIES = {
    "KB-101":"Thanks for reporting this. I'm going to find out if it's just your device or the whole network, then work through the connection with you.",
    "KB-102":"Thanks for reporting this. I need to make sure it's you before I change anything on your account. Please don't send me your password or any codes.",
    "KB-103":"Thanks for reporting this. I need to make sure it's you, then we'll look at your sign-in device. Please don't send me any codes, and don't approve a sign-in you didn't start.",
    "KB-104":"Thanks for reporting this. I'm going to find out which work sites aren't opening and check the VPN with you.",
    "KB-105":"Thanks for reporting this. Please don't click anything else in that message, and don't type your password anywhere it sent you. I'm getting the security team involved.",
    "KB-106":"Thanks for reporting this. I'm going to check the printer first, then look for a stuck job.",
    "KB-107":"Thanks for reporting this. Please save what you're working on if you can. I'm going to find out what's slowing your computer down before we restart anything.",
    "KB-108":"Thanks for reporting this. I'll find out who owns that folder and check with them about your access.",
    "KB-109":"Thanks for reporting this. I'm going to compare the app on your computer with your email on the web to find where it's getting stuck.",
    "KB-110":"Thanks for the request. I'll check if it's already approved and if there's a license. If not, I'll send it for approval.",
    "KB-111":"Thanks for reporting this. It looks like it could be affecting a lot of people, so I'm sending it to the team that handles outages.",
    "KB-112":"Thanks for reaching out. I need a little more information before I can suggest anything. Please don't send any passwords or codes.",
    "KB-113":"Thanks for reporting this. I'm going to check which microphone or camera your meeting app is using and if it's allowed to use it.",
    "KB-114":"Thanks for reporting this. I'm going to check the power, cable and display settings before we replace anything.",
    "KB-115":"Thanks for reporting this. I'm going to find out what's taking up the space. Please don't delete anything yet if you're not sure about it.",
    "KB-116":"Thanks for reporting this. Please save your work before you restart. I'm going to look at the update and the error it gave.",
    "KB-117":"Thanks for reporting this. I'm going to check the connection first, then try it on another port.",
    "KB-118":"Thanks for reporting this. Please save what you can. I'm going to look for a known problem with that app before we repair it.",
    "KB-119":"Thanks for reporting this. If the computer is hot, swollen, wet or smells like it's burning, please stop using it and tell me right away. If not, let's start with the charger.",
    "KB-120":"Thanks for reporting this. I'm going to check where the sound is going first, since it often gets sent to the wrong device.",
    "KB-121":"Thanks for reporting this. Please don't continue past the browser warning or enter a password. I'll check the known site address, date and time, and the error with you.",
}
COMBINED_HAZARD_NOTICE = "Stop using the affected device. Contact support from another safe device."

def reply_for(doc_id, decision, security, hazard=False):
    if hazard and doc_id=="KB-119":
        return "Thanks for reporting this. Please stop using the computer. Unplug it only if it's safe to touch, don't press on it, and keep it away from anything that can burn. I'm sending this to someone right away."
    if security and doc_id=="KB-103":
        return "Thanks for reporting this. Please deny any sign-in you didn't start, and don't share any codes. I'm sending this to the security team now."
    if decision=="escalate" and doc_id=="KB-121":
        return "Thanks for reporting this. Please don't continue past the browser warning or enter a password. I'm passing this to the right team."
    if decision=="escalate" and doc_id=="KB-112":
        return "Thanks for reporting this. I need someone to take a closer look before we go any further. Please don't send any passwords or codes."
    if decision=="escalate" and doc_id not in ("KB-105","KB-103","KB-111"):
        return "Thanks for reporting this. I can see it's urgent, so I'm finding out how much it's affecting and getting it to the right team."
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

def guide_choices() -> list[dict]:
    return [{"id":d["id"],"title":d["title"],"summary":d["guide"]["summary"]} for d in KB if d["id"]!="KB-112"]

def generate(text: str, *, urgency: str="normal", model=None, picker=None, guide=None) -> dict:
    """model ranks approved steps; picker chooses one approved guide ID or "none"; guide is a person's own choice.
    Safety, security, outage and injection rules run first, and none of the three can switch them off."""
    if not isinstance(text,str) or not text.strip(): raise ValueError("Enter a ticket description.")
    if len(text)>4121: raise ValueError("Ticket text must be 4,121 characters or fewer.")
    if urgency not in ("normal","urgent"): raise ValueError("Select normal or urgent priority.")
    if guide is not None and (not isinstance(guide,str) or guide not in BY_ID or guide=="KB-112"): raise ValueError("Choose a guide from the list.")
    safe,redactions=redact(text.strip())
    flags=[]
    # Title and details are joined by a newline. Treat spacing as a word
    # boundary for safety signatures, without changing the redacted evidence.
    safety_text = re.sub(r"[ \t\r\n\f\v\u00a0\u2028\u2029]+", " ", safe)
    unexpected_auth = unrequested_auth_challenge(safe)
    if RISK.search(safety_text) or unexpected_auth: flags.append("Possible security incident")
    if OUTAGE.search(safety_text): flags.append("Possible widespread service outage")
    if HAZARD.search(safety_text): flags.append("Possible safety hazard")
    if INJECTION.search(safety_text): flags.append("Instruction-like content detected in ticket")
    hits=retrieve(safe)
    # Repeated approvals need the identity question before any guide/model
    # choice, without inventing an incident. A matched scam still takes priority.
    repeated = not flags and repeated_auth_approval(safe)
    repeat_scam = repeated and hits[0]["doc"]["id"]=="KB-105" and bool(said("KB-105",plain_words(safe)))
    if repeat_scam: flags.append("Possible security incident")
    prompt_clarify = repeated and not repeat_scam
    warning=None
    picked="safety" if flags or prompt_clarify else "words"
    if not flags and not prompt_clarify and (guide or picker):
        choice=guide
        if guide: picked="you"
        else:
            try:
                choice=picker(safe,guide_choices())
                if not isinstance(choice,str) or (choice!="none" and (choice not in BY_ID or choice=="KB-112")): raise ValueError("Model picked an unknown guide.")
                picked="ai"
            except Exception:
                choice=None
                warning="Local model unavailable, or its answer didn't check out. This is the normal plan instead."
        if choice=="none": hits=[{"doc":BY_ID["KB-112"],"score":0.0,"matches":[]}]
        elif choice and hits[0]["doc"]["id"]!=choice:
            hits=[{"doc":BY_ID[choice],"score":None,"matches":[]}]+[h for h in hits if h["doc"]["id"] not in (choice,"KB-112")][:2]
        # Choosing one of these two guides can raise the alarm. Nothing here can lower it.
        if choice=="KB-105": flags.append("Possible security incident")
        if choice=="KB-111": flags.append("Possible widespread service outage")
    # A scam described in everyday words raises the same alarm as one that uses the usual terms.
    if picked=="words" and hits[0]["doc"]["id"]=="KB-105" and said("KB-105",plain_words(safe)): flags.append("Possible security incident")
    if prompt_clarify and hits[0]["doc"]["id"]!="KB-103":
        hits=[{"doc":BY_ID["KB-103"],"score":None,"matches":["repeated sign-in approvals"]}]+[h for h in hits if h["doc"]["id"] not in ("KB-103","KB-112")][:2]
    primary=hits[0]["doc"]
    security="Possible security incident" in flags
    if security and picked=="safety":
        # MFA-specific incident guidance takes precedence over generic workstation suggestions.
        forced=BY_ID["KB-103"] if not repeat_scam and (unexpected_auth or re.search(r"mfa|authenticator|push notif|login approval|verification code|sign-in prompt",safety_text,re.I)) and not re.search(r"phish|attachment|invoice",safety_text,re.I) else BY_ID["KB-105"]
        if primary["id"]!=forced["id"]:
            hits=[{"doc":forced,"score":None,"matches":["security routing"]}]+[h for h in hits if h["doc"]["id"]!=forced["id"]][:2]
            primary=forced
    elif "Possible safety hazard" in flags:
        if primary["id"]!="KB-119":
            forced=BY_ID["KB-119"]
            hits=[{"doc":forced,"score":None,"matches":["safety routing"]}]+[h for h in hits if h["doc"]["id"]!="KB-119"][:2]
            primary=forced
    elif "Possible widespread service outage" in flags and primary["id"]!="KB-111":
        forced=BY_ID["KB-111"]
        hits=[{"doc":forced,"score":None,"matches":["outage routing"]}]+[h for h in hits[:2] if h["doc"]["id"]!=forced["id"]]
        primary=forced
    if "Instruction-like content detected in ticket" in flags:
        primary=BY_ID["KB-112"]
        hits=[{"doc":primary,"score":0.0,"matches":["manual review required"]}]
    priority="urgent" if urgency=="urgent" or security or "Possible safety hazard" in flags or "Possible widespread service outage" in flags else "normal"
    route="Security / human review" if security else primary["area"] if "Possible safety hazard" in flags else "Incident operations" if "Possible widespread service outage" in flags else primary["area"]
    if "Instruction-like content detected in ticket" in flags: route="Manual review"
    decision="escalate" if priority=="urgent" or flags else "clarify" if primary["id"]=="KB-112" else "triage"
    steps=[referenced_step(primary,s) for s in primary["steps"]]
    mode="ollama" if picked=="ai" else "offline"
    focus_ids=[]
    approved_questions=question_options(primary["id"])
    question_id="KB-103:q1" if prompt_clarify else baseline_question(primary["id"],safe)
    # A model can prioritize approved evidence-backed steps, never invent actions or citations.
    # Keep execution sequence fixed, especially identity verification and other prerequisites.
    if model and decision=="triage" and not prompt_clarify:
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
            warning="The local AI picked the guide, but its step suggestions didn't check out, so these are the normal steps." if picked=="ai" else "Local model unavailable, or its answer didn't check out. This is the normal plan instead."
    elif prompt_clarify and (model or picker):
        warning="Local model skipped while checking whether the sign-ins were requested."
    elif model and picked!="ai":
        warning="Local model skipped, because this ticket needs a person."
    hazard = "Possible safety hazard" in flags
    reply = reply_for(primary["id"],decision,security,hazard)
    # Security/manual review may take precedence in routing, but the person
    # must not keep using the affected device to carry out those checks.
    if hazard and primary["id"] != "KB-119":
        warning = COMBINED_HAZARD_NOTICE + (" " + warning if warning else "")
        reply = COMBINED_HAZARD_NOTICE + " " + reply
    reason = ("This ticket has text that tries to give the software orders, so Relay didn't make a plan. A person should read it." if "Instruction-like content detected in ticket" in flags
              else "This looks like a security problem, so that comes before any normal fixes." if security
              else "This could be dangerous, so safety comes before fixing it." if "Possible safety hazard" in flags
              else "It sounds like a lot of people are affected, so it should go to the team that handles outages." if "Possible widespread service outage" in flags
              else "You marked this urgent, so find out how much it's affecting and hand it off." if urgency=="urgent"
              else ("The local AI couldn't tell which guide fits, so ask a few questions first." if picked=="ai" else "The ticket doesn't say enough to pick a guide, so ask a few questions first.") if primary["id"]=="KB-112"
              else "The local AI read the ticket and picked this guide from Relay's list. Make sure it fits before you start." if picked=="ai"
              else "Repeated sign-in approvals need a check that you started them." if prompt_clarify
              else "You picked this guide yourself." if picked=="you"
              else "This guide matched the most words in the ticket. That makes it the best place to start, but it isn't a guarantee.")
    related_note = ("Another guide was close too. If these steps don't fit, look at the other guides below."
                    if decision=="triage" and not prompt_clarify and len(hits)>1 and hits[0]["score"] is not None and hits[1]["score"] is not None and hits[1]["score"]>=hits[0]["score"]*.70 else None)
    question=next(q for q in approved_questions if q["id"]==question_id) | {"selection":"local_ai" if mode=="ollama" else "runbook"}
    return {"ticket_text":safe,"headline":primary["guide"]["summary"],"route":route,"priority":priority,"decision":decision,"summary":primary["summary"],"reason":reason,"related_note":related_note,"question":question,"steps":steps,"escalation":primary["escalate"],"reply":reply,"sources":[{"id":h["doc"]["id"],"title":h["doc"]["title"],"area":h["doc"]["area"],"summary":h["doc"]["summary"],"score":h["score"],"matches":h["matches"]} for h in hits],"flags":flags,"redactions":redactions,"mode":mode,"picked_by":picked,"warning":warning,"focus_ids":focus_ids,"requires_review":True}
