"""SysML v2 studio: parser against the OMG corpus, semantics with known answers, the Launch bridge, views and edits."""
import glob, math, os, pathlib, shutil, subprocess, sys
import pytest, yaml
from sethread.sysmlv2 import syntax as SX, semantics as S, bridge as B, views as V, edits as E

ROOT = pathlib.Path(__file__).resolve().parents[1]
CORPUS = ROOT / "tests" / "data" / "sysml_examples"
LIB = ROOT / "sethread" / "sysmlv2" / "library"
DX = ROOT / "examples" / "actuator-dyno"

def errors(ws_or_diags, sev="error"):
    d = ws_or_diags.diags if hasattr(ws_or_diags, "diags") else ws_or_diags
    return [x for x in d if x["severity"] == sev]

# ------------------------------------------------------------------ syntax

def test_every_official_example_parses():
    files = glob.glob(str(CORPUS / "**" / "*.sysml"), recursive=True)
    assert len(files) >= 90
    bad = {}
    for f in files:
        _, d = SX.parse(open(f, encoding="utf-8").read(), f)
        e = [x for x in d if x["severity"] != "info"]
        if e:
            bad[os.path.relpath(f, CORPUS)] = e[0]
    assert not bad, bad

def test_standard_library_parses():
    files = glob.glob(str(LIB / "**" / "*.sysml"), recursive=True)
    assert len(files) >= 55
    for f in files:
        _, d = SX.parse(open(f, encoding="utf-8").read(), f)
        assert not [x for x in d if x["severity"] == "error"], f

def test_syntax_errors_are_located_and_recovered():
    t = "package P {\n  part def A {\n    attribute x : Real = ;\n  }\n  part def B;\n}\n"
    root, d = SX.parse(t, "t.sysml")
    e = [x for x in d if x["severity"] == "error"]
    assert e and e[0]["line"] == 3
    assert [c.name for c in root.children[0].children if c.name] == ["A", "B"]     # parsing went on after the error

# ------------------------------------------------------------------ semantics

BASE = """package Demo {
    private import ISQ::*;
    private import SI::*;
    part def Vehicle {
        attribute mass : MassValue = 1200 [kg];
        part engine : Engine;
        port fuelIn : FuelPort;
    }
    part def Engine { port fuelIn : FuelPort; }
    port def FuelPort { in item fuel : Fuel; }
    item def Fuel;
    requirement def MassReq {
        subject v : Vehicle;
        attribute massLimit : MassValue = 1500 [kg];
        require constraint { v.mass <= massLimit }
    }
    part vehicle : Vehicle { :>> mass = 1400 [kg]; }
    requirement r1 : MassReq;
    satisfy r1 by vehicle;
}
"""

def ws(text):
    return S.analyse({"t.sysml": text})

def test_clean_model_and_requirement_met():
    w = ws(BASE)
    assert not errors(w) and not errors(w, "warning")
    assert [(r.req.name, r.by.name, r.status) for r in w.results] == [("r1", "vehicle", "met")]
    assert "1400 kg <= massLimit = 1500 kg" in w.results[0].detail

def test_redefinition_wins_and_violation_is_reported():
    w = ws(BASE.replace("mass = 1400 [kg]", "mass = 1.6 [t]"))
    assert w.results[0].status == "violated" and "1600 kg" in w.results[0].detail
    assert any(d["code"] == "requirement" and d["severity"] == "warning" for d in w.diags)

def test_unit_dimension_mismatch():
    w = ws(BASE.replace("= 1200 [kg]", "= 1200 [m]"))
    assert any("is a MassValue but its value is in m" in d["message"] for d in errors(w))
    w = ws(BASE.replace("require constraint { v.mass <= massLimit }", "require constraint { v.mass <= 3 [m] }"))
    assert w.results[0].status == "violated" and "cannot compare" in w.results[0].detail

def test_names_kinds_duplicates_redefinitions():
    assert any("unknown type 'Engin'" in d["message"] for d in errors(ws(BASE.replace("engine : Engine", "engine : Engin"))))
    assert any("cannot be typed by port def" in d["message"] for d in errors(ws(BASE.replace("part engine : Engine", "part engine : FuelPort"))))
    assert any("declared twice" in d["message"] for d in errors(ws(BASE.replace("item def Fuel;", "item def Fuel; item def Fuel;"))))
    w = ws(BASE.replace(":>> mass = 1400 [kg]", ":>> mas = 1400 [kg]"))
    assert any(d["code"] == "redefinition" for d in w.diags)

def test_port_direction_check():
    conn = BASE.replace("part vehicle : Vehicle {", "part def Tank { port fuelOut : FuelPort; }\n    part sys { part tank : Tank; part engine : Engine; connect tank.fuelOut to engine.fuelIn; }\n    part vehicle : Vehicle {")
    assert any(d["code"] == "ports" and "conjugate" in d["message"] for d in ws(conn).diags)
    fixed = conn.replace("port fuelOut : FuelPort;", "port fuelOut : ~FuelPort;")
    assert not any(d["code"] == "ports" for d in ws(fixed).diags)

def test_calc_two_inertia_mode_matches_closed_form():
    w = S.analyse({"s.sysml": (DX / "sysml" / "DX_500_ShaftLine.sysml").read_text()})
    assert not errors(w)
    k = 1 / (2 / 140000 + 1 / 600000 + 1 / 800000)
    f = math.sqrt(k * (1 / 0.18 + 1 / 0.109)) / (2 * math.pi)
    r = w.results[0]
    assert r.status == "violated" and f"{f:.6g}" in r.detail and "Hz" in r.detail

def test_library_resolution_and_official_vehicle_definitions():
    w = S.analyse({"v.sysml": (CORPUS / "Vehicle Example" / "VehicleDefinitions.sysml").read_text()})
    assert not errors(w), errors(w)[:3]

# ------------------------------------------------------------------ bridge

@pytest.fixture(scope="module")
def dx_model():
    return yaml.safe_load((DX / "model.yaml").read_text())

def test_export_is_valid_and_round_trips(dx_model):
    files = B.export(dx_model)
    w = S.analyse(files)
    assert not errors(w), errors(w)[:3]
    assert B.read(dx_model, files, w)["ops"] == []
    st = {r.req.short: r.status for r in w.results}
    assert st["R-05"] == "violated" and st["R-01"] == "met" and st["R-19"] == "met"   # measured 361 Hz; 612 Nm; GRR 7.9 %

def test_text_edits_become_patch_ops(dx_model):
    files = B.export(dx_model)
    f = next(k for k in files if k.endswith("_Structure.sysml"))
    files[f] = files[f].replace("= 80000 [N*m/rad]", "= 95000 [N*m/rad]")
    r = next(k for k in files if k.endswith("_Requirements.sysml"))
    files[r] = files[r].replace("cell.f_tors_hz >= 400", "cell.f_tors_hz >= 350")
    ops = B.read(dx_model, files)["ops"]
    assert {"op": "update", "kind": "quantities", "id": "Q-K-GEAR", "value": {"value": 95000}} in ops
    assert {"op": "update", "kind": "requirements", "id": "R-05", "value": {"attr": "f_tors_hz >= 350"}} in ops

# ------------------------------------------------------------------ views and edits

def test_views():
    w = ws(BASE)
    g = V.general(w)
    kinds = {(e["kind"], e["source"].split("::")[-1], e["target"].split("::")[-1]) for e in g["edges"]}
    assert ("composition", "Vehicle", "Engine") in kinds and ("satisfy", "vehicle", "r1") in kinds
    foc = V.general(w, focus="Demo::Engine")
    assert {n["name"] for n in foc["nodes"]} >= {"Engine", "Vehicle"}
    rq = V.requirements(w)
    assert any(n.get("status") == "met" for n in rq["nodes"])
    dx = S.analyse(B.export(yaml.safe_load((DX / "model.yaml").read_text())))
    cand = V.candidates(dx)
    ic = V.interconnection(dx, cand["interconnection"][0]["id"])
    assert len(ic["edges"]) >= 10 and sum(len(c["ports"]) for c in ic["root"]["children"]) >= 20
    sm = V.state_machine(dx, cand["state"][0]["id"])
    assert len([e for e in sm["edges"] if e["kind"] == "transition"]) >= 5

def test_rename_updates_every_reference():
    w = ws(BASE)
    out = E.rename(w, "Demo::Vehicle::mass", "weight")["t.sysml"]
    assert "attribute weight : MassValue" in out and "v.weight <= massLimit" in out and ":>> weight = 1400" in out
    w2 = ws(out)
    assert not errors(w2) and w2.results[0].status == "met"

def test_add_set_value_delete_connect():
    w = ws(BASE)
    out = E.add(w, "Demo::Engine", "attribute power : PowerValue = 90 [kW];")["t.sysml"]
    assert not errors(ws(out))
    out = E.add(ws(out), "Demo::Fuel", "attribute density = 750 [kg/m^3];")["t.sysml"]     # a ';' def gets a body
    assert "item def Fuel {" in out and not errors(ws(out))
    out = E.set_value(ws(BASE), "Demo::vehicle::mass", "1700 [kg]")["t.sysml"]
    assert ws(out).results[0].status == "violated"
    out = E.delete(ws(BASE), "Demo::Engine")["t.sysml"]
    assert any("unknown type 'Engine'" in d["message"] for d in errors(ws(out)))
    out = E.connect(ws(BASE), "Demo::Vehicle", "fuelIn", "engine.fuelIn")["t.sysml"]
    assert "connect fuelIn to engine.fuelIn;" in out and not errors(ws(out))

# ------------------------------------------------------------------ API and CLI

def test_api(tmp_path):
    from fastapi.testclient import TestClient
    from sethread.web.server import create_app
    os.environ.pop("SETHREAD_INVITE", None)
    shutil.copytree(DX, tmp_path / "dx", ignore=shutil.ignore_patterns(".sethread", "out", "sysml"))
    c = TestClient(create_app(None, None, str(tmp_path))); c.post("/api/login", json={"email": "t@x.io"})
    assert c.get("/api/p/dx/sysml").json()["files"] == []
    assert len(c.post("/api/p/dx/sysml/generate", json={}).json()["written"]) == 4
    a = c.post("/api/p/dx/sysml/analyze", json={}).json()
    assert a["summary"]["diagnostics"]["error"] == 0 and a["summary"]["requirements"]["violated"] >= 1
    assert a["launch"]["R-01"]["findings"]          # Launch's correctness findings ride along on the element
    name = next(f["name"] for f in c.get("/api/p/dx/sysml").json()["files"] if f["name"].endswith("_Structure.sysml"))
    text = c.get(f"/api/p/dx/sysml/file?name={name}").json()["text"]
    broken = text.replace(": Load_motor", ": Load_motr", 1)
    a2 = c.post("/api/p/dx/sysml/analyze", json={"files": {name: broken}}).json()
    assert any("Load_motr" in d["message"] for d in a2["diagnostics"] if d["severity"] == "error")
    v = c.post("/api/p/dx/sysml/view", json={"view": "interconnection", "root": a["candidates"]["interconnection"][0]["id"]}).json()
    assert v["edges"]
    e = c.post("/api/p/dx/sysml/edit", json={"op": "set_value", "args": {"id": next(x["id"] for x in a["requirements"] if x["short"] == "R-05").replace("r_05", "r_05"), "value": ""}})
    assert e.status_code in (200, 400)
    edited = text.replace("= 80000 [N*m/rad]", "= 95000 [N*m/rad]")
    c.put("/api/p/dx/sysml/file", json={"name": name, "text": edited})
    s = c.post("/api/p/dx/sysml/sync", json={}).json()
    assert any(o["id"] == "Q-K-GEAR" for o in s["ops"]) and s["errors"] == 0
    r = c.post("/api/p/dx/sysml/sync", json={"apply": True}).json()
    assert r["applied"]
    assert c.post("/api/p/dx/sysml/sync", json={}).json()["ops"] == []

def test_cli(tmp_path):
    shutil.copytree(DX, tmp_path / "dx", ignore=shutil.ignore_patterns(".sethread", "out", "sysml"))
    r = subprocess.run([sys.executable, "-m", "sethread.cli", "sysml", str(tmp_path / "dx"), "--generate"], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0 and "0 errors" in r.stdout, r.stdout[-2000:] + r.stderr[-2000:]

# ------------------------------------------------------------------ the other standard views

def test_sequence_view():
    dx = S.analyse(B.export(yaml.safe_load((DX / "model.yaml").read_text())))
    c = V.candidates(dx)["sequence"]
    assert c and c[0]["messages"] >= 5
    sq = V.sequence(dx, c[0]["id"])
    assert len(sq["lifelines"]) >= 4 and [m["from"] for m in sq["messages"]][1:] == [m["to"] for m in sq["messages"]][:-1]   # each step hands over
    off = S.analyse({"v.sysml": (CORPUS / "Vehicle Example" / "SysML v2 Spec Annex A SimpleVehicleModel.sysml").read_text()})
    assert V.candidates(off)["sequence"]

def test_grid_views():
    dx = S.analyse(B.export(yaml.safe_load((DX / "model.yaml").read_text())))
    sat = V.grid(dx, "satisfy")
    assert sum(1 for v in sat["cells"].values() if v.get("status") == "violated") == 3
    assert V.grid(dx, "verify")["cells"] and V.grid(dx, "allocation")["cells"]
    n2 = V.grid(dx, "n2")
    assert len(n2["rows"]) == len(n2["cols"]) >= 20 and n2["cells"]
    att = V.grid(dx, "attributes")
    assert any("kg*m^2" in v["text"] for v in att["cells"].values())

def test_browser_view():
    tree = V.browser(ws(BASE))
    top = tree[0]["children"][0]
    assert top["kind"] == "package" and any(c["name"] == "vehicle" and c["type"] == "Vehicle" for c in top["children"])
    r1 = next(c for c in top["children"] if c["name"] == "r1")
    assert r1["status"] == "met"

def test_geometry_official_quadcopter():
    w = S.analyse({"q.sysml": (CORPUS / "Geometry Examples" / "SimpleQuadcopter.sysml").read_text()})
    g = V.geometry(w, V.candidates(w)["geometry"][0]["id"])
    prop = next(s for s in g["solids"] if s["name"] == "propeller")
    assert prop["shape"] == "cylinder" and prop["dims"] == {"radius": pytest.approx(0.08), "height": pytest.approx(0.006)}
    assert prop["frames"][-1]["t"] == pytest.approx([0.175, 0.0, 0.031])

def test_geometry_dx_and_sync_ignores_envelopes():
    text = (DX / "sysml" / "DX_500_Geometry.sysml").read_text()
    w = S.analyse({"g.sysml": text})
    assert not errors(w) and not errors(w, "warning")
    g = V.geometry(w, "DX_500_Geometry::cell")
    shaft = next(s for s in g["solids"] if s["name"] == "shaft")
    assert shaft["dims"]["radius"] == pytest.approx(0.03) and shaft["frames"][-1]["r"][0]["deg"] == 90
    m = yaml.safe_load((DX / "model.yaml").read_text())
    files = B.export(m); files["g.sysml"] = text
    assert B.read(m, files)["ops"] == []            # envelopes of existing parts never rename or re-parent them

def test_views_api(tmp_path):
    from fastapi.testclient import TestClient
    from sethread.web.server import create_app
    os.environ.pop("SETHREAD_INVITE", None)
    shutil.copytree(DX, tmp_path / "dx", ignore=shutil.ignore_patterns(".sethread", "out"))
    c = TestClient(create_app(None, None, str(tmp_path))); c.post("/api/login", json={"email": "t@x.io"})
    a = c.post("/api/p/dx/sysml/analyze", json={}).json()
    for v, extra in (("sequence", {"root": a["candidates"]["sequence"][0]["id"]}), ("geometry", {"root": a["candidates"]["geometry"][0]["id"]}),
                     ("grid", {"kind": "n2"}), ("browser", {})):
        r = c.post("/api/p/dx/sysml/view", json={"view": v, **extra})
        assert r.status_code == 200, (v, r.text)
    assert len(c.post("/api/p/dx/sysml/view", json={"view": "geometry", "root": "DX_500_Geometry::cell"}).json()["solids"]) == 18
