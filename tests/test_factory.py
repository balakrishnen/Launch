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

def test_seat_learns_from_reviews_and_checks_and_promotes_to_rules(tmp_path):
    import json, os
    from sethread.store import Patch, Op
    from sethread.agents import learning as L
    m = _m(); root = str(tmp_path); os.makedirs(tmp_path / ".sethread")
    json.dump({"runs": [{"at": "2026-12-15 10:00", "results": [{"agent": "procurement", "patch": "p1", "verdict": "return", "lines": ["scope: requirements.R-27 belongs to TM-SE"]}]}]}, open(tmp_path / ".sethread" / "factory.json", "w"))
    p = Patch(ops=[Op("add", "purchase_orders", "PO-9", {})], author="agent:procurement", rationale="buy")
    L.record_feedback(root, p, "Grace Liu", "rejected", "Never split a PO to stay under an approval limit")
    L.record_feedback(root, Patch(ops=[], author="user:bala", rationale="x"), "Grace Liu", "rejected", "ignored: not an agent")
    cur = L.consolidate(root, m, force=True)
    seat = F.seat_of(__import__("sethread.opmodel", fromlist=["x"]).get(m), "procurement")
    ls = L.for_seat(root, seat)
    assert ls[0]["kind"] == "human" and "split a PO" in ls[0]["text"] and any("<id>" in l["text"] for l in ls)
    assert "split a PO" in F.guidance(m, root, "procurement")
    L.set_status(root, seat, ls[0]["id"], "dismissed")
    assert "split a PO" not in F.guidance(m, root, "procurement")

def test_stale_evidence_is_flagged_and_blocks_a_pass():
    from sethread.store import Patch, Op
    from sethread import evidence as E
    m = _m(); r = {x["req"]: x for x in E.freshness(m)["rows"]}
    assert r["R-04"]["status"] == "stale" and "ECO-004" in r["R-04"]["why"][0]
    assert any(t["type"] == "stale_evidence" and t["agent"] == "verification" for t in F.queue(m))
    v = F.verify(m, Patch(ops=[Op("update", "tests", "TST-05", {"status": "passed"})], author="agent:verification", rationale="t"))
    assert v["verdict"] == "return" and any("predates the current design" in l for l in v["lines"])
    m["test_runs"]["RUN-NEW"] = {"test": "TST-05", "date": "2026-12-01", "result": "pass", "metrics": {}, "rev": "PVT"}
    assert {x["req"]: x for x in E.freshness(m)["rows"]}["R-04"]["status"] == "current"

def test_oversight_flags_jargon_unsourced_rules_and_isolation(tmp_path):
    import shutil
    from sethread.store import Store, Patch, Op
    from sethread.agents import oversight as OV
    shutil.copytree("examples/brewmaster", tmp_path / "bm"); st = Store(str(tmp_path / "bm"))
    for a in ("procurement", "supply_chain/planning"):
        for i in range(3):
            p = Patch(ops=[Op("add", "work_items", f"WI-X{a[:3]}{i}", {"title": "Run the QUALGATE sweep on PO_staging per FlowLock", "owner": "Grace Liu", "status": "open"})],
                      author=f"agent:{a}", rationale="Not allowed to release without a QUALGATE pass"); st.stage(p)
    r = OV.review(st.load(), st)
    assert any(j["term"] == "QUALGATE" and len(j["agents"]) == 2 for j in r["jargon"])
    assert any("no source" in f["issue"] for f in r["flagged"]) and "procurement" in r["isolated"]
    assert "plain words" in F.guidance(_m(), "", "procurement")
