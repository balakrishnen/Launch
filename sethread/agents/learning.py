"""How agents learn: lessons per seat, from two sources, curated by the seat's holder into rules.

  1 the checks     every patch the check ladder returned (factory runs), ids stripped so the lesson generalises
  2 the people     every agent patch a person rejected (with the reason they gave) or approved after a decision
                   ("CFO approved D-PO at $120k"), recorded in .sethread/feedback.jsonl by the review endpoints

consolidate() runs once a day (the "nightly" pass, triggered by the first factory or lessons call after 20 h) and merges both
into .sethread/lessons.json, one list per seat, so a new agent placed in a seat starts with what the seat learned. Each lesson
has a status: new | promoted (copied into the seat's plain-English rules) | dismissed (never shown to agents again). The
holder curates; agents never write their own lessons, so a lesson is always grounded in a check result or a person's words."""
from __future__ import annotations
import hashlib, json, os, re, time
from collections import defaultdict

ID = re.compile(r"\b[A-Z]{1,5}-[A-Z0-9][\w.-]*")
def _p(root, name): return os.path.join(root, ".sethread", name)

def record_feedback(root: str, patch, reviewer: str, verdict: str, reason: str = ""):
    """Called by the approve/reject endpoints for agent-authored patches."""
    if not str(getattr(patch, "author", "")).startswith("agent:"): return
    os.makedirs(os.path.dirname(_p(root, "feedback.jsonl")), exist_ok=True)
    rec = {"at": time.strftime("%Y-%m-%d %H:%M"), "patch": patch.id, "agent": patch.author.split(":", 1)[1], "reviewer": reviewer, "verdict": verdict,
           "reason": (reason or "").strip(), "rationale": patch.rationale, "kinds": sorted({o.kind for o in patch.ops})}
    with open(_p(root, "feedback.jsonl"), "a") as fh: fh.write(json.dumps(rec) + "\n")

def _feedback(root):
    try: return [json.loads(l) for l in open(_p(root, "feedback.jsonl")) if l.strip()]
    except FileNotFoundError: return []

def load(root) -> dict:
    try: return json.load(open(_p(root, "lessons.json")))
    except Exception: return {"at": None, "seats": {}}

def _lid(seat, text): return "LS" + hashlib.sha1(f"{seat}|{text}".encode()).hexdigest()[:8]

def consolidate(root: str, m: dict, force: bool = False) -> dict:
    from . import factory as F
    from .. import opmodel as OM
    cur = load(root)
    if not force and cur.get("at") and time.time() - cur.get("ts", 0) < 20 * 3600: return cur
    om = OM.get(m); seat = lambda a: F.seat_of(om, a) or f"agent:{a}"
    found = defaultdict(dict)
    def add(s, text, kind, agent, when, src, rule=None):
        l = found[s].setdefault(_lid(s, text), {"text": text, "rule": rule or text, "kind": kind, "count": 0, "agents": [], "first": when, "last": when, "sources": []})
        l["count"] += 1; l["last"] = max(l["last"] or "", when or ""); l["first"] = min(l["first"] or when or "", when or "")
        if agent not in l["agents"]: l["agents"].append(agent)
        if src and src not in l["sources"]: l["sources"] = (l["sources"] + [src])[-5:]
    for run in F.load_state(root).get("runs", []):
        for r in run.get("results", []):
            if r.get("verdict") == "return":
                for line in r.get("lines", []): add(seat(r["agent"]), ID.sub("<id>", line), "check", r["agent"], run.get("at"), r.get("patch"))
    for f in _feedback(root):
        if f["verdict"] == "rejected":
            text = f"{f['reviewer']} rejected a change to {', '.join(f['kinds'])}" + (f": {f['reason']}" if f["reason"] else " (no reason given)")
        else:
            if not f["reason"]: continue          # plain approvals teach nothing unless the reviewer said why
            text = f"{f['reviewer']} approved a change to {', '.join(f['kinds'])}: {f['reason']}"
        add(seat(f["agent"]), text, "human", f["agent"], f["at"], f["patch"], rule=f["reason"] or None)
    seats = cur.get("seats", {})
    for s, ls in found.items():
        old = seats.setdefault(s, {})
        for lid, l in ls.items():
            l["status"] = (old.get(lid) or {}).get("status", "new"); old[lid] = l
    out = {"at": time.strftime("%Y-%m-%d %H:%M"), "ts": time.time(), "seats": seats}
    os.makedirs(os.path.dirname(_p(root, "lessons.json")), exist_ok=True); json.dump(out, open(_p(root, "lessons.json"), "w"), indent=1)
    return out

def for_seat(root: str, seat: str, n: int = 6) -> list[dict]:
    ls = [dict(l, id=k) for k, l in (load(root).get("seats", {}).get(seat) or {}).items() if l.get("status") == "new"]
    return sorted(ls, key=lambda l: (l["kind"] != "human", -l["count"], l["last"] or ""))[:n]

def set_status(root: str, seat: str, lid: str, status: str) -> dict:
    cur = load(root); l = (cur.get("seats", {}).get(seat) or {}).get(lid)
    if not l: raise KeyError(lid)
    l["status"] = status; json.dump(cur, open(_p(root, "lessons.json"), "w"), indent=1)
    return l
