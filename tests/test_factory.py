from sethread.store import Store, Op, Patch
from sethread.agents import factory as F, org as O, roles as R

def _m(): return Store("examples/brewmaster").load()
def P(ops, agent): return Patch(ops=ops, author="agent:" + agent, rationale="test")

def test_every_agent_is_runnable_and_every_trigger_is_detected_or_pending():
    A = O.agents()
    assert all(a in R.ROLES for a in A)
    fns = {a["function"] for a in A.values()}
    assert {"marketing", "sales", "finance", "supply_chain", "quality", "service", "people", "legal", "program", "engineering", "manufacturing"} <= fns
    produced = F.DETECTED | {e["type"] for e in F.events(_m())}
    assert not [e for e in F.events(_m()) if e["type"] == "detector_error"]
    for a in A.values():
        for t in a.get("triggers") or []: assert t in produced or t in F.PENDING_TRIGGERS, t

def test_queue_routes_business_and_engineering_events():
    q = F.queue(_m()); who = {(t["type"], t["agent"]) for t in q}
    assert ("derivation_failed", "analysis") in who
    assert ("claim_requirement_failing", "marketing/claims") in who      # R-27 fails under R-26 under R-02, which CL-02 rests on
    assert ("capacity_short", "supply_chain/planning") in who and ("npv_negative", "finance/fpa") in who
    assert all(t["id"].startswith("TK-") for t in q)

def test_check_ladder_scope_decision_accept():
    m = _m()
    v = F.verify(m, P([Op("update", "requirements", "R-27", {"text": "x"})], "marketing/pricing"))
    assert v["verdict"] == "return" and any(l.startswith("scope:") for l in v["lines"])
    assert F.verify(m, P([Op("update", "claims", "CL-02", {"approved": "me"})], "marketing/claims"))["verdict"] == "decision"
    v = F.verify(m, P([Op("add", "notes", "NT-PR1", {"title": "Pricing", "body": "b", "kind": "pricing"})], "marketing/pricing"))
    assert v["verdict"] == "accept" and v["closed"]          # the pricing deliverable ticket closes

def test_heater_fix_closes_derivation_and_claim_tickets():
    m = _m(); r27 = m["requirements"]["R-27"]
    fix = P([Op("update", "requirements", "R-27", {"text": r27["text"].replace("1,400 W", "1,610 W"), "attr": "heater_power_W >= 1610"})], "requirements")
    v = F.verify(m, fix)
    q = {t["id"]: t for t in F.queue(m)}
    closed = {q[i]["type"] for i in v["closed"] if i in q}
    assert {"derivation_failed", "claim_requirement_failing"} <= closed, (v, closed)

def test_guidance_carries_seat_rules_and_lessons(tmp_path):
    import json, os
    from sethread import opmodel as OM
    m = _m(); om = OM.adopt(m, "heavyweight"); seat = F.seat_of(om, "marketing/pricing")
    om["roles"][seat]["rules"] = ["Never quote a price below $169 without the CFO."]; m["meta"]["operating_model"] = om
    os.makedirs(tmp_path / ".sethread")
    json.dump({"runs": [{"results": [{"agent": "marketing/pricing", "verdict": "return", "lines": ["scope: requirements.R-27 belongs to TM-SE (engineering); raise a handoff instead of editing it"]}] * 2}]},
              open(tmp_path / ".sethread" / "factory.json", "w"))
    g = F.guidance(m, str(tmp_path), "marketing/pricing")
    assert "$169" in g and "raise a handoff" in g and "<id>" in g and "2×" in g
