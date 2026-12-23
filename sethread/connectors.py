"""Read-side connectors: bring parts, BOM structure, revisions, release state and change orders from the tools a company
already runs (Onshape, Arena) into the model, as a reviewed Patch. Launch never writes back to these tools here.

Flow for every connector
  fetch(config, http) -> records          vendor API -> normalised records (items with parent, qty, rev, state; changes)
  plan(model, records, rules) -> plan     records -> model changes: add / update / unchanged / conflict / skipped, with the
                                          elements each revision change touches (impact), all before anything is written
  plan["patch"]                           the Patch to stage; it goes through the same review and policy as any change

Ownership rules (who is the source of truth for a field)
  the source owns     part number, revision, lifecycle state, BOM parent and quantity, name for new parts, change-order status
  Launch owns         allocation, functions, requirements, tests, FMEA, cost and every other engineering attribute
  material and mass   filled from the source when Launch has none; a different value is reported as a conflict, not overwritten
A part is matched by its provenance (plm.source + plm.id), then by part number, then by an exact name match.
Sync rule: released_only (default) brings only released items; unreleased items are reported as skipped.

Vendor details (verified against vendor docs and samples, December 2026)
  Onshape  Basic auth with an API key pair; GET /api/{v}/assemblies/d/{did}/{wvm}/{wvmid}/e/{eid}/bom?indented=true
  Arena    POST /login {email, password, workspaceId} -> arenaSessionId, sent as header arena_session_id;
           GET /items?number=..., GET /items/{guid}/bom, GET /changes, GET /changes/{guid}/items (limit up to 400, offset)
Response field names vary by account template and API version, so parsing accepts the documented variants and the property
names are configurable."""
from __future__ import annotations
import base64, datetime as _d, json, re, time, urllib.parse, urllib.request
from .store import Patch, Op

# ---------------------------------------------------------------------------------------------------------------------
# HTTP with an injectable transport (tests and dry runs replay recorded responses)

class Http:
    def __init__(self, transport=None, retries: int = 3, timeout: int = 30):
        self.transport = transport; self.retries = retries; self.timeout = timeout; self.calls = []
    def request(self, method: str, url: str, headers: dict | None = None, body: dict | None = None) -> dict:
        self.calls.append((method, url))
        if self.transport: return self.transport(method, url, headers or {}, body)
        data = json.dumps(body).encode() if body is not None else None
        h = {"Accept": "application/json", **({"Content-Type": "application/json"} if data else {}), **(headers or {})}
        for i in range(self.retries):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h, method=method), timeout=self.timeout) as r:
                    return json.loads(r.read() or b"{}")
            except urllib.error.HTTPError as e:
                if e.code in (429, 502, 503, 504) and i < self.retries - 1: time.sleep(2 ** i); continue
                raise ConnectorError(f"{method} {url.split('?')[0]}: HTTP {e.code} {e.reason}")
            except urllib.error.URLError as e:
                if i < self.retries - 1: time.sleep(2 ** i); continue
                raise ConnectorError(f"{method} {url.split('?')[0]}: {e.reason}")

class ConnectorError(Exception): pass

def _results(r):
    if isinstance(r, list): return r
    for k in ("results", "items", "rows"):
        if isinstance(r.get(k), list): return r[k]
    return []

RELEASED = {"released", "production", "in production", "effective", "approved", "active"}

def _released(state: str | None) -> bool:
    return bool(state) and state.strip().lower() in RELEASED

# ---------------------------------------------------------------------------------------------------------------------
# Onshape

ONSHAPE_PROPS = {"number": ["partNumber", "Part number"], "name": ["name", "Name"], "rev": ["revision", "Revision"], "state": ["state", "State"],
                 "qty": ["quantity", "Quantity"], "material": ["material", "Material"], "vendor": ["vendor", "Vendor"], "description": ["description", "Description"],
                 "mass": ["mass", "Mass"], "item": ["item", "Item"]}

def _num(v):
    if v is None or v == "": return None
    if isinstance(v, (int, float)): return float(v)
    if isinstance(v, dict): v = v.get("value") if "value" in v else v.get("displayName") or v.get("name")
    m = re.search(r"-?\d+(?:\.\d+)?", str(v)); return float(m.group()) if m else None

def _text(v):
    if isinstance(v, dict): return v.get("displayName") or v.get("name") or v.get("value") or ""
    return "" if v is None else str(v)

def onshape_fetch(cfg: dict, http: Http) -> dict:
    base = (cfg.get("url") or "https://cad.onshape.com").rstrip("/"); ver = cfg.get("api_version") or "v10"
    did, wvm, eid = cfg.get("document_id"), cfg.get("workspace_or_version") or "", cfg.get("element_id")
    if not (did and wvm and eid and cfg.get("access_key") and cfg.get("secret_key")):
        raise ConnectorError("Onshape needs url, access_key, secret_key, document_id, workspace_or_version (w/<id> or v/<id>) and element_id")
    auth = "Basic " + base64.b64encode(f"{cfg['access_key']}:{cfg['secret_key']}".encode()).decode()
    url = f"{base}/api/{ver}/assemblies/d/{did}/{wvm}/e/{eid}/bom?indented=true&multiLevel=true&generateIfAbsent=true"
    r = http.request("GET", url, {"Authorization": auth})
    return {"source": "onshape", "items": onshape_parse(r, cfg.get("properties") or {}), "changes": [],
            "origin": f"{base}/documents/{did}/{wvm}/e/{eid}"}

def onshape_parse(r: dict, overrides: dict | None = None) -> list[dict]:
    """Accepts the BOM JSON with headers + rows[headerIdToValue] (current) or bomTable.headers + items (older)."""
    props = {k: (overrides or {}).get(k, v) for k, v in ONSHAPE_PROPS.items()}
    t = r.get("bomTable") or r; headers = t.get("headers") or []
    key = {}
    for h in headers:
        for f, names in props.items():
            names = names if isinstance(names, list) else [names]
            if h.get("propertyName") in names or h.get("name") in names: key.setdefault(f, h.get("id") or h.get("propertyName"))
    rows = t.get("rows") or t.get("items") or []
    out, stack = [], []
    for row in rows:
        vals = row.get("headerIdToValue") or row
        g = lambda f: vals.get(key.get(f)) if key.get(f) in vals else vals.get(f)
        src = row.get("itemSource") or {}
        level = row.get("indentLevel")
        if level is None:
            it = _text(g("item")); level = it.count(".") if it else 0
        while stack and stack[-1][0] >= level: stack.pop()
        number = _text(g("number")).strip(); name = _text(g("name")).strip()
        ext = src.get("partId") and f"{src.get('documentId', '')}/{src.get('elementId', '')}/{src['partId']}" or src.get("elementId") or number or name
        rec = {"ext_id": ext, "number": number, "name": name or number, "rev": _text(g("rev")).strip(), "state": _text(g("state")).strip(),
               "qty": _num(g("qty")) or 1.0, "material": _text(g("material")).strip(), "vendor": _text(g("vendor")).strip(), "description": _text(g("description")).strip(),
               "mass_kg": _num(g("mass")), "parent_ext": stack[-1][1] if stack else None, "parent_number": stack[-1][2] if stack else None, "url": row.get("href") or ""}
        rec["released"] = _released(rec["state"])
        out.append(rec); stack.append((level, ext, number))
    return out

# ---------------------------------------------------------------------------------------------------------------------
# Arena

def arena_fetch(cfg: dict, http: Http) -> dict:
    base = (cfg.get("url") or "https://api.arenasolutions.com/v1").rstrip("/")
    if not (cfg.get("email") and cfg.get("password") and cfg.get("workspace_id") and cfg.get("top_item_number")):
        raise ConnectorError("Arena needs url, email, password, workspace_id and top_item_number (the product's top-level item)")
    login = http.request("POST", f"{base}/login", body={"email": cfg["email"], "password": cfg["password"], "workspaceId": int(cfg["workspace_id"])})
    sid = login.get("arenaSessionId") or login.get("arena_session_id")
    if not sid: raise ConnectorError("Arena login returned no session")
    H = {"arena_session_id": sid}
    try:
        top = _results(http.request("GET", f"{base}/items?number={urllib.parse.quote(cfg['top_item_number'])}&responseview=full", H))
        if not top: raise ConnectorError(f"Arena item {cfg['top_item_number']} not found")
        items, seen = [], set()
        def item_rec(it, parent=None, qty=1.0, refdes=""):
            lp = it.get("lifecyclePhase") or it.get("lifecycleStatus") or {}
            state = lp.get("name") if isinstance(lp, dict) else str(lp)
            rec = {"ext_id": it.get("guid") or it.get("number"), "number": it.get("number", ""), "name": it.get("name", ""), "rev": it.get("revisionNumber", "") or "",
                   "state": state or "", "qty": float(qty or 1), "refdes": refdes, "material": "", "vendor": "", "description": it.get("description", "") or "",
                   "mass_kg": None, "parent_ext": parent and parent.get("guid"), "parent_number": parent and parent.get("number"), "category": (it.get("category") or {}).get("name", ""),
                   "revision_status": it.get("revisionStatus", ""), "url": ((it.get("url") or {}).get("app") if isinstance(it.get("url"), dict) else "") or ""}
            rec["released"] = _released(rec["state"]) or (rec["revision_status"] or "").upper() == "EFFECTIVE"
            return rec
        def walk(it, parent=None, qty=1.0, refdes="", depth=0):
            items.append(item_rec(it, parent, qty, refdes))
            if it.get("guid") in seen or depth > 12: return
            seen.add(it.get("guid"))
            off = 0
            while True:
                lines = _results(http.request("GET", f"{base}/items/{it['guid']}/bom?limit=400&offset={off}", H))
                for ln in lines:
                    child = ln.get("item") or {}
                    if child.get("guid") and ("lifecyclePhase" not in child and "lifecycleStatus" not in child):
                        child = {**child, **http.request("GET", f"{base}/items/{child['guid']}", H)}
                    walk(child, it, ln.get("quantity", 1), ln.get("refDes", ""), depth + 1)
                if len(lines) < 400: break
                off += 400
        walk(top[0])
        changes = []
        for c in _results(http.request("GET", f"{base}/changes?limit=400", H)):
            st = c.get("lifecycleStatus") or {}
            aff = _results(http.request("GET", f"{base}/changes/{c['guid']}/items", H)) if c.get("guid") else []
            nums = [((a.get("newRevisionItem") or a.get("affectedItemRevision") or a.get("item") or {}).get("number")) for a in aff]
            changes.append({"ext_id": c.get("guid"), "number": c.get("number", ""), "title": c.get("title") or c.get("name", ""), "status": (st.get("type") or st.get("name") or "") if isinstance(st, dict) else str(st),
                            "effective": c.get("effectiveDateTime", ""), "items": [n for n in nums if n]})
        return {"source": "arena", "items": items, "changes": changes, "origin": base}
    finally:
        try: http.request("PUT", f"{base}/logout", H)
        except Exception: pass

# ---------------------------------------------------------------------------------------------------------------------
# MCP over stdio (any MCP server; first used for Kelvin, the open-source KiCad 10 editor with an agent interface)

class McpStdio:
    """Minimal MCP 2025-06-18 client over stdio: one JSON-RPC message per line. `transport(method, params)` replaces the
    process in tests and demo mode."""
    def __init__(self, command: list[str], cwd: str | None = None, transport=None, timeout: int = 300):
        self.transport = transport; self.id = 0; self.proc = None; self.timeout = timeout
        if not transport:
            import subprocess
            self.proc = subprocess.Popen(command, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1)
        self.call("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "launch", "version": "1"}})
        self.notify("notifications/initialized")
    def notify(self, method, params=None):
        if self.proc: self.proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": method, **({"params": params} if params else {})}) + "\n"); self.proc.stdin.flush()
    def call(self, method, params=None):
        if self.transport: return self.transport(method, params or {})
        self.id += 1; rid = self.id
        self.proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}}) + "\n"); self.proc.stdin.flush()
        t0 = time.time()
        while time.time() - t0 < self.timeout:
            line = self.proc.stdout.readline()
            if not line: raise ConnectorError(f"MCP server closed during {method}")
            msg = json.loads(line)
            if msg.get("id") != rid: continue                       # progress notifications and the like
            if "error" in msg: raise ConnectorError(f"{method}: {msg['error'].get('message', msg['error'])}")
            return msg.get("result") or {}
        raise ConnectorError(f"{method}: no reply in {self.timeout} s")
    def tool(self, name, args):
        r = self.call("tools/call", {"name": name, "arguments": args})
        if r.get("isError"): raise ConnectorError(f"{name}: " + " ".join(c.get("text", "") for c in r.get("content", [])))
        if r.get("structuredContent") is not None: return r["structuredContent"]
        text = "\n".join(c.get("text", "") for c in r.get("content", []) if c.get("type") == "text")
        return _json_in(text)
    def close(self):
        if self.proc:
            try: self.proc.stdin.close(); self.proc.wait(timeout=5)
            except Exception: self.proc.kill()

def _json_in(text: str):
    """A tool's reply text may carry prose around the JSON the script returned; take the first complete JSON value."""
    dec = json.JSONDecoder()
    for i, ch in enumerate(text):
        if ch in "{[":
            try: return dec.raw_decode(text[i:])[0]
            except ValueError: continue
    return {"text": text}

KELVIN_SCRIPT = ("const parts = kelvin.find({kind: 'part', fields: true, limit: 5000}); "
                 "const drc = kelvin.drc(); let erc = null; try { erc = kelvin.erc(); } catch (e) { erc = {error: String(e)}; } "
                 "return {parts, drc: {errors: drc.errors, warnings: drc.warnings, rules: drc.rules}, erc: erc && {errors: erc.errors, warnings: erc.warnings, rules: erc.rules}};")

def kelvin_fetch(cfg: dict, http=None, mcp=None) -> dict:
    """Electrical BOM and DRC/ERC state from a KiCad 10 project through Kelvin's MCP server (`kelvin mcp`, tools open/search/do/render).
    Parts are grouped by MPN (or value + footprint) under the PCBA part named in pcba_part; DRC and ERC rules become findings."""
    if not cfg.get("project"): raise ConnectorError("Kelvin needs project (folder, .kicad_pro or .kicad_pcb) and command (path to the kelvin CLI), plus pcba_part (the Launch part the board is)")
    c = mcp or McpStdio([cfg.get("command") or "kelvin", "mcp"], cwd=cfg.get("cwd"))
    try:
        res = c.tool("do", {"path": cfg["project"], "code": KELVIN_SCRIPT})
    finally:
        if not mcp: c.close()
    parts = res.get("parts") or res.get("answer", {}).get("parts") or []
    board = cfg.get("pcba_part") or "P-MAIN"; groups = {}
    for p in parts:
        f = {str(k).lower(): v for k, v in (p.get("fields") or p.get("properties") or {}).items()}
        if str(f.get("dnp", p.get("dnp", ""))).lower() in ("1", "true", "yes", "dnp"): continue
        mpn = f.get("mpn") or f.get("manufacturer part number") or f.get("partnumber") or ""
        key = mpn or f"{p.get('value', '')}|{p.get('footprint', '')}"
        g = groups.setdefault(key, {"ext_id": f"kelvin:{key}", "number": mpn, "name": f"{p.get('value', '')} {('(' + str(p.get('footprint', '')).split(':')[-1] + ')') if p.get('footprint') else ''}".strip(),
                                    "rev": "", "state": "design", "released": True, "qty": 0.0, "refs": [], "material": "", "vendor": f.get("manufacturer", ""),
                                    "description": f.get("description", ""), "mass_kg": None, "parent_ext": "kelvin:board", "parent_number": None, "category": "electronic component", "url": ""})
        g["qty"] += 1; g["refs"].append(p.get("reference") or p.get("ref") or "")
    items = [{"ext_id": "kelvin:board", "number": cfg.get("pcba_number", ""), "name": cfg.get("pcba_name", board), "rev": cfg.get("pcba_rev", ""), "state": "design", "released": True,
              "qty": 1.0, "material": "", "vendor": "", "description": "", "mass_kg": None, "parent_ext": None, "parent_number": None, "url": "", "match_part": board}]
    for g in groups.values(): g["refdes"] = ",".join(sorted(r for r in g["refs"] if r)); items.append(g)
    findings = []
    for which in ("drc", "erc"):
        r = res.get(which) or {}
        for rule, n in (r.get("rules") or {}).items():
            cnt = n if isinstance(n, int) else (n.get("count") if isinstance(n, dict) else len(n) if isinstance(n, list) else 1)
            sev = (n.get("severity") if isinstance(n, dict) else None) or "error"
            if cnt: findings.append({"id": f"{which}:{rule}", "title": f"{which.upper()} {rule}: {cnt} on {board}", "severity": "major" if sev == "error" else "minor", "count": cnt, "element": board})
    return {"source": "kelvin", "items": items, "changes": [], "findings": findings, "origin": f"kelvin:{cfg['project']}",
            "summary": {"drc_errors": (res.get("drc") or {}).get("errors"), "erc_errors": (res.get("erc") or {}).get("errors"), "parts": len(parts)}}

CONNECTORS = {"onshape": onshape_fetch, "arena": arena_fetch, "kelvin": kelvin_fetch}
CHANGE_STATUS = {"OPEN": "draft", "UNSUBMITTED": "draft", "SUBMITTED": "in review", "IN_REVIEW": "in review", "APPROVED": "approved", "EFFECTIVE": "released",
                 "COMPLETED": "released", "REJECTED": "rejected", "CANCELED": "cancelled", "CANCELLED": "cancelled"}

# ---------------------------------------------------------------------------------------------------------------------
# planning: records -> model changes

def _slug(s): return re.sub(r"[^A-Za-z0-9]+", "-", s or "").strip("-").upper()[:24]

def _match(model, rec, source):
    parts = model.get("parts", {})
    if rec.get("match_part") in parts: return rec["match_part"]
    for k, p in parts.items():
        pl = p.get("plm") or {}
        if pl.get("source") == source and pl.get("id") == rec["ext_id"]: return k
    if rec.get("number"):
        for k, p in parts.items():
            if (p.get("plm") or {}).get("number") == rec["number"] or (p.get("attrs") or {}).get("part_number") == rec["number"]: return k
    if rec.get("number"):          # manufacturer part number: exact, or the model holds the base number (BTA16-600BW vs BTA16-600BWRG)
        n = rec["number"].upper()
        for k, p in parts.items():
            mp = str((p.get("attrs") or {}).get("mpn") or "").upper()
            if mp and (n == mp or (len(mp) >= 6 and n.startswith(mp))): return k
    for k, p in parts.items():
        if rec.get("name") and (p.get("name") or "").strip().lower() == rec["name"].lower(): return k
    return None

def impact(model, part_id) -> list[str]:
    """Elements a revision change on this part should send back for review."""
    out = []
    for k, f in model.get("fm_assessments", {}).items():
        if f.get("element") == part_id: out.append(k)
    for k, fn in model.get("functions", {}).items():
        if part_id in (fn.get("alloc") or fn.get("parts") or []): out.append(k)
    for k, i in model.get("interfaces", {}).items():
        if part_id in (i.get("a"), i.get("b"), i.get("from"), i.get("to")): out.append(k)
    p = model.get("parts", {}).get(part_id) or {}
    if p.get("ppap"): out.append(f"{part_id}.ppap")
    for k, t in model.get("tooling", {}).items():
        if t.get("part") == part_id: out.append(k)
    return out

def plan(model: dict, records: dict, rules: dict | None = None, author: str = "connector") -> dict:
    rules = {"released_only": True, **(rules or {})}; src = records["source"]; now = _d.datetime.now().strftime("%Y-%m-%d %H:%M")
    ops, rows = [], []
    by_ext = {}
    for rec in records["items"]:
        if rules["released_only"] and not rec["released"]:
            rows.append({"action": "skipped", "ref": rec["number"] or rec["name"], "why": f"not released ({rec['state'] or 'no state'})"}); continue
        pid = _match(model, rec, src)
        plm = {"source": src, "id": rec["ext_id"], "number": rec["number"], "rev": rec["rev"], "state": rec["state"], "released": rec["released"], "url": rec.get("url", ""), "synced": now}
        if not pid:
            pid = "P-" + (_slug(rec["number"]) or _slug(rec["name"]))
            while pid in model.get("parts", {}) or any(o.id == pid for o in ops): pid += "X"
            attrs = {k: v for k, v in (("material", rec.get("material")), ("mass_g", rec["mass_kg"] * 1000 if rec.get("mass_kg") else None), ("rev", rec["rev"]),
                                        ("qty", rec["qty"] if rec["qty"] != 1 else None), ("description", rec.get("description")), ("refdes", rec.get("refdes")),
                                        ("mpn", rec.get("number") if src == "kelvin" else None), ("manufacturer", rec.get("vendor") if src == "kelvin" else None)) if v}
            cat = (rec.get("category") or "").lower()
            disc = "electrical" if any(w in cat for w in ("pcb", "electr", "cable", "harness")) or rec["name"].lower().startswith(("capacitor", "resistor", "x2 ", "surge")) or " uf" in rec["name"].lower() else "mechanical"
            ops.append(Op("add", "parts", pid, {"name": rec["name"], "type": rec.get("category") or rec.get("description") or rec["name"], "attrs": attrs, "plm": plm, "make_buy": "buy" if rec.get("vendor") or src == "arena" and rec.get("category", "").lower().startswith(("purchased", "buy", "commercial")) else "make",
                                                "lifecycle": "active", "discipline": disc}))
            rows.append({"action": "add", "ref": rec["number"] or rec["name"], "part": pid, "why": f"new in {src}, rev {rec['rev'] or '-'}"})
        else:
            p = model["parts"][pid]; old = p.get("plm") or {}; attrs = dict(p.get("attrs") or {}); upd = {}; why = []; conflicts = []
            prev = old.get("rev") or attrs.get("rev") or "-"
            if rec["rev"] and prev != rec["rev"]:
                if rec["rev"]: attrs["rev"] = rec["rev"]; why.append(f"rev {prev} → {rec['rev']}")
                if prev != "-": plm["rev_from"] = prev; plm["reviewed"] = False      # the factory raises a review ticket until someone clears it
                imp = impact(model, pid)
                if imp and prev != "-": why.append(f"review: {', '.join(imp[:8])}{'…' if len(imp) > 8 else ''}")
            if old.get("state") != rec["state"] and src != "kelvin": why.append(f"state {old.get('state') or '-'} → {rec['state']}")
            if rec["qty"] != 1 and attrs.get("qty") != rec["qty"]: attrs["qty"] = rec["qty"]; why.append(f"qty {rec['qty']:g}")
            if rec.get("refdes") and attrs.get("refdes") != rec["refdes"]: attrs["refdes"] = rec["refdes"]; why.append(f"refdes {rec['refdes'][:40]}")
            for f, v in (("material", rec.get("material")), ("mass_g", rec["mass_kg"] * 1000 if rec.get("mass_kg") else None)):
                if not v: continue
                if attrs.get(f) in (None, ""): attrs[f] = v; why.append(f"{f} from {src}")
                elif str(attrs[f]).strip().lower() != str(v).strip().lower() and (f != "mass_g" or abs(float(attrs[f]) - float(v)) > 0.02 * float(v)):
                    conflicts.append(f"{f}: Launch {attrs[f]} vs {src} {v}")
            if attrs != (p.get("attrs") or {}): upd["attrs"] = attrs
            if "rev_from" not in plm and old.get("rev_from"): plm["rev_from"] = old["rev_from"]; plm["reviewed"] = old.get("reviewed", False)
            if {k: v for k, v in old.items() if k != "synced"} != {k: v for k, v in plm.items() if k != "synced"}: upd["plm"] = plm
            if upd: ops.append(Op("update", "parts", pid, upd))
            rows.append({"action": "conflict" if conflicts else ("update" if upd else "unchanged"), "ref": rec["number"] or rec["name"], "part": pid,
                         "why": "; ".join(why + conflicts) or "in sync"})
        by_ext[rec["ext_id"]] = pid
    # BOM structure: set parent where Launch has none (Launch's own structure wins when both exist)
    for rec in records["items"]:
        pid, par = by_ext.get(rec["ext_id"]), by_ext.get(rec.get("parent_ext"))
        if not pid or not par or pid == par: continue
        cur = (model.get("parts", {}).get(pid) or {}).get("parent")
        add = next((o for o in ops if o.op == "add" and o.id == pid), None)
        if add: add.value["parent"] = par
        elif not cur: ops.append(Op("update", "parts", pid, {"parent": par})); rows.append({"action": "update", "ref": rec["number"], "part": pid, "why": f"parent {par} from {src} BOM"})
        elif cur != par: rows.append({"action": "conflict", "ref": rec["number"], "part": pid, "why": f"parent: Launch {cur} vs {src} {par}"})
    # change orders
    num2part = {**{(p.get("plm") or {}).get("number"): k for k, p in model.get("parts", {}).items() if (p.get("plm") or {}).get("number")},
                **{o.value["plm"]["number"]: o.id for o in ops if o.kind == "parts" and (o.value or {}).get("plm", {}).get("number")}}
    for c in records.get("changes") or []:
        st = CHANGE_STATUS.get((c["status"] or "").upper().replace(" ", "_"), (c["status"] or "").lower())
        cid = next((k for k, v in model.get("change_orders", {}).items() if (v.get("plm") or {}).get("id") == c["ext_id"] or k == c["number"]), None)
        affected = [num2part[n] for n in c["items"] if n in num2part]
        plm = {"source": src, "id": c["ext_id"], "number": c["number"], "status": c["status"], "synced": now}
        if not cid:
            cid = _slug(c["number"]) if _slug(c["number"]).startswith(("ECO", "ECN", "ECR", "DCO", "MCO")) else "ECO-" + _slug(c["number"])
            ops.append(Op("add", "change_orders", cid, {"title": c["title"], "status": st, "affected": affected, "date": (c.get("effective") or "")[:10], "plm": plm, "owner": "", "approvers": []}))
            rows.append({"action": "add", "ref": c["number"], "part": cid, "why": f"change {c['status']} affecting {', '.join(affected) or 'no synced parts'}"})
        else:
            cur = model["change_orders"][cid]
            if cur.get("status") != st or sorted(cur.get("affected") or []) != sorted(set((cur.get("affected") or []) + affected)):
                ops.append(Op("update", "change_orders", cid, {"status": st, "affected": sorted(set((cur.get("affected") or []) + affected)), "plm": plm}))
                rows.append({"action": "update", "ref": c["number"], "part": cid, "why": f"status {cur.get('status')} → {st}"})
    # check results from the design tool (DRC/ERC) become findings; a rule that no longer fires closes its finding
    if "findings" in records:
        seen = set()
        for f in records["findings"]:
            fid = "FD-" + _slug(f"{src}-{f['id']}")[:28]; seen.add(fid); cur = model.get("findings", {}).get(fid)
            val = {"title": f["title"], "severity": f["severity"], "status": "open", "element": f.get("element", ""), "source": src, "owner": "", "action": "", "due": "", "closed": ""}
            if not cur: ops.append(Op("add", "findings", fid, val)); rows.append({"action": "add", "ref": f["id"], "part": fid, "why": f["title"]})
            elif cur.get("title") != f["title"] or cur.get("status") != "open": ops.append(Op("update", "findings", fid, {"title": f["title"], "status": "open", "closed": ""})); rows.append({"action": "update", "ref": f["id"], "part": fid, "why": f["title"]})
        for fid, cur in model.get("findings", {}).items():
            if cur.get("source") == src and fid not in seen and cur.get("status") != "closed":
                ops.append(Op("update", "findings", fid, {"status": "closed", "closed": now[:10], "action": f"no longer reported by {src}"})); rows.append({"action": "update", "ref": fid, "part": fid, "why": f"closed: {src} no longer reports it"})
    counts = {a: sum(1 for r in rows if r["action"] == a) for a in ("add", "update", "unchanged", "conflict", "skipped")}
    patch = Patch(ops=ops, author=author, rationale=f"Sync from {src}: {counts['add']} new, {counts['update']} updated, {counts['conflict']} conflicts left for review",
                  sources=[records.get("origin", src)]) if ops else None
    return {"source": src, "rows": rows, "counts": counts, "patch": patch}

# ---------------------------------------------------------------------------------------------------------------------
# demo mode: url "demo:" replays a recorded sample account (BrewMaster-shaped) so the flow can be shown without credentials

def _sample(name):
    import os
    return json.load(open(os.path.join(os.path.dirname(__file__), "library", "connector_samples", name)))

def demo_transport(name: str):
    if name == "kelvin":
        K = _sample("kelvin_do.json")
        def t(method, params):
            if method == "initialize": return {"protocolVersion": "2025-06-18", "serverInfo": {"name": "kelvin", "version": "0.2.2"}}
            if method == "tools/call" and params.get("name") == "do": return {"content": [{"type": "text", "text": "answer:\n" + json.dumps(K)}]}
            return {}
        return t
    if name == "onshape":
        return lambda method, url, headers, body: _sample("onshape_bom.json")
    A = _sample("arena.json")
    def t(method, url, headers, body):
        if url.endswith("/login"): return A["login"]
        if url.endswith("/logout"): return {}
        if "/items?number=" in url: return {"count": 1, "results": [A["items"]["TOP"]]}
        m = re.search(r"/items/([^/?]+)/bom", url)
        if m: return {"count": 1, "results": A["bom"].get(m.group(1), [])}
        m = re.search(r"/items/([^/?]+)$", url)
        if m: return A["items"][m.group(1)]
        if "/changes?" in url: return {"results": A["changes"]}
        m = re.search(r"/changes/([^/]+)/items", url)
        if m: return {"results": A["change_items"].get(m.group(1), [])}
        raise ConnectorError(f"demo: no sample for {url}")
    return t

DEMO_CONFIG = {"onshape": {"url": "demo:", "access_key": "demo", "secret_key": "demo", "document_id": "d0c1", "workspace_or_version": "v/v9", "element_id": "e1"},
               "kelvin": {"project": "demo:main_board.kicad_pro", "pcba_part": "P-MAIN"},
               "arena": {"url": "demo:", "email": "demo", "password": "demo", "workspace_id": "898989", "top_item_number": "BM1-0001"}}

def sync(model, name: str, cfg: dict, rules: dict | None = None, transport=None) -> dict:
    if name not in CONNECTORS: raise ConnectorError(f"unknown connector {name}")
    if str(cfg.get("url", cfg.get("project", ""))).startswith("demo:"):
        cfg = {**DEMO_CONFIG[name], **{k: v for k, v in cfg.items() if v}}; transport = transport or demo_transport(name)
    http = Http(transport)
    if name == "kelvin":
        mcp = McpStdio([], transport=transport) if transport else None
        recs = kelvin_fetch(cfg, mcp=mcp); out = plan(model, recs, rules, author=f"connector:{name}"); out["calls"] = 1; out["summary"] = recs.get("summary"); return out
    recs = CONNECTORS[name](cfg, http)
    out = plan(model, recs, rules, author=f"connector:{name}"); out["calls"] = len(http.calls)
    return out
