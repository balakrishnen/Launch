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


def test_monte_carlo_requirements_scenarios_business():
    from sethread.store import Store
    from sethread import montecarlo as MC, forms as F
    m = Store("examples/brewmaster").load()
    r = MC.requirements(m, 2000); rows = {(x["req"], x["mode"]): x for x in r["rows"]}
    assert not r["errors"] and ("R-02", "predict") in rows and ("R-08", "predict") in rows
    assert rows[("R-08", "predict")]["p_met"] > 0.95 and rows[("R-02", "predict")]["p_met"] < 0.5
    assert abs(sum(rows[("R-02", "predict")]["shares"].values()) - 1) < 1e-6
    assert MC.requirements(m, 2000)["rows"][0]["p_met"] == r["rows"][0]["p_met"]          # seeded: reproducible
    sc = {s["name"]: s for s in MC.scenarios(m, 1500, 50)["scenarios"]}
    assert sc["Option 1: 10 cups = 1.25 L"]["reqs"]["R-02·predict"]["p_met"] > sc["Baseline"]["reqs"]["R-02·predict"]["p_met"]
    assert sc["Low mains 108 V"]["reqs"]["R-02·predict"]["mean"] > sc["Baseline"]["reqs"]["R-02·predict"]["mean"]
    b = MC.business(m, 100); assert 0 <= b["npv_forward"]["p_positive"] <= 1
    for n in ("monte_carlo", "monte_carlo_scenarios", "monte_carlo_business"): assert F.FORMS[n][2](m)[3]


def test_calibration_recovers_parameter_and_flags_unidentifiable():
    from sethread.store import Store
    from sethread import calibrate as CB, forms as F
    m = Store("examples/brewmaster").load()
    r = CB.calibrate(m, "R-02")
    assert r["identifiable"] == 1 and r["verdict"] and r["after"]["rms"] < r["before"]["rms"] / 5   # one combination, fit fixed
    v = CB.calibrate(m, "R-02", free=["UC-01.volume_ml"])["params"][0]
    assert 1200 < v["map"] < 1350 and v["shift_sd"] < -5                                                  # 1.5 L assumption contradicted
    # synthetic truth: runs at different mains voltages make heater power identifiable
    import copy
    mm = copy.deepcopy(m); mm["test_runs"] = {}
    for i, v_ in enumerate([108, 114, 120, 126, 132] * 3):
        cond = {"UC-01.mains_v": v_, "UC-01.inlet_temp_c": 22}
        t = CB._predict(mm, mm["requirements"]["R-02"]["predict"]["expr"], {"P-TB.power_W": 1330.0, "UC-01.volume_ml": 1500, "UC-01.heater_eff": 0.95, "UC-01.heat_up_s": 55}, cond)
        mm["test_runs"][f"RUN-{i}"] = {"test": "TST-02", "result": "pass", "metrics": {"brew_time_s": t}, "conditions": cond}
    c = CB.calibrate(mm, "R-02", free=["P-TB.power_W", "UC-01.heat_up_s"], sigma_meas=1.0)
    assert c["identifiable"] == 2 and abs(c["params"][0]["map"] - 1330) < 15
    assert F.FORMS["calibration"][2](m)[3]
