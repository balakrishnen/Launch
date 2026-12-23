import json, os, re
from sethread.store import Store
from sethread import connectors as C

FX = os.path.join(os.path.dirname(C.__file__), "library", "connector_samples")
def _m(): return Store("examples/brewmaster").load()

def onshape_transport(method, url, headers, body):
    assert headers["Authorization"].startswith("Basic ") and "/assemblies/d/d0c1/v/v9/e/e1/bom" in url
    return json.load(open(os.path.join(FX, "onshape_bom.json")))

def arena_transport():
    A = json.load(open(os.path.join(FX, "arena.json"))); seen = []
    def t(method, url, headers, body):
        seen.append(url)
        if url.endswith("/login"): assert body["workspaceId"] == 898989; return A["login"]
        if url.endswith("/logout"): return {}
        assert headers["arena_session_id"] == "S3SS10N"
        if "/items?number=" in url: return {"count": 1, "results": [A["items"]["TOP"]]}
        m = re.search(r"/items/([^/?]+)/bom", url)
        if m: return {"count": 1, "results": A["bom"].get(m.group(1), [])}
        m = re.search(r"/items/([^/?]+)$", url)
        if m: return A["items"][m.group(1)]
        if "/changes?" in url: return {"results": A["changes"]}
        m = re.search(r"/changes/([^/]+)/items", url)
        if m: return {"results": A["change_items"][m.group(1)]}
        raise AssertionError(url)
    return t

ONS = {"access_key": "k", "secret_key": "s", "document_id": "d0c1", "workspace_or_version": "v/v9", "element_id": "e1"}
ARE = {"email": "sync@brewmaster.example", "password": "x", "workspace_id": "898989", "top_item_number": "BM1-0001"}

def test_onshape_plan_matches_adds_skips_and_conflicts():
    out = C.sync(_m(), "onshape", ONS, transport=onshape_transport)
    rows = {r["ref"]: r for r in out["rows"]}
    assert rows["BM1-1050"]["action"] == "skipped"                         # in progress: released_only
    assert rows["BM1-1040"]["action"] == "add"                             # new part (feet), qty 4
    assert rows["BM1-1030"]["part"] == "P-TB" and "rev B → C" in rows["BM1-1030"]["why"]
    assert rows["BM1-1060"]["action"] == "conflict" and "material" in rows["BM1-1060"]["why"]   # Launch says borosilicate
    feet = next(o for o in out["patch"].ops if o.op == "add" and o.value["plm"]["number"] == "BM1-1040")
    assert feet.value["attrs"]["qty"] == 4 and feet.value["parent"] == "P-BM1"
    new, issues = Store("examples/brewmaster").check_patch(_m(), out["patch"])
    assert not [i for i in issues if i.level == "error"], issues

def test_onshape_second_sync_is_idempotent():
    st = Store("examples/brewmaster"); m = st.load()
    m2 = st.apply_ops(m, C.sync(m, "onshape", ONS, transport=onshape_transport)["patch"].ops)
    again = C.sync(m2, "onshape", ONS, transport=onshape_transport)
    assert again["counts"]["add"] == 0 and again["counts"]["update"] == 0

def test_arena_walks_bom_and_maps_changes():
    out = C.sync(_m(), "arena", ARE, transport=arena_transport())
    rows = {r["ref"]: r for r in out["rows"]}
    assert rows["BM1-2000"]["part"] == "P-MAIN" and "rev C → D" in rows["BM1-2000"]["why"] and "review:" in rows["BM1-2000"]["why"]
    assert rows["BM1-2040"]["action"] == "skipped"                         # In Design
    assert rows["BM1-2030"]["action"] == "add"
    eco = next(o for o in out["patch"].ops if o.kind == "change_orders" and o.value.get("plm", {}).get("number") == "ECO-0042")
    assert eco.value["status"] == "released" and eco.value["affected"] == ["P-MAIN"]


def test_demo_mode_replays_samples_without_credentials():
    out = C.sync(_m(), "arena", {"url": "demo:"})
    assert out["counts"]["add"] >= 1 and out["patch"]


def test_revision_change_raises_review_tickets_until_cleared():
    from sethread.agents import factory as F
    st = Store("examples/brewmaster"); m = st.load()
    m2 = st.apply_ops(m, C.sync(m, "onshape", ONS, transport=onshape_transport)["patch"].ops)
    q = [t for t in F.queue(m2) if t["type"] in ("part_revision_changed", "ppap_resubmission")]
    assert any(t["agent"] == "verification" and "P-TB" in t["elements"] for t in q) and any(t["agent"] == "supplier_quality" for t in q)
    m2["parts"]["P-TB"]["plm"]["reviewed"] = True
    assert not any("P-TB" == t["elements"][0] for t in F.queue(m2) if t["type"] == "part_revision_changed")

def test_kelvin_demo_maps_bom_by_mpn_and_drc_to_findings():
    out = C.sync(_m(), "kelvin", {"project": "demo:"})
    rows = {r["ref"]: r for r in out["rows"]}
    assert rows["BTA16-600BWRG"]["part"] == "P-TRIAC" and rows["STM32G071KBU6"]["part"] == "P-MCU"
    assert "B72210S0271K101" not in rows                                     # DNP varistor skipped
    res = next(o for o in out["patch"].ops if o.op == "add" and (o.value.get("plm") or {}).get("number") == "RC0603FR-0710KL")
    assert res.value["attrs"]["qty"] == 12 and res.value["parent"] == "P-MAIN"
    assert any(o.kind == "findings" and "creepage" in o.value["title"] for o in out["patch"].ops)
    st = Store("examples/brewmaster"); m2 = st.apply_ops(_m(), out["patch"].ops)
    import json as _j
    k = _j.load(open(os.path.join(FX, "kelvin_do.json"))); k["drc"]["rules"].pop("creepage_mains")
    again = C.plan(m2, {**C.kelvin_fetch({"project": "x", "pcba_part": "P-MAIN"}, mcp=C.McpStdio([], transport=lambda m_, p: {"content": [{"type": "text", "text": _j.dumps(k)}]} if m_ == "tools/call" else {})), "source": "kelvin"})
    assert any(r["part"] == "FD-KELVIN-DRC-CREEPAGE-MAIN" and "closed" in r["why"] for r in again["rows"])

def test_mcp_stdio_client_speaks_line_delimited_jsonrpc(tmp_path):
    srv = tmp_path / "srv.py"
    srv.write_text("""import sys, json
for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m: continue
    if m["method"] == "initialize": r = {"protocolVersion": "2025-06-18"}
    elif m["method"] == "tools/call": r = {"content": [{"type": "text", "text": "done: " + json.dumps({"echo": m["params"]["arguments"]})}]}
    else: r = {}
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/progress", "params": {}}) + "\\n")
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}) + "\\n"); sys.stdout.flush()
""")
    import sys
    c = C.McpStdio([sys.executable, "-I", str(srv)])
    assert c.tool("do", {"code": "x"}) == {"echo": {"code": "x"}}
    c.close()
