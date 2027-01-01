"""Modelica library catalog, dependency planning, uses() handling, licences, browsing (omc) and, with
LAUNCH_NET_TESTS=1, a real install from GitHub."""
import os, json, pytest

from sethread import molibs as L, modelica as M


@pytest.fixture(autouse=True)
def libdir(tmp_path, monkeypatch):
    monkeypatch.setenv("LAUNCH_MODELICA_USER_LIBS", str(tmp_path / "libs"))
    return tmp_path / "libs"


def test_catalog_pins_commits_and_dependencies():
    c = L.catalog()
    assert len(c) > 150
    tfs = c["ThermofluidStream"]
    r = L.release("ThermofluidStream", "1.4.1")
    assert len(r["sha"]) == 40 and r["path"] == "ThermofluidStream" and r["uses"]["Modelica"] == "4.1.0"
    assert tfs["domain"] == "Thermal and fluid" and tfs["description"]
    assert L.release("Modelica", "4.1.0")["version"].startswith("4.1.0")
    with pytest.raises(KeyError):
        L.release("NoSuchLibrary")


@pytest.mark.skipif(not M.find_omc(), reason="OpenModelica not installed")
def test_plan_installs_only_what_is_missing():
    # MSL 4.0.0 is installed next to omc: OpenHydraulics 2.0.0 needs nothing else
    assert [p["name"] for p in L.plan("OpenHydraulics", "2.0.0")] == ["OpenHydraulics"]
    # ThermofluidStream 1.4.1 needs MSL 4.1.0 and its Complex and ModelicaServices
    names = [p["name"] for p in L.plan("ThermofluidStream", "1.4.1")]
    assert names[-1] == "ThermofluidStream" and {"Modelica", "Complex", "ModelicaServices"} <= set(names)


def test_uses_annotation_round_trip():
    txt = "model X\n  Real y;\nequation\n  y = 1;\nend X;\n"
    t2 = L.set_uses(txt, "PlanarMechanics", "1.7.0")
    assert L.uses_of(t2) == {"PlanarMechanics": "1.7.0"}
    t3 = L.set_uses(t2, "Modelica", "4.0.0")
    assert L.uses_of(t3) == {"Modelica": "4.0.0", "PlanarMechanics": "1.7.0"}
    t4 = L.set_uses(t3, "PlanarMechanics", "1.6.0")
    assert L.uses_of(t4)["PlanarMechanics"] == "1.6.0" and t4.count("uses(") == 1
    lines = L.load_lines(t4, "4.0.0")
    assert lines.index("loadModel(Modelica") < lines.index("loadModel(PlanarMechanics")
    assert L.missing(t4) == [("PlanarMechanics", "1.6.0")]


def test_licence_detection(tmp_path):
    d = tmp_path / "repo"; (d / "Lib").mkdir(parents=True)
    (d / "Lib" / "package.mo").write_text("package Lib end Lib;")
    (d / "LICENSE").write_text("BSD 3-Clause License\nRedistribution and use in source and binary forms, with or without modification... Neither the name of the copyright holder")
    assert L.detect_license(str(d), str(d / "Lib"))["license"] == "BSD-3-Clause"
    (d / "LICENSE").write_text("GNU GENERAL PUBLIC LICENSE Version 3")
    r = L.detect_license(str(d), str(d / "Lib"))
    assert r["license"] == "GPL" and "counsel" in r["license_note"]
    (d / "LICENSE").unlink()
    assert L.detect_license(str(d), str(d / "Lib"))["license"] is None


@pytest.mark.skipif(not M.find_omc(), reason="OpenModelica not installed")
def test_missing_library_is_reported_before_building(tmp_path):
    txt = "model X\n  Real y = 1;\n  annotation(uses(PlanarMechanics(version=\"1.7.0\")));\nend X;\n"
    exe, log = M._build("X", txt, str(tmp_path), "", "y", {})
    assert exe is None and "launch modelica --install PlanarMechanics@1.7.0" in log


@pytest.mark.skipif(not M.find_omc(), reason="OpenModelica not installed")
def test_browse_msl_package_has_icons_and_connectors():
    r = L.browse("Modelica", None, "Modelica.Mechanics.Rotational.Components")
    it = {i["name"]: i for i in r["items"]}
    assert it["Inertia"]["icon"] and [p["name"] for p in it["Inertia"]["ports"]] == ["flange_a", "flange_b"]
    assert "Modelica.Mechanics.Rotational.Components.Inertia" in L.classes("Modelica")


@pytest.mark.skipif(os.environ.get("LAUNCH_NET_TESTS") != "1" or not M.find_omc(), reason="network test (LAUNCH_NET_TESTS=1)")
def test_install_from_github_and_use():
    done = L.install("PlanarMechanics", "1.7.0")
    names = [d["name"] for d in done]
    assert "PlanarMechanics" in names
    pm = next(d for d in done if d["name"] == "PlanarMechanics")
    assert pm["license"] == "BSD-3-Clause" and len(pm["sha"]) == 40
    assert L.find_installed("PlanarMechanics", "1.7.0")
    assert L.install("PlanarMechanics", "1.7.0") == []          # already there
    assert L.browse("PlanarMechanics", None, "PlanarMechanics.Parts")["items"]
    assert L.uninstall("PlanarMechanics", "1.7.0") and not L.find_installed("PlanarMechanics", "1.7.0")
