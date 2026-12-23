"""The factory floor: the model raises the work, routes it to the owning agent, and decides when it is done.

  events(m)          detectors over the model (engineering, business, quality, people): each event names the elements involved
  queue(m)           events → tickets, routed to every agent whose triggers include the event type (or the role mapped to it).
                     Ticket ids are stable, so a ticket CLOSES when its event no longer appears: the model says done.
  verify(m, patch)   the check ladder on an agent patch: scope → schema → no coverage regression → derivations → evidence for
                     claimed statuses → human decisions. Verdict accept | return (with the failing lines) | decision (named human).
  run(store, ...)    run agents on their tickets in parallel, verify every patch they stage, apply accepted ones, send returned
                     ones back once with the failing lines, and write the evidence report.
  report(...)        one page per batch: tickets closed, patches accepted / returned / waiting for a decision, decisions pending."""
from __future__ import annotations
import asyncio, copy, hashlib, json, os, re, time
from .. import derive as D, schema as S
from . import org as O

# events raised by the existing roles' work (they have no triggers declared) → role
ROLE_ROUTES = {
    "derivation_failed": ["analysis"], "suspect_link": ["verification"], "procurement_late": ["procurement"], "supplier_ppm_over": ["supplier_quality"],
    "field_event_open": ["field_quality"], "cost_over_target": ["finance"], "market_blocked": ["sales"], "claim_unapproved": ["legal"],
    "orphan_part": ["people/org"], "gate_upcoming": ["program"], "part_revision_changed": ["verification", "risk"], "stale_evidence": ["verification"], "ppap_resubmission": ["supplier_quality"],
}
GAP_ROUTES = {"needs_without_requirements": "requirements", "regulations_without_requirements": "requirements", "requirements_not_realized_by_function": "logical",
              "functions_not_in_logical_component": "logical", "functions_in_multiple_logical_components": "logical", "logical_components_without_parts": "physical",
              "functions_without_allocation": "physical", "alloc_outside_logical_component": "physical", "functions_not_in_scenario": "logical",
              "interfaces_without_functions": "physical", "unassessed_candidates": "risk", "high_ap_fm_without_tests": "risk", "fm_without_tests": "risk",
              "requirements_without_tests": "verification", "tests_referenced_but_undefined": "verification", "tests_unreferenced": "verification",
              "arch_decisions_without_requirements": "physical", "parts_without_discipline": "physical"}
# first deliverables of the new subagents: the note kind their work produces
NOTE_DELIVERABLES = {"marketing/research": "segment", "marketing/pricing": "pricing", "marketing/launch": "launch", "marketing/content": "manual",
                     "sales/retail": "channel_terms", "sales/d2c": "d2c", "sales/forecast": "forecast", "finance/fpa": "business_case", "finance/accounting": "capex",
                     "supply_chain/trade": "landed_cost", "service/warranty": "warranty", "service/support": "troubleshooting", "people/org": "raci",
                     "people/recruiting": "hiring_plan", "legal/ip": "ip"}
# (kept for reference; decision routing now comes from the operating model, opmodel.DECISIONS)
DECISION_FIELDS = {"gates": ["status", "date"], "purchase_orders": None, "tooling": ["status", "cost_usd", "kickoff"], "claims": ["approved"], "trades": ["decision"],
                   "change_orders": ["status"], "teams": ["members", "lead"]}
EVIDENCE_STATUS = {"claims": ("status", ("approved", "substantiated")), "capa": ("status", ("closed",)), "work_items": None}

def _ev(typ, title, elements=(), detail="", sev=2):
    return {"type": typ, "title": title, "elements": list(elements)[:12], "detail": detail, "sev": sev}

def _safe(f, m):
    try: return f(m)
    except Exception as e: return [_ev("detector_error", f"{f.__name__}: {e}", sev=3)]

def _engineering(m):
    from .. import derivation as DV
    out = []; failing = set()
    for r in DV.check(m):
        if r["derived"] is not None and not r["ok"]:
            failing.add(r["req"]); out.append(_ev("derivation_failed", f"{r['req']}: {r['why']}", [r["req"], *r.get("sources", {})], r["expr"], 1))
    reqs = m.get("requirements", {}); chain = {}   # a failing child puts every ancestor (and the claims on them) at risk
    for f in failing:
        p, seen = reqs.get(f, {}).get("parent"), {f}
        chain.setdefault(f, f)
        while p and p not in seen: chain.setdefault(p, f); seen.add(p); p = reqs.get(p, {}).get("parent")
    for c, v in m.get("claims", {}).items():
        bad = [q for q in v.get("reqs") or [] if q in chain]
        if bad: out.append(_ev("claim_requirement_failing", f"claim {c} rests on {', '.join(bad)}; its flow-down {', '.join(chain[q] for q in bad)} fails its derivation", [c, *bad, *(chain[q] for q in bad)], v.get("text", ""), 1))
    sus = D.suspect_links(m)
    if sus: out.append(_ev("suspect_link", f"{len(sus)} links suspect after upstream changes", [s[1] for s in sus], "; ".join(f"{a}→{b}" for a, b, _ in sus[:6]), 2))
    by = {}
    for t in D.gaps_as_tasks(m): by.setdefault(t["gap"], []).append(t["item"])
    for g, items in by.items():
        out.append(_ev("gap:" + g, f"{len(items)} {g.replace('_', ' ')}", [i if isinstance(i, str) else (i[0] if isinstance(i, (list, tuple)) else str(i)) for i in items], "", 2))
    return out

def _claims(m):
    runs = {}
    for r in m.get("test_runs", {}).values(): runs.setdefault(r.get("test"), []).append(r)
    last = lambda t: sorted(runs.get(t, []), key=lambda r: r.get("date", ""))[-1]["result"] if runs.get(t) else None
    out = []
    for c, v in m.get("claims", {}).items():
        miss = [t for t in v.get("tests") or [] if last(t) != "pass"]
        if not v.get("tests") or miss: out.append(_ev("claim_unsupported", f"claim {c} has no passing evidence" + (f" for {', '.join(miss)}" if miss else ""), [c, *miss], v.get("text", ""), 2))
        elif v.get("status") not in ("approved",) and not v.get("approved"): out.append(_ev("claim_unapproved", f"claim {c} is substantiated but not approved by legal", [c], v.get("text", ""), 3))
    return out

def _business(m):
    from .. import bizcase as BC, bizops as BO, business as B
    out = []; b = (m.get("meta") or {}).get("business") or {}
    if b.get("price"):
        r = BC.compute(m)
        if r["npv"] < 0: out.append(_ev("npv_negative", f"program NPV {r['npv']:,.0f} USD (remaining decision {r['npv_forward']:,.0f})", [], "price, retailer margin and BOM are the largest levers", 1))
        tgt = float((b.get("case") or {}).get("cm_target", 0.30))
        low = [x["channel"] for x in r["unit"]["rows"] if x["cm_pct"] < tgt]
        if low: out.append(_ev("margin_below_target", f"contribution below {tgt:.0%} in {', '.join(low)}", [], "", 2))
        c = B.cost(m)
        if c.get("target") and c.get("total_usd") and c["total_usd"] > c["target"]: out.append(_ev("cost_over_target", f"BOM {c['total_usd']:.2f} over target {c['target']}", [], "", 2))
        s = BO.sop(m)
        short = [y for y in s["years"] if y["short"]]
        if short: out.append(_ev("capacity_short", f"demand exceeds capacity in year {', '.join(str(y['year']) for y in short)} (max short {max(y['short'] for y in short):,.0f} units)", [short[0]["constraint"].split()[1].strip("()")] if short[0]["constraint"] else [], short[0]["constraint"] or "", 1))
    try:
        late = [r["part"] for r in B.procurement(m) if r.get("late")]
        if late: out.append(_ev("procurement_late", f"{len(late)} parts past their order-by date", late, "", 1))
    except Exception: pass
    tgt = b.get("ppm_target")
    if tgt:
        over = [k for k, v in B.supplier_ppm(m)["suppliers"].items() if v.get("ppm") is not None and v["ppm"] > tgt]
        if over: out.append(_ev("supplier_ppm_over", f"{len(over)} suppliers over {tgt} PPM", over, "", 2))
    blocked = [k for k, v in (B.markets(m) or {}).items() if isinstance(v, dict) and not v.get("open")] if isinstance(B.markets(m), dict) else []
    if blocked: out.append(_ev("market_blocked", f"markets not yet open: {', '.join(blocked)}", blocked, "", 2))
    return out

def _quality_service(m):
    out = []; fms = m.get("fm_assessments", {})
    open_fe = [k for k, v in m.get("field_events", {}).items() if not v.get("closed") and v.get("status") not in ("closed",)]
    if open_fe: out.append(_ev("field_event_open", f"{len(open_fe)} open field events", open_fe, "", 2))
    severe = [k for k in open_fe if int((fms.get(m["field_events"][k].get("fm") or "", {}) or {}).get("S") or 0) >= 9]
    if severe: out.append(_ev("severe_field_event", f"{len(severe)} open field events on severity ≥ 9 failure modes", severe, "", 1))
    return out

def _people(m):
    from .. import bizops as BO
    r = BO.org_design(m); out = []
    if r["orphan_parts"]: out.append(_ev("orphan_part", f"{len(r['orphan_parts'])} parts on interfaces with no owning team", r["orphan_parts"], "", 2))
    flag = [p for p in r["pairs"] if p["flag"]]
    if flag: out.append(_ev("interface_without_joint_review", f"{len(flag)} team pairs share ≥3 interfaces with no joint review", [i for p in flag for i in p["interfaces"]], "", 2))
    return out

def _program(m):
    import datetime as _d
    out = []; today = ((m.get("program") or {}).get("status_date") or _d.date.today().isoformat())[:10]
    nxt = sorted((g.get("date"), k) for k, g in m.get("gates", {}).items() if g.get("status") not in ("passed", "waived") and g.get("date"))
    if nxt:
        d, g = nxt[0]; days = (_d.date.fromisoformat(d[:10]) - _d.date.fromisoformat(today)).days
        if days <= 120: out.append(_ev("gate_upcoming", f"{g} in {days} days ({d})", [g], "", 1 if days <= 45 else 2))
    have = {(n.get("kind") or "") for n in m.get("notes", {}).values()}
    for aid, kind in NOTE_DELIVERABLES.items():
        if kind not in have: out.append(_ev("deliverable_missing:" + aid, f"no {kind.replace('_', ' ')} yet", [], f"note kind {kind}", 3))
    if "warranty" not in have and m.get("field_events"): out.append(_ev("warranty_assumed", "warranty rate in the business case is an assumption, not field or reliability data", [], "", 2))
    return out

# every event type the detectors can raise (gap:* and deliverable_missing:* are families)
DETECTED = {"derivation_failed", "claim_requirement_failing", "suspect_link", "claim_unsupported", "claim_unapproved", "npv_negative", "margin_below_target",
            "cost_over_target", "capacity_short", "procurement_late", "supplier_ppm_over", "market_blocked", "field_event_open", "severe_field_event",
            "orphan_part", "interface_without_joint_review", "gate_upcoming", "warranty_assumed", "part_revision_changed", "ppap_resubmission", "stale_evidence"}
# triggers agents declare whose detectors are not built yet (they wake through their other triggers until then)
PENDING_TRIGGERS = {"needs_changed", "gate_moved", "claims_changed", "hazard_without_warning", "po_received", "tool_kicked_off", "supplier_added",
                    "incoterm_missing", "high_ap_without_troubleshooting", "team_overloaded"}

def _plm(m):
    """A revision released in the CAD or PLM tool sends the elements that rest on the part back for review."""
    from .. import connectors as CN
    out = []
    for k, p in m.get("parts", {}).items():
        pl = p.get("plm") or {}
        if pl.get("rev_from") and not pl.get("reviewed"):
            imp = CN.impact(m, k)
            out.append(_ev("part_revision_changed", f"{k} rev {pl['rev_from']} → {pl.get('rev')} in {pl.get('source')}: review {len(imp)} dependent elements", [k, *imp], "set parts." + k + ".plm.reviewed when done", 1))
            if p.get("ppap"): out.append(_ev("ppap_resubmission", f"{k} changed revision after PPAP: re-submit or confirm the change does not affect PPAP elements", [k], "", 1))
    return out

def _evidence(m):
    from .. import evidence as E
    r = E.freshness(m); out = []
    for x in r["rows"]:
        if x["status"] == "stale": out.append(_ev("stale_evidence", f"{x['req']} verified on a superseded design: " + "; ".join(x["why"])[:220], [x["req"], *x["tests"], *x["parts"][:4]], "repeat the tests on the current build", 1))
    return out

DETECTORS = [_evidence, _plm, _engineering, _claims, _business, _quality_service, _people, _program]

def events(m) -> list[dict]:
    out = []
    for f in DETECTORS: out += _safe(f, m)
    return out

def _routes():
    r = {}
    for aid, a in O.agents().items():
        for t in a.get("triggers") or []: r.setdefault(t, []).append(aid)
    for t, ids in ROLE_ROUTES.items():
        for i in ids:
            if i not in r.setdefault(t, []): r[t].append(i)
    return r

def queue(m) -> list[dict]:
    R = _routes(); A = O.agents(); out = []
    for e in events(m):
        t = e["type"]
        if t.startswith("gap:"): who = [GAP_ROUTES.get(t[4:], "engineering/lead")]
        elif t.startswith("deliverable_missing:"): who = [t.split(":", 1)[1]]
        else: who = R.get(t) or ["program/lead"]
        for aid in who:
            tid = "TK-" + hashlib.sha1(f"{t}|{aid}|{','.join(sorted(map(str, e['elements'])))}".encode()).hexdigest()[:7]
            a = A.get(aid, {})
            out.append({"id": tid, "agent": aid, "function": a.get("function"), "agent_title": a.get("title", aid), **e,
                        "done": a.get("done") or "the event no longer appears in the model", "decides": a.get("decides", [])})
    return sorted(out, key=lambda x: (x["sev"], x["function"] or "", x["agent"]))

# ---------------------------------------------------------------------------------------------------------------------
# the check ladder

def _team_function(m):
    return O.team_function(m)

def _counts(rep):
    return {k: len(v) for k, v in rep.items() if isinstance(v, list)}

def verify(m: dict, patch, agent: str | None = None) -> dict:
    from ..store import Store
    from .. import derivation as DV
    agent = agent or (patch.author.split(":", 1)[1] if ":" in patch.author else None)
    A = O.agents(); a = A.get(agent) if agent else None; lines = []; decisions = []; checks = []
    # 1 scope
    if a:
        allowed = set(a["kinds"]) | ({"work_items", "notes", "handoffs"} if a.get("lead") else set())
        out_scope = sorted({o.kind for o in patch.ops if o.kind not in allowed})
        if out_scope: lines.append(f"scope: {agent} may write {', '.join(sorted(allowed))}; patch writes {', '.join(out_scope)}")
        tf = _team_function(m)
        for o in patch.ops:
            if o.op != "update": continue
            el = m.get(o.kind, {}).get(o.id) or {}
            owner = el.get("owner_team") or (el.get("team") if o.kind not in ("work_items",) else None)
            if owner and tf.get(owner) and tf[owner] != a["function"]:
                lines.append(f"scope: {o.kind}.{o.id} belongs to {owner} ({tf[owner]}); raise a handoff instead of editing it")
        checks.append("scope")
    # apply on a copy
    try: m2 = Store.apply_ops(None, m, patch.ops) if hasattr(Store, "apply_ops") else None
    except Exception as e: return {"verdict": "return", "lines": [f"apply: {e}"], "decisions": [], "checks": checks, "closed": [], "opened": []}
    # 2 schema
    err = lambda mm: {(i.where, i.msg) for i in S.validate(mm) if getattr(i, "severity", "error") == "error"}
    new_err = err(m2) - err(m)
    lines += [f"schema: {w}: {msg}" for w, msg in sorted(new_err)[:8]]; checks.append("schema")
    # 3 no coverage regression
    c1, c2 = _counts(D.coverage_report(m)), _counts(D.coverage_report(m2))
    for k, v in c2.items():
        # suspect links are the intended consequence of a substantive change: they open review tickets downstream, not a failure
        if v > c1.get(k, 0) and k not in getattr(D, "REVIEW_KEYS", ()) and k != "suspect_links": lines.append(f"coverage: {k} rose {c1.get(k, 0)} → {v}")
    checks.append("coverage")
    # 4 derivations
    f1 = {r["req"] for r in DV.check(m) if r["derived"] is not None and not r["ok"]}; f2 = {r["req"] for r in DV.check(m2) if r["derived"] is not None and not r["ok"]}
    for r in sorted(f2 - f1): lines.append(f"derivation: {r} now disagrees with its sources")
    checks.append("derivations")
    # 5 evidence for claimed statuses
    for e in _claims(m2):
        if e["type"] == "claim_unsupported":
            cid = e["elements"][0]
            if any(o.kind == "claims" and o.id == cid and (o.value or {}).get("status") in ("approved", "substantiated") for o in patch.ops):
                lines.append(f"evidence: claim {cid} marked {(next(o for o in patch.ops if o.id == cid).value or {}).get('status')} without a passing run: {e['title']}")
    for o in patch.ops:
        if o.kind == "capa" and (o.value or {}).get("status") == "closed":
            v = {**m.get("capa", {}).get(o.id, {}), **(o.value or {})}; t = v.get("verification") or v.get("verify_test")
            ok = t and any(r.get("test") == t and r.get("result") == "pass" for r in m2.get("test_runs", {}).values())
            if not ok: lines.append(f"evidence: capa {o.id} closed without a passing verification test")
    from .. import evidence as EV
    for o in patch.ops:
        if o.kind == "tests" and (o.value or {}).get("status") in ("passed", "verified"):
            ok, why = EV.test_is_current(m2, o.id)
            if not ok: lines.append(f"evidence: test {o.id} marked passed but its evidence predates the current design: {why}")
    checks.append("evidence")
    # 6 decisions reserved for people, routed by the operating model's decision rights and spend limits
    from .. import opmodel as OM
    om = OM.get(m); seat = seat_of(om, agent) if agent else None; routes = []
    for o in patch.ops:
        did = OM.decision_for_op(o)
        if not did: continue
        r = OM.route(m, did, OM.op_spend(m, o), seat, om)
        if seat and r["role"] == seat and r.get("why", "").startswith("spend"): continue      # within the seat's own delegated limit
        routes.append(r); decisions.append(f"{did} {r['name']}: {o.kind}.{o.id} → {r['title']} ({r['holder'] or 'vacant'}), {r['why']}, at the {r['forum'] or 'next forum'}")
    checks.append("decisions")
    q1 = {t["id"] for t in queue(m)}; q2 = {t["id"]: t for t in queue(m2)}
    verdict = "return" if lines else ("decision" if decisions else "accept")
    return {"verdict": verdict, "lines": lines, "decisions": decisions, "routes": routes, "checks": checks, "closed": sorted(q1 - set(q2)), "opened": sorted(set(q2) - q1)}

def seat_of(om, agent):
    return next((rid for rid, r in om["roles"].items() if agent in (r.get("agents") or [])), None)

# ---------------------------------------------------------------------------------------------------------------------
# running the floor

def _state_path(root): return os.path.join(root, ".sethread", "factory.json")

def load_state(root) -> dict:
    try: return json.load(open(_state_path(root)))
    except Exception: return {"runs": [], "seen": {}}

def snapshot(store, root: str | None = None) -> dict:
    """Current queue plus tickets closed since the last snapshot (closed = its event is gone from the model)."""
    m = store.load(); q = queue(m); st = load_state(root) if root else {"seen": {}}
    now = {t["id"]: {"title": t["title"], "agent": t["agent"], "function": t["function"]} for t in q}
    closed = [dict(v, id=k) for k, v in (st.get("seen") or {}).items() if k not in now]
    if root:
        os.makedirs(os.path.dirname(_state_path(root)), exist_ok=True)
        st["seen"] = now; st.setdefault("closed", []); st["closed"] = (st["closed"] + [dict(c, at=time.strftime("%Y-%m-%d %H:%M")) for c in closed])[-500:]
        json.dump(st, open(_state_path(root), "w"), indent=1)
    return {"queue": q, "closed_now": closed, "closed": (st.get("closed") or [])[-50:]}

def org_chart(m=None) -> list[dict]:
    from .. import opmodel as OM
    A = O.agents(); q = queue(m) if m is not None else []; om = OM.get(m) if m is not None else None
    boss = lambda a: (lambda r: {"seat": r, "title": om["roles"][r]["title"], "holder": om["roles"][r].get("holder", "")} if r else None)(seat_of(om, a)) if om else None
    n = {}
    for t in q: n[t["agent"]] = n.get(t["agent"], 0) + 1
    out = []
    for fid, f in O.FUNCTIONS.items():
        lead = A[f"{fid}/lead"]
        out.append({"id": fid, "name": f["name"], "lead": {"id": f"{fid}/lead", "title": lead["title"], "decides": lead["decides"], "tickets": n.get(f"{fid}/lead", 0), "reports_to": boss(f"{fid}/lead")},
                    "subs": [{"id": s, "title": A[s]["title"], "kinds": A[s]["kinds"], "triggers": A[s].get("triggers", []), "done": A[s].get("done", ""), "decides": A[s].get("decides", []),
                              "existing": A[s].get("existing", False), "tickets": n.get(s, 0), "reports_to": boss(s)} for s in lead["subs"]],
                    "tickets": sum(n.get(a, 0) for a in [f"{fid}/lead", *lead["subs"]])})
    return out

async def run_async(store, root: str, agents: list[str] | None = None, parallel: int = 4, max_tickets_per_agent: int = 5, retries: int = 1, on_event=None, **kw) -> dict:
    from .orchestrator import run_stage_async
    q = queue(store.load()); by = {}
    for t in q:
        if agents and t["agent"] not in agents: continue
        by.setdefault(t["agent"], []).append(t)
    sem = asyncio.Semaphore(parallel); results = []

    async def one(aid, tickets):
        async with sem:
            goal = goal_for(tickets, max_tickets_per_agent)
            for attempt in range(retries + 1):
                on_event and on_event("agent_start", aid)
                res = await run_stage_async(store, aid, goal, **kw)
                back = []
                for pid in res.patches_staged:
                    p = store.get_patch(pid); v = verify(store.load(), p, aid)
                    rec = {"agent": aid, "patch": pid, "rationale": p.rationale, **v}
                    if v["verdict"] == "accept": store.approve(pid, approver="factory checks")
                    elif v["verdict"] == "return": store.reject(pid); back.append(v)
                    results.append(rec); on_event and on_event("verdict", rec)
                if not back: break
                goal = "Your last patch was returned by the checks. Fix exactly these and propose again:\n" + "\n".join(l for b in back for l in b["lines"])
    await asyncio.gather(*(one(a, t) for a, t in by.items()))
    rep = report(store, root, results)
    st = load_state(root); st.setdefault("runs", []).append({"at": time.strftime("%Y-%m-%d %H:%M"), "agents": list(by), "results": results}); st["runs"] = st["runs"][-30:]
    json.dump(st, open(_state_path(root), "w"), indent=1)
    return rep

def goal_for(tickets, n: int = 6) -> str:
    return ("Close these tickets. A ticket closes only when the model no longer raises it; your patches are checked (scope, schema, coverage, "
            "derivations, evidence) before they apply, and decisions reserved for people wait for them:\n" +
            "\n".join(f"- {t['id']} [{t['type']}] {t['title']} · elements {', '.join(map(str, t['elements'])) or 'none'} · done when: {t['done']}" for t in tickets[:n]))

def run(store, root, **kw): return asyncio.run(run_async(store, root, **kw))

def report(store, root: str | None, results: list[dict]) -> dict:
    snap = snapshot(store, root); acc = [r for r in results if r["verdict"] == "accept"]; ret = [r for r in results if r["verdict"] == "return"]; dec = [r for r in results if r["verdict"] == "decision"]
    md = [f"# Factory evidence report · {time.strftime('%Y-%m-%d %H:%M')}", "",
          f"Tickets closed by the model: {len(snap['closed_now'])} · open: {len(snap['queue'])} · patches accepted {len(acc)}, returned {len(ret)}, waiting for a decision {len(dec)}", ""]
    if snap["closed_now"]: md += ["## Closed (the event no longer appears)"] + [f"- {c['id']} {c['title']} ({c['agent']})" for c in snap["closed_now"]] + [""]
    if dec: md += ["## Decisions for you"] + [f"- {r['agent']}: {'; '.join(r['decisions'])} (patch {r['patch']}: {r['rationale']})" for r in dec] + [""]
    if ret: md += ["## Returned to agents"] + [f"- {r['agent']} patch {r['patch']}: {' | '.join(r['lines'])}" for r in ret] + [""]
    if acc: md += ["## Accepted"] + [f"- {r['agent']} patch {r['patch']}: {r['rationale']} · closed {', '.join(r['closed']) or 'none yet'}" for r in acc] + [""]
    return {"markdown": "\n".join(md), "accepted": acc, "returned": ret, "decisions": dec, **snap}


# ---------------------------------------------------------------------------------------------------------------------
# what an agent is told before it works: its seat's plain-English rules and the lessons from its own returned patches

def lessons(root: str, agent: str, n: int = 5) -> list[str]:
    """The check failures this agent hit most often, ids stripped so the lesson generalises ('scope: may write ... patch writes requirements')."""
    from collections import Counter
    c = Counter()
    for run in load_state(root).get("runs", []):
        for r in run.get("results", []):
            if r.get("agent") == agent and r.get("verdict") == "return":
                for l in r.get("lines", []): c[re.sub(r"\b[A-Z]{1,5}-[A-Z0-9][\w.-]*", "<id>", l)] += 1
    return [f"{l} (returned {k}×)" for l, k in c.most_common(n)]

def guidance(m, root: str, agent: str) -> str:
    """The seat's plain-English rules, then what the seat has learned (people's review reasons first, then check failures)."""
    from .. import opmodel as OM
    from . import learning as L
    from . import oversight as OV
    om = OM.get(m); seat = seat_of(om, agent); r = om["roles"].get(seat or "", {})
    rules = [x for x in (r.get("rules") or []) if x.strip()]
    out = [OV.STYLE]
    if rules: out.append(f"Rules from {r.get('holder') or 'the seat holder'} ({r.get('title')}), follow them exactly:\n" + "\n".join(f"- {x}" for x in rules))
    if root:
        L.consolidate(root, m)
        les = L.for_seat(root, seat or f"agent:{agent}")
        if les: out.append("What this seat has learned; do not repeat these:\n" + "\n".join(f"- {l['text']} ({l['count']}×)" for l in les))
        elif lessons(root, agent): out.append("Your patches were returned before for these reasons; do not repeat them:\n" + "\n".join(f"- {x}" for x in lessons(root, agent)))
    return "\n\n".join(out)
