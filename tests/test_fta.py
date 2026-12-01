from sethread import fta as FT

def tree():
    return {"name": "t", "top": "T", "events": {
        "T": {"type": "top", "gate": "OR", "children": ["G1", "C"]},
        "G1": {"type": "intermediate", "gate": "AND", "children": ["A", "B"]},
        "A": {"type": "basic", "q": 1e-2}, "B": {"type": "basic", "lambda_fit": 1000, "hours": 1000}, "C": {"type": "basic", "q": 1e-5}}}

def test_cut_sets_and_probability():
    a = FT.analyse(tree())
    assert sorted(map(tuple, (c for c, _ in a["cut_sets"]))) == [("A", "B"), ("C",)]
    assert abs(a["top_rare"] - (1e-2 * 1e-3 + 1e-5)) < 1e-12 and a["spof"] == ["C"]

def test_vote_absorption_and_ccf():
    t = {"name": "v", "top": "T", "events": {"T": {"type": "top", "gate": "AND", "children": ["G1", "G2"]},
         "G1": {"type": "intermediate", "gate": "OR", "children": ["A", "X"]}, "G2": {"type": "intermediate", "gate": "OR", "children": ["B", "X"]},
         "A": {"type": "basic", "q": .1}, "B": {"type": "basic", "q": .1}, "X": {"type": "basic", "q": .01}}}
    a = FT.analyse(t)
    assert ["X"] in [c for c, _ in a["cut_sets"]] and a["ccf"] == [("T", ["X"])]
    v = {"name": "k", "top": "T", "events": {"T": {"type": "top", "gate": "VOTE", "k": 2, "children": ["A", "B", "C"]}, **{x: {"type": "basic", "q": .1} for x in "ABC"}}}
    assert len(FT.analyse(v)["cut_sets"]) == 3 and "<svg" in FT.svg(v)

def test_validation():
    t = tree(); t["events"]["G1"]["children"].append("Z")
    assert any("Z" in e for e in FT.validate(t))

def test_every_form_names_its_standard():
    from sethread.forms import FORMS
    from sethread.standards import S
    missing = [f for f in FORMS if f not in S]
    assert not missing, missing


def test_business_case_traces_to_model():
    from sethread.store import Store
    from sethread import bizcase as BC, bizops as BO, forms as F
    m = Store("examples/brewmaster").load()
    r = BC.compute(m)
    assert r["unit"]["cogs"]["BOM (material)"] > 0 and r["investment"] > 0
    m["parts"][next(p for p, v in m["parts"].items() if (v.get("attrs") or {}).get("cost_usd"))]["attrs"]["cost_usd"] += 10
    assert BC.compute(m)["npv"] < r["npv"]          # an engineering cost change moves NPV
    s = BO.sop(m); assert s["years"] and s["line"]
    for n in ("unit_economics", "business_case", "business_sensitivity", "sop_capacity", "org_design", "business_functions"):
        g, h, w, rows = F.FORMS[n][2](m); assert rows


def test_tool_classification_follows_iso26262_table3():
    from sethread import toolqual as TQ
    rows = {r["agent"]: r for r in TQ.classify(None)}
    assert rows["marketing/pricing"]["TCL_auto"] == 1                      # writes nothing safety-relevant: TI1
    assert rows["risk"]["TI"] == 2 and rows["risk"]["TCL_auto"] == 3 and rows["risk"]["TCL_approval"] == 2   # under-rated severity is not detected by checks
    for r in rows.values(): assert r["TCL_auto"] >= r["TCL_approval"]
