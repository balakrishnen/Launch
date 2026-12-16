"""Operating model: how the company (people and agents) is organised and how it decides.

Stored in meta.operating_model; built from the project's teams by adopting a teaming template, then edited by the customer.

  roles      seats: title, unit (business function), reports_to, holder (person), seat (human | human+agent | agent), the agents
             that work in the seat, the teams it leads
  decisions  decision rights per decision type: R (does the work), A (decides; exactly one), C (consulted), I (informed),
             spend limits [[usd, role], ...] (delegation of authority), and the forum where it is decided
  cadence    the operating rhythm: forums with frequency, owner, attendees, inputs (Launch views) and the decisions taken there
  kpis       what each function is measured on, read from Launch views

Analysis:
  route(m, decision, usd)   who decides this one (limits applied), how many reporting hops from R, which forum, expected wait
  dynamics(m)               decision dynamics: per decision type the decider, hops, forum wait, estimated and measured cycle
                            time, volume, load per person, bottlenecks, spans of control, structural findings
  fit(m)                    scores each teaming template against the project's characteristics, with reasons
  compare(m)                the same decisions' estimated cycle time under every template

Templates are expert recommendations the customer may adopt or ignore. Team structures follow Wheelwright & Clark
(functional, lightweight, heavyweight, autonomous); the integrated product team follows DoD IPPD / INCOSE practice;
decision rights use RACI with a delegation-of-authority matrix."""
from __future__ import annotations
import datetime as _d
from collections import defaultdict
from copy import deepcopy

FUNCTION_NAMES = {"engineering": "Engineering", "marketing": "Marketing", "sales": "Sales", "finance": "Finance", "supply_chain": "Supply chain",
                  "manufacturing": "Manufacturing", "quality": "Quality", "service": "Service", "people": "People", "legal": "Legal and compliance", "program": "Program"}
HEAD_TITLE = {"engineering": "Chief engineer", "marketing": "Head of marketing", "sales": "Head of sales", "finance": "CFO", "supply_chain": "Head of supply chain",
              "manufacturing": "Head of manufacturing", "quality": "Head of quality", "service": "Head of service", "people": "Head of people", "legal": "General counsel",
              "program": "Program manager"}
# which team leads a function when several teams belong to it
HEAD_TEAM_FOCUS = {"engineering": "systems", "supply_chain": "sourcing", "manufacturing": "manufacturing", "quality": "quality", "legal": "legal", "finance": "finance", "people": "hr"}

# decision types in hardware product development; `match` ties a decision to model changes so agent patches route to it
DECISIONS = {
    "D-REQ":    dict(name="Requirement change or relaxation", match=[("requirements", None)], volume=("change", "requirements")),
    "D-ARCH":   dict(name="Architecture choice from a trade study", match=[("trades", "decision")], volume=("count", "trades")),
    "D-ECO":    dict(name="Engineering change release", match=[("change_orders", "status")], volume=("count", "change_orders")),
    "D-PO":     dict(name="Purchase order", match=[("purchase_orders", None)], volume=("count", "purchase_orders"), spend=True),
    "D-TOOL":   dict(name="Tool kickoff or tool change", match=[("tooling", "status"), ("tooling", "cost_usd"), ("tooling", "kickoff")], volume=("count", "tooling"), spend=True),
    "D-SUPP":   dict(name="Supplier award", match=[("quotes", "awarded"), ("suppliers", "status")], volume=("count", "quotes")),
    "D-PRICE":  dict(name="List price and pricing changes", match=[("meta", "price")], volume=("fixed", 2)),
    "D-CLAIM":  dict(name="Marketing claim approval", match=[("claims", "approved")], volume=("count", "claims")),
    "D-GATE":   dict(name="Gate pass, hold or recycle", match=[("gates", "status")], volume=("count", "gates")),
    "D-DEV":    dict(name="Deviation, ship hold or release", match=[("deviations", None), ("work_orders", "hold")], volume=("count", "deviations")),
    "D-CAPA":   dict(name="Corrective action closure", match=[("capa", "status")], volume=("count", "capa")),
    "D-HIRE":   dict(name="Hire, offer or team change", match=[("teams", "members"), ("teams", "lead")], volume=("fixed", 4)),
    "D-LAUNCH": dict(name="Launch date and field action", match=[("meta", "launch_date")], volume=("fixed", 1)),
}

H = lambda f: f"head:{f}"
CEO = "ceo"

def _rights(A, R=None, C=(), I=(), limits=None, forum=None, note=""):
    return dict(A=A, R=R, C=list(C), I=list(I), limits=limits or [], forum=forum, note=note)

# --- templates ------------------------------------------------------------------------------------------------------
# Each template: when it fits, trade-offs, reporting rule, decision rights, cadence, plus scoring weights used by fit().
TEMPLATES = {
    "functional": dict(
        name="Functional organisation", source="Wheelwright & Clark (1992), functional team structure",
        when="Derivative products and cost-downs where deep functional expertise matters more than speed; stable requirements; few cross-team interfaces.",
        tradeoffs="Strong standards and expertise; slow cross-functional decisions (they climb to function heads and meet in monthly reviews); nobody owns the whole product below the CEO.",
        reporting="function", pm_authority="none",
        rights={"D-REQ": _rights(H("engineering"), "lead", forum="function_review"), "D-ARCH": _rights(H("engineering"), "lead", forum="function_review"),
                "D-ECO": _rights(H("engineering"), "lead", C=[H("manufacturing"), H("quality")], forum="ccb"),
                "D-PO": _rights(H("supply_chain"), "lead", limits=[[10000, "lead"], [100000, H("supply_chain")], [500000, H("finance")], [None, CEO]], forum="function_review"),
                "D-TOOL": _rights(H("manufacturing"), "lead", C=[H("finance")], limits=[[50000, H("manufacturing")], [250000, H("finance")], [None, CEO]], forum="function_review"),
                "D-SUPP": _rights(H("supply_chain"), "lead", C=[H("quality")], forum="function_review"), "D-PRICE": _rights(CEO, H("marketing"), C=[H("finance"), H("sales")], forum="business_review"),
                "D-CLAIM": _rights(H("legal"), H("marketing"), C=[H("engineering")], forum="function_review"), "D-GATE": _rights(CEO, H("program"), C=["all_heads"], forum="gate_review"),
                "D-DEV": _rights(H("quality"), "lead", forum="function_review"), "D-CAPA": _rights(H("quality"), "lead", forum="function_review"),
                "D-HIRE": _rights(H("people"), "head", forum="function_review"), "D-LAUNCH": _rights(CEO, H("program"), C=["all_heads"], forum="gate_review")},
        cadence={"standup": 1, "function_review": 30, "ccb": 14, "sop": 30, "business_review": 90, "gate_review": None},
        score=dict(novelty=-2, interfaces=-2, schedule=-2, regulated=1, size=1)),
    "lightweight": dict(
        name="Lightweight program manager", source="Wheelwright & Clark (1992), lightweight team structure",
        when="Product updates with moderate cross-functional work; a coordinator keeps the schedule but functions still decide.",
        tradeoffs="Better coordination than functional at low cost; the PM has no authority, so conflicts still escalate to function heads.",
        reporting="function", pm_authority="coordinate",
        rights=None, rights_from="functional", rights_patch={"D-ECO": _rights(H("engineering"), "lead", C=[H("manufacturing"), H("quality"), H("program")], forum="ccb")},
        cadence={"standup": 1, "program_review": 14, "function_review": 30, "ccb": 14, "sop": 30, "business_review": 90, "gate_review": None},
        score=dict(novelty=-1, interfaces=0, schedule=-1, regulated=1, size=1)),
    "heavyweight": dict(
        name="Heavyweight core team (matrix)", source="Wheelwright & Clark (1992), heavyweight team; Cooper stage-gate core team",
        when="New platforms with many cross-functional interfaces and schedule pressure; product decisions need one owner while functions keep standards and people.",
        tradeoffs="Fast, integrated product decisions in a weekly core team; needs a senior PM with real authority and function heads who accept it; two bosses for core-team members.",
        reporting="function+core", pm_authority="product",
        rights={"D-REQ": _rights(H("program"), H("engineering"), C=[H("marketing")], forum="core_team"), "D-ARCH": _rights(H("engineering"), "lead", C=[H("program")], forum="core_team"),
                "D-ECO": _rights(H("program"), "lead", C=[H("engineering"), H("manufacturing"), H("quality")], forum="ccb"),
                "D-PO": _rights(H("program"), "lead", limits=[[10000, "lead"], [150000, H("program")], [500000, H("finance")], [None, CEO]], forum="core_team"),
                "D-TOOL": _rights(H("program"), H("manufacturing"), C=[H("finance")], limits=[[150000, H("program")], [500000, H("finance")], [None, CEO]], forum="core_team"),
                "D-SUPP": _rights(H("supply_chain"), "lead", C=[H("quality"), H("program")], forum="core_team"), "D-PRICE": _rights(CEO, H("marketing"), C=[H("program"), H("finance"), H("sales")], forum="business_review"),
                "D-CLAIM": _rights(H("legal"), H("marketing"), C=[H("engineering")], forum="core_team"), "D-GATE": _rights(CEO, H("program"), C=["all_heads"], forum="gate_review"),
                "D-DEV": _rights(H("quality"), "lead", C=[H("program")], forum="core_team"), "D-CAPA": _rights(H("quality"), "lead", forum="core_team"),
                "D-HIRE": _rights("head", H("people"), C=[H("program")], forum="function_review"), "D-LAUNCH": _rights(CEO, H("program"), C=["all_heads"], forum="gate_review")},
        cadence={"standup": 1, "core_team": 7, "ccb": 7, "function_review": 30, "sop": 30, "business_review": 90, "gate_review": None},
        score=dict(novelty=2, interfaces=2, schedule=2, regulated=1, size=1)),
    "autonomous": dict(
        name="Autonomous (tiger) team", source="Wheelwright & Clark (1992), autonomous team structure",
        when="Breakthrough products, small co-located teams, extreme schedule pressure; the team owns everything up to its budget.",
        tradeoffs="Fastest decisions; weak functional standards and reuse, hard to hand over to manufacturing and service, does not scale past ~30 people.",
        reporting="program", pm_authority="all",
        rights=None, rights_from="heavyweight",
        rights_patch={"D-SUPP": _rights(H("program"), "lead", forum="core_team"), "D-DEV": _rights(H("program"), "lead", forum="core_team"), "D-CAPA": _rights(H("program"), "lead", forum="core_team"),
                      "D-ARCH": _rights(H("program"), "lead", forum="core_team"), "D-HIRE": _rights(H("program"), "lead", forum="core_team"),
                      "D-PO": _rights(H("program"), "lead", limits=[[25000, "lead"], [500000, H("program")], [None, CEO]], forum="core_team"),
                      "D-TOOL": _rights(H("program"), "lead", limits=[[500000, H("program")], [None, CEO]], forum="core_team")},
        cadence={"standup": 1, "core_team": 1, "ccb": 7, "sop": 30, "business_review": 90, "gate_review": None},
        score=dict(novelty=3, interfaces=1, schedule=3, regulated=-2, size=-3)),
    "ipt": dict(
        name="Integrated product teams, systems-engineering led", source="DoD IPPD handbook; INCOSE SE Handbook (IPTs); Team Topologies for platform and enabling teams",
        when="Complex multi-subsystem or regulated products: one IPT per architecture module, a system integration team (SE, test, reliability) owning interfaces, enabling teams for safety and compliance.",
        tradeoffs="Ownership follows the architecture so interfaces have owners and module decisions stay inside the module; needs a strong chief engineer and a CCB for interface changes; more forums.",
        reporting="ipt", pm_authority="product",
        rights=None, rights_from="heavyweight",
        rights_patch={"D-REQ": _rights(H("engineering"), "lead", C=[H("program"), H("marketing")], forum="system_board"), "D-ARCH": _rights(H("engineering"), "lead", C=[H("program")], forum="system_board"),
                      "D-ECO": _rights("lead", "lead", C=[H("engineering"), H("manufacturing")], forum="ipt_review", note="module-internal; interface-crossing changes go to the CCB with the chief engineer accountable")},
        cadence={"standup": 1, "ipt_review": 7, "system_board": 14, "core_team": 7, "ccb": 14, "sop": 30, "business_review": 90, "gate_review": None},
        score=dict(novelty=1, interfaces=3, schedule=1, regulated=3, size=2)),
}
FORUMS = {"standup": ("Team stand-up", "lead", ["board"]), "function_review": ("Function review", "head", ["staffing", "risk_register"]),
          "program_review": ("Program review", H("program"), ["board", "risk_register", "gates"]), "core_team": ("Core team meeting", H("program"), ["board", "risk_register", "business_case", "coverage"]),
          "ccb": ("Change control board", H("engineering"), ["change_orders", "suspect_links"]), "ipt_review": ("IPT review", "lead", ["req_spec", "dfmea", "dvpr"]),
          "system_board": ("System integration board", H("engineering"), ["icd", "req_spec", "coverage", "fta"]), "sop": ("Monthly S&OP", H("supply_chain"), ["sop_capacity", "procurement"]),
          "business_review": ("Quarterly business review", CEO, ["business_case", "business_sensitivity", "unit_economics"]), "gate_review": ("Gate review", CEO, ["gates", "business_case", "risk_register"])}
KPIS = {"engineering": [("Open coverage gaps", "coverage"), ("Failing derivations", "req_spec")], "marketing": [("Claims with passing evidence", "claims"), ("Contribution margin", "unit_economics")],
        "sales": [("Channels with terms agreed", "unit_economics")], "finance": [("NPV of remaining decision", "business_case"), ("BOM vs target", "cost")],
        "supply_chain": [("Capacity vs demand", "sop_capacity"), ("Parts on time", "procurement")], "manufacturing": [("First-pass yield", "work_orders")],
        "quality": [("Supplier PPM vs target", "ppm"), ("Open CAPA", "capa")], "service": [("Field claim rate", "fracas")], "people": [("Seats filled", "staffing")],
        "legal": [("Claims approved", "claims")], "program": [("Gate on time", "gates"), ("Open high risks", "risk_register")]}

def _resolve(tid):
    t = deepcopy(TEMPLATES[tid])
    if t.get("rights") is None:
        base = _resolve(t["rights_from"])["rights"]; base.update(deepcopy(t.get("rights_patch") or {})); t["rights"] = base
    return t

def _team_function(m):
    from .agents import org as O
    return O.team_function(m)

def _modules(m):
    """Architecture modules for IPTs: the project's subsystem teams (teams.kind = subsystem), which already own a slice of the architecture."""
    return [k for k, t in m.get("teams", {}).items() if t.get("kind") == "subsystem"]

def adopt(m, tid: str) -> dict:
    """Build an operating model from the project's teams under a template. Keeps existing holders and agent seats."""
    t = _resolve(tid); tf = _team_function(m); teams = m.get("teams", {}); company = (m.get("meta") or {}).get("company", "")
    from .agents import org as O
    roles = {CEO: dict(title="CEO / general manager", unit="executive", department="Executive", reports_to=None, holder=((m.get("meta") or {}).get("ceo") or "CEO"), seat="human", agents=[], teams=[])}
    heads = {}
    for fid in FUNCTION_NAMES:
        cands = [k for k, f in tf.items() if f == fid]
        if not cands: continue
        pref = HEAD_TEAM_FOCUS.get(fid); lead_team = next((k for k in cands if teams[k].get("focus") == pref), cands[0])
        heads[fid] = H(fid)
        roles[H(fid)] = dict(title=HEAD_TITLE[fid], unit=fid, department=_dept(fid), reports_to=CEO, holder=teams[lead_team].get("lead", ""), seat="human+agent", agents=[f"{fid}/lead"], teams=[lead_team])
    agents = O.agents()
    SEAT_FOCUS = {"risk": "reliability", "verification": "test", "supply_chain/planning": "procurement", "supply_chain/trade": "logistics", "sales/retail": "sales",
                  "sales/d2c": "sales", "sales/forecast": "sales", "finance/fpa": "finance", "finance/accounting": "finance", "service/warranty": "service", "service/support": "service",
                  "people/org": "hr", "people/recruiting": "hr", "legal/ip": "legal", "legal/product_safety": "safety", "people": "hr"}
    focus_team = {tm.get("focus"): tk for tk, tm in teams.items() if tm.get("focus")}
    seat_of = {}
    for a, v in agents.items():
        if v.get("lead"): continue
        f = SEAT_FOCUS.get(a, a); seat_of[a] = focus_team.get(f)
    for tk, tm in teams.items():
        fid = tf[tk]; head = heads.get(fid)
        if head and tk in roles[head]["teams"]:
            roles[head]["agents"] += [a for a, t in seat_of.items() if t == tk]; continue
        rid = f"lead:{tk}"
        if t["reporting"] == "program": rep = H("program")
        elif t["reporting"] == "ipt" and tk in _modules(m): rep = H("engineering")
        else: rep = head or CEO
        subs = [a for a, t_ in seat_of.items() if t_ == tk]
        roles[rid] = dict(title=f"{tm.get('name', tk)} lead" + (" (IPT)" if t["reporting"] == "ipt" and tk in _modules(m) else ""), unit=fid, department=_dept(fid), reports_to=rep,
                          holder=tm.get("lead", ""), seat="human+agent" if subs else "human", agents=subs, teams=[tk],
                          core_team=(t["reporting"] in ("function+core", "ipt") and fid != "engineering") or tk in _modules(m))
    if t["reporting"] == "program":
        for fid, h in heads.items():
            if fid != "program": roles[h]["reports_to"] = H("program") if fid in ("engineering", "manufacturing", "quality", "supply_chain", "marketing") else CEO
    seated = {a for r in roles.values() for a in r["agents"]}
    for a, v in agents.items():            # agents with no team of their own sit with their function head
        if a not in seated and v["function"] in heads: roles[heads[v["function"]]]["agents"].append(a)
    for r in roles.values(): r["agents"] = list(dict.fromkeys(r["agents"]))
    cadence = {}
    for fid_, every in t["cadence"].items():
        name, owner, inputs = FORUMS[fid_]
        cadence[fid_] = dict(name=name, every_days=every, owner=owner, inputs=inputs, decides=[d for d, r in t["rights"].items() if r.get("forum") == fid_])
    om = dict(template=tid, template_name=t["name"], company=company, adopted=_d.date.today().isoformat(), roles=roles, decisions=t["rights"], cadence=cadence,
              kpis={f: [dict(name=n, view=v) for n, v in KPIS.get(f, [])] for f in heads}, notes="")
    old = (m.get("meta") or {}).get("operating_model") or {}
    for rid, r in (old.get("roles") or {}).items():          # keep the customer's edits to holders and seats
        if rid in om["roles"]: om["roles"][rid].update({k: r[k] for k in ("holder", "seat", "rules") if r.get(k)})
    return om

def get(m, default_template: str = "heavyweight") -> dict:
    """The project's operating model. Seat holders are not stored separately: a seat that leads a team shows that team's lead,
    so the Teams page and the operating model never disagree. Without a saved model, the organisation's default template applies."""
    om = (m.get("meta") or {}).get("operating_model")
    if not om: return adopt(m, default_template)
    om = deepcopy(om); teams = m.get("teams", {})
    for r in om["roles"].values():
        tk = (r.get("teams") or [None])[0]
        if tk in teams: r["holder"] = teams[tk].get("lead", "") or r.get("holder", "")
        r.setdefault("department", _dept(r.get("unit")))
    if "ceo" in om["roles"]: om["roles"]["ceo"]["holder"] = (m.get("meta") or {}).get("ceo") or om["roles"]["ceo"].get("holder", "")
    return om

def _dept(unit):
    from .agents import org as O
    return O.FUNCTION_DEPARTMENT.get(unit, "Executive" if unit == "executive" else "")

# --- routing --------------------------------------------------------------------------------------------------------

def _role_for(om, ref, r_role=None):
    """Turn a rights reference ('head', 'lead', 'head:x', 'ceo') into a role id, relative to the role doing the work."""
    roles = om["roles"]
    if ref in roles: return ref
    if ref == "lead": return r_role
    if ref == "head":
        u = roles.get(r_role, {}).get("unit"); return H(u) if H(u) in roles else CEO
    return CEO if ref not in roles else ref

def _hops(om, a, b):
    """Reporting distance between two roles (up from a to the common manager, then down to b)."""
    if not a or not b or a == b: return 0
    up = lambda r: [r] + (up(om["roles"][r]["reports_to"]) if om["roles"].get(r, {}).get("reports_to") else [])
    pa, pb = up(a), up(b); common = next((x for x in pa if x in pb), None)
    return (pa.index(common) + pb.index(common)) if common else len(pa) + len(pb)

def route(m, decision: str, usd: float | None = None, r_role: str | None = None, om=None) -> dict:
    om = om or get(m); d = om["decisions"].get(decision)
    if not d: return {"decision": decision, "role": None, "why": "no decision right defined"}
    r_role = r_role or _role_for(om, d.get("R") or "lead", next((k for k in om["roles"] if k.startswith("lead:")), None))
    a = d["A"]; why = "accountable"
    if usd is not None and d.get("limits"):
        for lim, who in d["limits"]:
            if lim is None or usd <= lim: a = who; why = f"spend ${usd:,.0f} within {'no' if lim is None else f'${lim:,.0f}'} limit"; break
    role = _role_for(om, a, r_role); forum = om["cadence"].get(d.get("forum") or "", {})
    every = forum.get("every_days")
    return {"decision": decision, "name": DECISIONS.get(decision, {}).get("name", decision), "role": role, "title": om["roles"].get(role, {}).get("title", role),
            "holder": om["roles"].get(role, {}).get("holder", ""), "why": why, "hops": _hops(om, r_role, role), "forum": forum.get("name", ""),
            "wait_days": (every / 2 if every else 7.0), "consulted": d.get("C", [])}

def decision_for_op(op) -> str | None:
    for did, d in DECISIONS.items():
        for kind, field in d["match"]:
            if op.kind == kind and (field is None or field in (op.value or {})): return did
    return None

def op_spend(m, op) -> float | None:
    v = op.value or {}
    if op.kind == "purchase_orders": return sum(float(l.get("qty", 0)) * float(l.get("unit_cost_usd", 0)) for l in v.get("lines") or [])
    if op.kind == "tooling": return float(v.get("cost_usd") or (m.get("tooling", {}).get(op.id, {}) or {}).get("cost_usd") or 0)
    return None

# --- decision dynamics ----------------------------------------------------------------------------------------------

HOP_DAYS = 2.0     # handoff delay per reporting hop (a message, a calendar slot); a planning assumption, overridable in om["hop_days"]

def _volume(m, did):
    kind, arg = DECISIONS[did]["volume"]
    if kind == "fixed": return arg
    if kind == "count": return len(m.get(arg, {}))
    if kind == "change": return sum(1 for r in m.get(arg, {}).values() if int(r.get("rev") or 1) > 1) or len(m.get(arg, {})) // 5
    return 0

def _measured(m):
    """Cycle times from history: ECO raised → released, per-approver lag; CAPA due vs closed."""
    days = lambda a, b: (_d.date.fromisoformat(b[:10]) - _d.date.fromisoformat(a[:10])).days
    eco, lag = [], defaultdict(list)
    for k, c in m.get("change_orders", {}).items():
        if c.get("date") and c.get("released"): eco.append(days(c["date"], c["released"]))
        for team, ap in (c.get("approvals") or {}).items():
            if c.get("date") and ap.get("date"): lag[ap.get("by") or team].append(days(c["date"], ap["date"]))
    capa = [(k, days(v["due"], v["closed"])) for k, v in m.get("capa", {}).items() if v.get("due") and v.get("closed")]
    return {"D-ECO": {"n": len(eco), "mean_days": sum(eco) / len(eco) if eco else None, "max_days": max(eco) if eco else None},
            "approver_lag": {p: sum(v) / len(v) for p, v in lag.items()}, "capa_late": [(k, d) for k, d in capa if d > 0]}

def dynamics(m, om=None) -> dict:
    om = om or get(m); hop = float(om.get("hop_days", HOP_DAYS)); meas = _measured(m); rows = []; load = defaultdict(float); holders = defaultdict(list)
    for did in DECISIONS:
        r = route(m, did, om=om)
        if not r.get("role"): rows.append({"decision": did, "name": DECISIONS[did]["name"], "role": None, "finding": "no one is accountable"}); continue
        vol = _volume(m, did); est = r["wait_days"] + r["hops"] * hop
        mm = meas.get(did) or {}
        rows.append({**r, "volume": vol, "est_days": est, "measured_days": mm.get("mean_days"), "measured_n": mm.get("n")})
        load[r["holder"] or r["role"]] += vol
    for rid, ro in om["roles"].items(): holders[ro.get("holder") or "(vacant)"].append(rid)
    reports = defaultdict(list)
    for rid, ro in om["roles"].items():
        if ro.get("reports_to"): reports[ro["reports_to"]].append(rid)
    depth = lambda r: 0 if not om["roles"].get(r, {}).get("reports_to") else 1 + depth(om["roles"][r]["reports_to"])
    findings = []
    total = sum(load.values()) or 1
    for who, v in sorted(load.items(), key=lambda x: -x[1]):
        if v / total > 0.30: findings.append(f"bottleneck: {who} decides {v / total:.0%} of the program's decisions")
    for p, rs in holders.items():
        if p != "(vacant)" and len(rs) >= 3: findings.append(f"one person, many seats: {p} holds {len(rs)} roles ({', '.join(rs)})")
    for rid, ro in om["roles"].items():
        if not ro.get("holder"): findings.append(f"vacant seat: {rid} {ro['title']}")
    for mgr, rs in reports.items():
        if len(rs) > 10: findings.append(f"span of control: {om['roles'][mgr]['title']} has {len(rs)} direct reports")
    for row in rows:
        if row.get("measured_days") and row["measured_days"] > 2 * row["est_days"]: findings.append(f"{row['decision']} takes {row['measured_days']:.0f} days in practice vs {row['est_days']:.0f} by design")
    for p, l in sorted(meas["approver_lag"].items(), key=lambda x: -x[1])[:1]:
        if l > 5: findings.append(f"slowest change approver: {p}, {l:.0f} days on average after the ECO is raised")
    for d, r in om["decisions"].items():
        if r.get("A") and r.get("A") == r.get("R") and d != "D-ECO": findings.append(f"{d}: the same seat does the work and decides it")
    return {"template": om.get("template_name"), "rows": rows, "load": dict(load), "findings": findings, "measured": meas,
            "structure": {"roles": len(om["roles"]), "people": len([p for p in holders if p != "(vacant)"]), "agents": sum(len(r.get("agents") or []) for r in om["roles"].values()),
                          "depth": max((depth(r) for r in om["roles"]), default=0), "max_span": max((len(v) for v in reports.values()), default=0)}}

def characteristics(m) -> dict:
    from . import bizops as BO
    od = BO.org_design(m); ifs = len(m.get("interfaces", {})); cross = sum(len(p["interfaces"]) for p in od["pairs"])
    people = {p for t in m.get("teams", {}).values() for p in (t.get("members") or [])}
    sev = sum(1 for f in m.get("fm_assessments", {}).values() if int(f.get("S") or 0) >= 9)
    new_parts = sum(1 for p in m.get("parts", {}).values() if (p.get("attrs") or {}).get("make_buy") in ("make", None) and p.get("discipline"))
    launch = ((m.get("meta") or {}).get("business") or {}).get("launch_date"); today = ((m.get("program") or {}).get("status_date") or _d.date.today().isoformat())[:10]
    months = ((_d.date.fromisoformat(launch) - _d.date.fromisoformat(today)).days / 30.4) if launch else None
    return {"people": len(people), "teams": len(m.get("teams", {})), "interfaces": ifs, "cross_team_share": cross / ifs if ifs else 0, "severe_modes": sev,
            "regulations": len(m.get("regulations", {})), "trades": len(m.get("trades", {})), "months_to_launch": months, "new_design_parts": new_parts}

def fit(m) -> list[dict]:
    c = characteristics(m)
    lvl = {"novelty": 1 if c["trades"] >= 3 or c["new_design_parts"] > 20 else 0, "interfaces": 1 if c["cross_team_share"] > 0.4 else (0 if c["cross_team_share"] > 0.2 else -1),
           "schedule": 1 if (c["months_to_launch"] is not None and c["months_to_launch"] < 12) else 0, "regulated": 1 if c["severe_modes"] or c["regulations"] > 3 else 0,
           "size": 1 if c["people"] > 30 else (0 if c["people"] > 12 else -1)}
    why = {"novelty": f"{c['trades']} trade studies, {c['new_design_parts']} new-design parts", "interfaces": f"{c['cross_team_share']:.0%} of {c['interfaces']} interfaces cross teams",
           "schedule": f"{c['months_to_launch']:.0f} months to launch" if c["months_to_launch"] is not None else "no launch date", "regulated": f"{c['severe_modes']} severity ≥ 9 modes, {c['regulations']} regulations",
           "size": f"{c['people']} people in {c['teams']} teams"}
    out = []
    for tid, t in TEMPLATES.items():
        s = 5 + sum(t["score"][k] * lvl[k] for k in lvl); reasons = []
        for k in lvl:
            w = t["score"][k] * lvl[k]
            if w: reasons.append(("+" if w > 0 else "−") + f" {k}: {why[k]}")
        d = dynamics(m, adopt(m, tid))
        est = [r["est_days"] for r in d["rows"] if r.get("est_days") is not None]
        out.append({"template": tid, "name": t["name"], "score": s, "reasons": reasons, "when": t["when"], "tradeoffs": t["tradeoffs"], "source": t["source"],
                    "mean_decision_days": sum(est) / len(est) if est else None, "findings": len(d["findings"])})
    return sorted(out, key=lambda x: (-x["score"], x["mean_decision_days"] or 99))

def compare(m) -> dict:
    """Estimated cycle time per decision type under every template."""
    tabs = {tid: {r["decision"]: r for r in dynamics(m, adopt(m, tid))["rows"]} for tid in TEMPLATES}
    return {"templates": list(TEMPLATES), "rows": [{"decision": d, "name": DECISIONS[d]["name"], **{tid: tabs[tid][d] for tid in TEMPLATES}} for d in DECISIONS]}

def svg(om) -> str:
    """Org chart: CEO, function heads in a row, team leads stacked under their head. Seats held with agents carry an agent badge."""
    from html import escape as E
    roles = om["roles"]; kids = defaultdict(list)
    for rid, r in roles.items():
        if r.get("reports_to"): kids[r["reports_to"]].append(rid)
    top = next(r for r, v in roles.items() if not v.get("reports_to"))
    heads = kids[top]; W, Hh, gx, gy = 168, 46, 12, 22
    cols = [[h] + sorted(kids[h], key=lambda x: roles[x]["title"]) for h in heads]
    deep = lambda h: kids[h] + [g for k in kids[h] for g in deep(k)]
    cols = [[h] + [x for x in deep(h)] for h in heads]
    width = max(1, len(cols)) * (W + gx) + gx; height = 40 + Hh + gy * 2 + max((len(c) for c in cols), default=1) * (Hh + 10) + 20
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" font-family="Inter, system-ui, sans-serif" font-size="11">',
           '<style>.b{fill:#fff;stroke:#5b6b7a;stroke-width:1}.h{fill:#eef3f8;stroke:#2f4a64;stroke-width:1.2}.t{fill:#1d2a36;font-weight:600}.s{fill:#5b6b7a}.l{stroke:#9aa8b5;fill:none}.a{fill:#c25b2a}</style>']
    def box(x, y, rid, cls):
        r = roles[rid]; n = len(r.get("agents") or [])
        out.append(f'<rect class="{cls}" x="{x}" y="{y}" width="{W}" height="{Hh}" rx="5"/>')
        out.append(f'<text class="t" x="{x + 8}" y="{y + 17}">{E(r["title"][:26])}</text><text class="s" x="{x + 8}" y="{y + 33}">{E((r.get("holder") or "vacant")[:22])}</text>')
        if n: out.append(f'<circle class="a" cx="{x + W - 14}" cy="{y + 14}" r="8"/><text x="{x + W - 14}" y="{y + 18}" text-anchor="middle" fill="#fff" font-size="10">{n}</text>')
    cx = width / 2 - W / 2; box(cx, 10, top, "h")
    y1 = 10 + Hh + gy * 2
    out.append(f'<path class="l" d="M{width / 2} {10 + Hh} V{10 + Hh + gy}"/>')
    if cols: out.append(f'<path class="l" d="M{gx + W / 2} {10 + Hh + gy} H{gx + (len(cols) - 1) * (W + gx) + W / 2}"/>')
    for i, c in enumerate(cols):
        x = gx + i * (W + gx)
        out.append(f'<path class="l" d="M{x + W / 2} {10 + Hh + gy} V{y1}"/>')
        for j, rid in enumerate(c):
            y = y1 + j * (Hh + 10)
            if j: out.append(f'<path class="l" d="M{x + 6} {y - 10 - Hh / 2 if j == 1 else y - 10 - Hh / 2} V{y + Hh / 2} H{x + 14}"/>')
            box(x + (14 if j else 0), y, rid, "h" if j == 0 else "b") if j == 0 else box(x + 14, y, rid, "b")
    out.append(f'<text class="s" x="{gx}" y="{height - 6}">{E(om.get("template_name", ""))} · orange badge = agents working in the seat</text></svg>')
    return "".join(out)
