import os
from sethread import importers as IMP, derive as D
from sethread.store import Store, Op

EX = os.path.join(os.path.dirname(__file__), "..", "examples", "brewmaster")
H = ["ID", "Title", "Requirement", "Subsystem", "Parent", "Related", "Priority", "Status", "Verification", "Rationale", "Owner", "Notes"]

def sheets():
    req = {"name": "Requirements", "headers": ["Requirements (syseng-toolkit v1.0.0)"], "rows": [H,
        ["REQ-001", "Mass", "The drone shall carry a payload of 0.75 kg.", "System", "", "", "Must", "Accepted", "Test", "", "Ana", ""],
        ["REQ-002", "Arm", "Each arm shall be 300 mm ±1 mm long.", "Frame", "REQ-001", "REQ-001", "Must", "Draft", "Design", "", "Ben", ""]]}
    log = {"name": "Change Log", "headers": ["Date", "REQ ID", "What Changed", "Was", "Now", "Reason", "By"], "rows": [["2026-11-20", "REQ-001", "Requirement", "0.5 kg", "0.75 kg", "update", "Ana"]]}
    return [req, log]

def test_import_and_suspect_links():
    st = Store(EX); m = st.load(); sh = sheets()
    assert IMP.detect(sh)["requirements"] == 2
    ops, notes = IMP.syseng_toolkit(sh, m)
    m = st.apply_ops(m, [Op(**o) for o in ops])
    assert m["requirements"]["REQ-002"]["parent"] == "REQ-001" and m["requirements"]["REQ-002"]["verify"] == "inspection"
    assert m["requirements"]["REQ-001"]["rev"] == 2
    m = st.apply_ops(m, [Op(op="update", kind="requirements", id="REQ-001", value={"text": "The drone shall carry a payload of 1.0 kg."})])
    assert any(u == "REQ-001" and d == "REQ-002" for u, d, _ in D.suspect_links(m))
    m = st.apply_ops(m, [Op(op="update", kind="requirements", id="REQ-002", value={"reviewed": "2999-01-01"})])
    assert not any(d == "REQ-002" for _, d, _ in D.suspect_links(m))

def test_workbook_assessment():
    import openpyxl, io
    from sethread import sheet_assess as SA
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "DFMEA"; ws.append(["Blender DFMEA"])
    ws.append(["Item", "Potential Failure Mode", "Potential Effect(s)", "Severity", "Potential Cause(s)", "Occurrence", "Current Detection Controls", "Detection", "RPN"])
    ws.append(["Motor", "Overheats", "Burn smell", 8, "Blocked vent", 3, "Thermal test", 4, "=D3*F3*H3"])
    b = io.BytesIO(); wb.save(b); a = SA.assess(b.getvalue(), "w.xlsx")
    s = a["sheets"][0]; assert s["form"] == "dfmea" and s["formulas"] == 1
    assert {m["column"]: m["launch_field"] for m in s["mapped"]}["Current Detection Controls"] == "tests"

def test_derived_requirement_checked_against_source():
    from sethread import derivation as DV
    m = {"requirements": {"R-1": {"attr": "t_s <= 360"}, "R-2": {"attr": "flow >= 5.0", "derive": {"expr": "UC-1.v / (R-1 - 60)"}}},
         "use_cases": {"UC-1": {"params": {"v": 1500}}}}
    assert DV.check(m)[0]["ok"]                      # 1500 / 300 = 5.0
    m["requirements"]["R-1"]["attr"] = "t_s <= 300"     # parent tightened, child not updated
    r = DV.check(m)[0]; assert not r["ok"] and abs(r["derived"] - 6.25) < 1e-9


def test_model_save_is_atomic_for_concurrent_readers(tmp_path):
    import shutil, threading
    from sethread.store import Store
    shutil.copytree("examples/brewmaster", tmp_path / "bm"); st = Store(str(tmp_path / "bm")); m = st.load(); errors = []
    def reader():
        for _ in range(30):
            try: st.load()
            except Exception as e: errors.append(e)
    t = threading.Thread(target=reader); t.start()
    for i in range(15): m["meta"]["n"] = i; st.save(m)
    t.join(); assert not errors
