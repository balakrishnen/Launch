from sethread.store import Store, Op, Patch
from sethread import opmodel as OM, forms as F
from sethread.agents import factory as FAC, org as O

def _m(): return Store("examples/brewmaster").load()

def test_every_template_builds_a_complete_model():
    m = _m()
    for tid in OM.TEMPLATES:
        om = OM.adopt(m, tid)
        assert set(om["decisions"]) == set(OM.DECISIONS)
        assert all(OM.route(m, d, om=om)["role"] in om["roles"] for d in OM.DECISIONS), tid
        seated = [a for r in om["roles"].values() for a in r["agents"]]
        assert sorted(seated) == sorted(set(seated)) and set(seated) == set(O.agents()), tid   # every agent sits in exactly one seat

def test_spend_limits_route_purchase_orders():
    m = _m(); om = OM.adopt(m, "heavyweight")
    assert OM.route(m, "D-PO", 5000, "lead:TM-PROC", om)["role"] == "lead:TM-PROC"
    assert OM.route(m, "D-PO", 120000, "lead:TM-PROC", om)["role"] == "head:program"
    assert OM.route(m, "D-PO", 2e6, "lead:TM-PROC", om)["role"] == "ceo"
    assert OM.route(m, "D-PO", 120000, "lead:TM-PROC", OM.adopt(m, "functional"))["role"] == "head:finance"

def test_dynamics_measure_history_and_find_bottlenecks():
    m = _m(); d = OM.dynamics(m, OM.adopt(m, "heavyweight"))
    eco = next(r for r in d["rows"] if r["decision"] == "D-ECO")
    assert eco["measured_n"] == 5 and eco["measured_days"] > 0
    assert any("bottleneck" in f for f in d["findings"])           # the heavyweight PM carries most decisions
    f = OM.fit(m); assert f[0]["score"] >= f[-1]["score"] and f[0]["template"] in OM.TEMPLATES
    days = {x["template"]: x["mean_decision_days"] for x in f}
    assert days["functional"] > days["heavyweight"] > days["autonomous"]      # Wheelwright & Clark: authority closer to the work decides faster

def test_factory_decisions_name_the_person():
    m = _m()
    v = FAC.verify(m, Patch(ops=[Op("update", "claims", "CL-02", {"approved": "x"})], author="agent:marketing/claims", rationale="t"))
    assert v["verdict"] == "decision" and "Daniel Frost" in v["decisions"][0]

def test_forms_render():
    m = _m()
    for n in ("operating_model", "decision_rights", "cadence", "decision_dynamics", "teaming_fit"):
        g, h, w, rows = F.FORMS[n][2](m); assert rows
    assert OM.svg(OM.get(m)).startswith("<svg")

def test_one_org_taxonomy_and_holders_come_from_teams():
    from sethread import schema as S
    m = _m()
    for dept, foci in S.DEPARTMENTS.items():                 # every team focus lands in a function of the schema's department
        for f in foci: assert O.FUNCTION_DEPARTMENT[O.function_of_focus(f)] == dept, (f, dept)
    m["teams"]["TM-SC"]["lead"] = "New Person"; m["meta"]["operating_model"] = OM.adopt(_m(), "heavyweight")
    assert OM.get(m)["roles"]["head:supply_chain"]["holder"] == "New Person"   # no second copy of who leads a team

def test_integration_catalog_is_categorised():
    from sethread import org as G
    for t in G.TOOLS:
        if t["kind"] == "integration": assert t.get("category") in G.INTEGRATION_CATEGORIES and t.get("via") in ("standard", "mcp", "native", "copilot", "builtin", "import"), t["id"]
    cov = {c["category"]: c["status"] for c in G.integration_coverage()}
    assert cov["Requirements Management"] == "covered" and cov["PDM + PLM"] == "covered" and cov["Enterprise Resource Planning (ERP)"] == "planned" and cov["Space"] == "not covered"
