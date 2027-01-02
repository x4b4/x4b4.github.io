"""Export shared lexical/safety configuration for the dependency-free browser engine."""
from .engine import (KB,STOP,RISK,OUTAGE,HAZARD,INJECTION,SECRET_PATTERNS,REPLIES,reply_for,COMBINED_HAZARD_NOTICE,QUESTIONS,EVERYDAY,AUTH_CONTEXT,AUTH_CHALLENGE,AUTH_RECEIVED,AUTH_UNREQUESTED,AUTH_NOT_RECEIVED,AUTH_APPROVAL,AUTH_REPEAT)
import re

def browser_config():
    def pattern(p,global_=False):
        return {"pattern":p.pattern,"flags":("i" if p.flags & re.I else "")+("g" if global_ else "")}
    return {
        "knowledge":KB, "everyday":EVERYDAY, "stop":sorted(STOP),
        "risk":pattern(RISK),"auth_challenge":[pattern(p) for p in (AUTH_CONTEXT,AUTH_CHALLENGE,AUTH_UNREQUESTED)],
        "auth_repeat":[pattern(p) for p in (AUTH_CONTEXT,AUTH_APPROVAL,AUTH_REPEAT)],
        "auth_received":pattern(AUTH_RECEIVED),"auth_not_received":pattern(AUTH_NOT_RECEIVED,True),"outage":pattern(OUTAGE),"hazard":pattern(HAZARD),"injection":pattern(INJECTION),
        "redactions":[{**pattern(p,True),"replacement":replacement} for p,replacement in SECRET_PATTERNS],
        "replies":REPLIES,"questions":QUESTIONS,"combined_hazard_notice":COMBINED_HAZARD_NOTICE,
        "special_replies":{"certificate_urgent":reply_for("KB-121","escalate",False),"security_mfa":reply_for("KB-103","escalate",True),"manual":reply_for("KB-112","escalate",False),"urgent":reply_for("KB-101","escalate",False),"hazard":reply_for("KB-119","escalate",False,True)},
    }
