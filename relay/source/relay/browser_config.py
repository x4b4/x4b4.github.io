"""Export shared lexical/safety configuration for the dependency-free browser engine."""
from .engine import (KB,STOP,RISK,OUTAGE,HAZARD,INJECTION,SECRET_PATTERNS,REPLIES,reply_for,QUESTIONS,EVERYDAY)
import re

def browser_config():
    def pattern(p,global_=False):
        return {"pattern":p.pattern,"flags":("i" if p.flags & re.I else "")+("g" if global_ else "")}
    return {
        "knowledge":KB, "everyday":EVERYDAY, "stop":sorted(STOP),
        "risk":pattern(RISK),"outage":pattern(OUTAGE),"hazard":pattern(HAZARD),"injection":pattern(INJECTION),
        "redactions":[{**pattern(p,True),"replacement":replacement} for p,replacement in SECRET_PATTERNS],
        "replies":REPLIES,"questions":QUESTIONS,
        "special_replies":{"security_mfa":reply_for("KB-103","escalate",True),"manual":reply_for("KB-112","escalate",False),"urgent":reply_for("KB-101","escalate",False),"hazard":reply_for("KB-119","escalate",False,True)},
    }
