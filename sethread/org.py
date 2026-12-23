"""Organization configuration — what a company defines once and every project inherits: its product-development process
(phases, gates, deliverables), its team catalog (subsystem and functional teams, kinds, focus), its members (people, roles,
team membership), the tools it uses (Launch apps and external integrations) and harness policy defaults.
Stored per tenant at <data_root>/.org/org.yaml; applied to a project as one reviewable patch (teams + phases + gates + deliverables)."""
from __future__ import annotations
import os, time, yaml
from . import pdp as PDP
from . import schema
from .schema import TEAM_FOCUS

TOOLS = [  # the tool catalog: Launch apps (built in) and integrations (drivers)
    {"id": "requirements", "name": "Requirements & specs", "kind": "app", "default": True}, {"id": "architecture", "name": "Architecture (N², ICD, SysML v2)", "kind": "app", "default": True},
    {"id": "dfmea", "name": "DFMEA / hazards / FTA", "kind": "app", "default": True}, {"id": "verification", "name": "DVP&R / VCRM / test results", "kind": "app", "default": True},
    {"id": "manufacturing", "name": "Process flow / PFMEA / control plan", "kind": "app", "default": True}, {"id": "sourcing", "name": "AVL / suppliers / make-buy", "kind": "app", "default": True},
    {"id": "program", "name": "Gates, board, timeline, deliverables", "kind": "app", "default": True}, {"id": "office", "name": "Tables, notes, import", "kind": "app", "default": True},
    {"id": "fracas", "name": "Field events / FRACAS", "kind": "app", "default": True},
    # Design for X — each a guideline set evaluated against the model (library/dfx); the organization chooses which apply
    {"id": "dfx:manufacturing", "name": "Design for Manufacturing (DfM)", "kind": "dfx", "default": True}, {"id": "dfx:assembly", "name": "Design for Assembly (DfA)", "kind": "dfx", "default": True},
    {"id": "dfx:testability", "name": "Design for Testability (DfT)", "kind": "dfx", "default": True}, {"id": "dfx:reliability", "name": "Design for Reliability (DfR)", "kind": "dfx", "default": True},
    {"id": "dfx:safety", "name": "Design for Safety (DfS)", "kind": "dfx", "default": True}, {"id": "dfx:maintainability", "name": "Design for Maintainability (DfMt)", "kind": "dfx", "default": True},
    {"id": "dfx:service", "name": "Design for Service (DfSv)", "kind": "dfx", "default": True}, {"id": "dfx:transportation", "name": "Design for Transportation & Packaging", "kind": "dfx", "default": True},
    {"id": "dfx:cost", "name": "Design to Cost (DtC)", "kind": "dfx", "default": True}, {"id": "dfx:environment", "name": "Design for Environment & Sustainability (DfE)", "kind": "dfx", "default": True},
    {"id": "dfx:emc", "name": "Design for EMC & Electrical Compliance", "kind": "dfx", "default": True}, {"id": "dfx:security", "name": "Design for Security (DfSec)", "kind": "dfx", "default": True},
    {"id": "dfx:usability", "name": "Design for Usability & Ergonomics", "kind": "dfx", "default": True}, {"id": "dfx:quality", "name": "Design for Quality (DfQ)", "kind": "dfx", "default": True},
    {"id": "dfx:supply_chain", "name": "Design for Supply Chain", "kind": "dfx", "default": True}, {"id": "cad", "name": "Code-CAD generation & viewer", "kind": "app", "default": False, "status": "planned"},
    # Integrations, grouped by the categories the hardware-tool market uses (the same 19 Violet Labs lists). `via` says how Launch connects:
    #   standard  an open format or protocol that covers every tool speaking it (OSLC, ReqIF, FMI, STEP, KiCad, SysML v2, CSV)
    #   mcp       the tool's own MCP server, called by Launch agents (or Launch's MCP server, called by the tool's agent)
    #   native    a Launch adapter for that product's API          copilot  Launch sends a brief, the tool's agent returns the artifact
    #   builtin   Launch does the job itself, from the model          import   one-way file import (spreadsheets, exports)
    {"id": "testruns", "name": "TestRUNS (test execution) → results intake", "kind": "integration", "category": "Testing + Operations", "via": "native", "default": False, "config": {"url": "", "token": ""}},
    {"id": "test_results", "name": "Test results files (CSV/JSON from LabVIEW, TestStand, pytest, any bench)", "kind": "integration", "category": "Testing + Operations", "via": "standard", "default": True},
    {"id": "kanalysis", "name": "Kanalysis (time-series analytics)", "kind": "integration", "category": "Testing + Operations", "via": "native", "default": False, "config": {"url": ""}},
    {"id": "oslc_rm", "name": "IBM DOORS Next / Jama / Codebeamer / Polarion via OSLC RM (Launch is also an OSLC provider)", "kind": "integration", "category": "Requirements Management", "via": "standard", "default": False, "config": {"url": "", "auth": "basic"}},
    {"id": "reqif", "name": "ReqIF / CSV requirement exports (DOORS, Jama, Codebeamer, syseng-toolkit, spreadsheets)", "kind": "integration", "category": "Requirements Management", "via": "import", "default": True},
    {"id": "sysml", "name": "SysML v2 textual notation out (Cameo / CATIA Magic, SysON, Capella via SysML v2)", "kind": "integration", "category": "Model-Based Systems Engineering (MBSE)", "via": "standard", "default": True},
    {"id": "sysml_api", "name": "SysML v2 API and services (two-way with Cameo / CATIA Magic, SysON)", "kind": "integration", "category": "Model-Based Systems Engineering (MBSE)", "via": "standard", "default": False, "config": {"url": ""}, "status": "planned"},
    {"id": "fmi", "name": "FMI 2.0/3.0 FMUs (Simulink, Modelica, Amesim exports) run against constraints; Modelica parameter push", "kind": "integration", "category": "Modeling + Simulation", "via": "standard", "default": True},
    {"id": "simulink", "name": "Simulink / Polyspace Agentic Toolkits via MCP (RM-62)", "kind": "integration", "category": "Modeling + Simulation", "via": "mcp", "default": False, "config": {"mcp_url": ""}, "status": "planned"},
    {"id": "cad_files", "name": "STEP assembly tree and BOM CSV from any CAD (SolidWorks, Onshape, Fusion, Creo, NX)", "kind": "integration", "category": "CAD | Mechanical", "via": "standard", "default": True},
    {"id": "onshape", "name": "Onshape: assembly BOM, part numbers, revisions, release state, material (read-side sync)", "kind": "integration", "category": "CAD | Mechanical", "via": "native", "default": False,
     "config": {"url": "https://cad.onshape.com", "access_key": "", "secret_key": "", "document_id": "", "workspace_or_version": "", "element_id": ""}},
    {"id": "cad_copilot", "name": "CAD copilot (MecAgent, Zoo, Studio) ← CAD brief from the graph, native CAD/STEP back as attachment", "kind": "integration", "category": "CAD | Mechanical", "via": "copilot", "default": True, "config": {}},
    {"id": "kicad", "name": "KiCad netlist in, netlist and board brief out", "kind": "integration", "category": "CAD | Electrical", "via": "standard", "default": True},
    {"id": "kelvin", "name": "Kelvin (open-source KiCad 10 editor) via its MCP server: electrical BOM by MPN with refdes, DRC/ERC as findings (read-side sync)", "kind": "integration", "category": "CAD | Electrical", "via": "mcp", "default": False,
     "config": {"command": "kelvin", "project": "", "pcba_part": "P-MAIN"}},
    {"id": "altium", "name": "Altium 365 (BOM, parameters, release)", "kind": "integration", "category": "CAD | Electrical", "via": "native", "default": False, "config": {"url": ""}, "status": "planned"},
    {"id": "eda_copilot", "name": "Electronics copilot (CopperPilot, Quilter, Flux) ← board brief from the graph, schematic/BOM back", "kind": "integration", "category": "CAD | Electrical", "via": "copilot", "default": True, "config": {}, "status": "planned"},
    {"id": "harness", "name": "Wire harness tool (HarnessHive via MCP) ← wire list from the interfaces, harness + BOM + formboard back", "kind": "integration", "category": "CAD | Electrical", "via": "mcp", "default": True, "config": {"mcp_url": ""}},
    {"id": "arena", "name": "Arena PLM: item BOM, revisions, lifecycle phase, change orders (read-side sync)", "kind": "integration", "category": "PDM + PLM", "via": "native", "default": False,
     "config": {"url": "https://api.arenasolutions.com/v1", "email": "", "password": "", "workspace_id": "", "top_item_number": ""}},
    {"id": "plm", "name": "Other PLM / PDM read-side: Windchill, Teamcenter, Duro, SolidWorks PDM (RM-31)", "kind": "integration", "category": "PDM + PLM", "via": "native", "default": False, "config": {"url": ""}, "status": "planned"},
    {"id": "erp", "name": "ERP read-side: item master, POs, receipts, inventory (NetSuite, Acumatica, Odoo)", "kind": "integration", "category": "Enterprise Resource Planning (ERP)", "via": "native", "default": False, "config": {"url": "", "token": ""}, "status": "planned"},
    {"id": "procurement_builtin", "name": "AVL, quotes, POs, receipts, clear to build, PPAP (built in)", "kind": "integration", "category": "Supply Chain + Inventory Management", "via": "builtin", "default": True},
    {"id": "accounting_export", "name": "Purchasing and accounting export: standard cost, PPV, capex register (RM-51)", "kind": "integration", "category": "Purchasing + Accounting", "via": "builtin", "default": False, "status": "planned"},
    {"id": "mes", "name": "MES / line data: work orders, yields, station results (ION, Tulip, Sight Machine, files)", "kind": "integration", "category": "Manufacturing Execution (MES)", "via": "import", "default": False, "config": {"url": ""}, "status": "planned"},
    {"id": "qms_builtin", "name": "CAPA (8D), NCR, deviations, FRACAS, inspections, PPM (built in)", "kind": "integration", "category": "Quality Management (QMS)", "via": "builtin", "default": True},
    {"id": "evm", "name": "Earned value from gates, work items and budget (planned value, earned value, CPI, SPI)", "kind": "integration", "category": "Earned Value Management (EVM)", "via": "builtin", "default": False, "status": "planned"},
    {"id": "jira", "name": "Jira / Linear / Asana (work items two-way)", "kind": "integration", "category": "Project Management", "via": "native", "default": False, "config": {"url": ""}, "status": "planned"},
    {"id": "git", "name": "Git (firmware / software): commits and releases linked to requirements and change orders", "kind": "integration", "category": "Developer Tools", "via": "native", "default": False, "config": {"url": ""}, "status": "planned"},
    {"id": "mcp_server", "name": "Launch MCP server: any agent (Claude Code, Copilot, Cursor) reads and proposes changes to the model", "kind": "integration", "category": "Developer Tools", "via": "mcp", "default": True},
    {"id": "notify", "name": "Slack / Teams / email notifications per seat and team (RM-64)", "kind": "integration", "category": "Team", "via": "native", "default": False, "config": {"webhook": ""}, "status": "planned"},
    {"id": "sso", "name": "SSO / SCIM (identity)", "kind": "integration", "category": "Team", "via": "native", "default": False, "config": {"idp": ""}, "status": "planned"},
    {"id": "office", "name": "Spreadsheets and documents in (one-way assessment and import); Word out", "kind": "integration", "category": "Work + Productivity", "via": "import", "default": True},
    {"id": "warehouse", "name": "Data export and SQL access to the graph (Snowflake, BigQuery, Postgres) (RM-29)", "kind": "integration", "category": "Data", "via": "native", "default": False, "status": "planned"},
]
INTEGRATION_CATEGORIES = ["CAD | Electrical", "CAD | Mechanical", "Data", "Developer Tools", "Earned Value Management (EVM)", "Enterprise Resource Planning (ERP)",
    "Manufacturing Execution (MES)", "Model-Based Systems Engineering (MBSE)", "Modeling + Simulation", "PDM + PLM", "Project Management", "Purchasing + Accounting",
    "Quality Management (QMS)", "Requirements Management", "Space", "Supply Chain + Inventory Management", "Team", "Testing + Operations", "Work + Productivity"]

def integration_coverage() -> list[dict]:
    """Per market category: what works today (and how), what is planned, what is not covered."""
    out = []
    for c in INTEGRATION_CATEGORIES:
        ts = [t for t in TOOLS if t.get("category") == c]
        live = [t for t in ts if t.get("status") != "planned"]; plan = [t for t in ts if t.get("status") == "planned"]
        out.append({"category": c, "live": [{"id": t["id"], "name": t["name"], "via": t["via"]} for t in live], "planned": [{"id": t["id"], "name": t["name"], "via": t["via"]} for t in plan],
                    "status": "covered" if live else ("planned" if plan else "not covered")})
    return out

ROLES = ["admin", "program_manager", "engineer", "reviewer", "viewer"]

def path(data_root): return os.path.join(data_root, ".org", "org.yaml")

# Built-in views a structure node can adopt: each is a cross-cutting workspace derived from the graph (lifecycle.FOCUS_VIEWS keys).
# An organization's own sub-function (e.g. "Thermal CAE" under Engineering) picks the nearest built-in view, or none.
VIEWS = list(schema.TEAM_FOCUS)

def default_structure() -> list[dict]:
    """The starter org structure as a tree: departments → sub-functions. Organizations rename, nest and extend it freely;
    `view` ties a node to a built-in workspace. Teams point at a node by `unit`."""
    out = []
    for dept, focuses in schema.DEPARTMENTS.items():
        did = "U-" + dept.upper().replace(" ", "-").replace("&", "AND")[:12]
        single = len(focuses) == 1   # a one-function department is its own unit (Manufacturing, Program)
        out.append({"id": did, "name": dept, "parent": None, "view": "quality" if dept == "Quality" else (focuses[0] if single else ""), "description": ""})
        for f in focuses:
            if f in ("quality",) or single: continue
            out.append({"id": did + "-" + f.upper().replace(" ", "-").replace("_", "-")[:22], "name": f.replace("_", " ").capitalize(), "parent": did, "view": f, "description": ""})
    # Quality's two halves as intermediate nodes
    q = next(x for x in out if x["name"] == "Quality")
    out.insert(out.index(q) + 1, {"id": q["id"] + "-DESIGN", "name": "Design quality", "parent": q["id"], "view": "design_quality", "description": "reviews, DFMEA completeness, perceived quality"})
    out.insert(out.index(q) + 2, {"id": q["id"] + "-MFG", "name": "Manufacturing quality", "parent": q["id"], "view": "", "description": "supplier, launch and field quality"})
    for x in out:
        if x["parent"] == q["id"] and x["view"] in ("supplier_quality", "launch_quality", "field_quality"): x["parent"] = q["id"] + "-MFG"
    out = [x for x in out if not (x["parent"] == q["id"] and x["view"] == "design_quality" and x["id"] != q["id"] + "-DESIGN")]
    return out

FIXED_DEPARTMENTS = list(schema.DEPARTMENTS.keys())

def enforce_fixed(structure: list[dict]) -> list[dict]:
    """Top-level units are the platform's fixed departments; organizations add, rename and nest sub-units under them."""
    defaults = {u["name"]: u for u in default_structure() if u["parent"] is None}
    by_name = {u["name"]: u for u in structure if not u.get("parent")}
    out = []
    for d in FIXED_DEPARTMENTS:
        u = by_name.get(d) or defaults[d]; out.append({**u, "parent": None, "fixed": True})
    ids = {u["id"] for u in out}
    for u in structure:
        if u.get("parent"): out.append({**u, "fixed": False})
        elif u["name"] not in defaults: out.append({**u, "parent": out[0]["id"], "fixed": False})   # a stray top-level unit becomes a sub-unit of Engineering
    return out

def unit_index(org: dict) -> dict:
    return {u["id"]: u for u in org.get("structure", [])}

def unit_path(org: dict, uid: str | None) -> list[str]:
    idx = unit_index(org); out = []
    while uid and uid in idx and len(out) < 8: out.insert(0, idx[uid]["name"]); uid = idx[uid].get("parent")
    return out

def view_of(org: dict, team: dict) -> str:
    """The built-in view for a team: its own focus, else the nearest ancestor unit's view."""
    if team.get("focus"): return team["focus"]
    idx = unit_index(org); uid = team.get("unit")
    while uid and uid in idx:
        if idx[uid].get("view"): return idx[uid]["view"]
        uid = idx[uid].get("parent")
    return ""

def default(tenant: str) -> dict:
    t = PDP.template("stage_gate") or {"phases": [], "gates": [], "deliverables": []}
    return {"name": tenant, "created": time.time(), "process": {"template": "stage_gate", "name": t.get("name", ""), "phases": t["phases"], "gates": t["gates"], "deliverables": t["deliverables"], "spacing_days": 45},
            "teams": [{"id": "TM-SE", "name": "Systems engineering", "kind": "functional", "focus": "systems"}, {"id": "TM-REL", "name": "Reliability", "kind": "functional", "focus": "reliability"},
                      {"id": "TM-QA", "name": "Quality", "kind": "functional", "focus": "quality"}, {"id": "TM-DQ", "name": "Design quality", "kind": "functional", "focus": "design_quality"}, {"id": "TM-SQ", "name": "Supplier quality", "kind": "functional", "focus": "supplier_quality"}, {"id": "TM-LQ", "name": "Launch quality", "kind": "functional", "focus": "launch_quality"}, {"id": "TM-FQ", "name": "Field quality", "kind": "functional", "focus": "field_quality"}, {"id": "TM-COMP", "name": "Regulatory compliance", "kind": "functional", "focus": "compliance"}, {"id": "TM-ID", "name": "Design studio", "kind": "functional", "focus": "industrial design"}, {"id": "TM-TEST", "name": "Test", "kind": "functional", "focus": "test"},
                      {"id": "TM-MFG", "name": "Manufacturing", "kind": "functional", "focus": "manufacturing"}, {"id": "TM-SC", "name": "Supply chain", "kind": "functional", "focus": "sourcing"}, {"id": "TM-PM", "name": "Program", "kind": "functional", "focus": "program"},
                      {"id": "TM-SVC", "name": "Service", "kind": "functional", "focus": "service"}, {"id": "TM-MKT", "name": "Marketing", "kind": "functional", "focus": "marketing"}, {"id": "TM-SALES", "name": "Sales", "kind": "functional", "focus": "sales"},
                      {"id": "TM-FIN", "name": "Finance", "kind": "functional", "focus": "finance"}, {"id": "TM-HR", "name": "People", "kind": "functional", "focus": "hr"}, {"id": "TM-FAC", "name": "Facilities", "kind": "functional", "focus": "facilities"}, {"id": "TM-LEGAL", "name": "Legal", "kind": "functional", "focus": "legal"}, {"id": "TM-PROC", "name": "Procurement", "kind": "functional", "focus": "procurement"}, {"id": "TM-IND", "name": "Industrialization", "kind": "functional", "focus": "industrialization"}, {"id": "TM-LOG", "name": "Logistics", "kind": "functional", "focus": "logistics"}],
            "structure": default_structure(), "members": [], "tools": [{"id": x["id"], "enabled": x["default"], "config": x.get("config", {})} for x in TOOLS],
            "policy": {"auto_apply_kinds": ["fm_assessments", "work_items", "notes", "tables"], "require_review_kinds": ["requirements", "interfaces", "gates", "parts"]}, "focus_options": TEAM_FOCUS}

def load(data_root: str, tenant: str) -> dict:
    p = path(data_root)
    if os.path.exists(p): o = yaml.safe_load(open(p)) or {}
    else: o = {}
    d = default(tenant); d.update({k: v for k, v in o.items() if v is not None}); d["focus_options"] = TEAM_FOCUS; d["views"] = VIEWS; d["departments"] = schema.DEPARTMENTS; d["quality_halves"] = schema.QUALITY_HALVES;
    d["structure"] = enforce_fixed(d.get("structure") or default_structure())
    # teams without a unit are placed under the unit whose view equals their focus
    by_view = {u["view"]: u["id"] for u in d["structure"] if u.get("view")}
    for t in d.get("teams", []):
        if not t.get("unit") and t.get("focus") in by_view: t["unit"] = by_view[t["focus"]]
    d["tool_catalog"] = TOOLS; d["roles"] = ROLES; d["integration_coverage"] = integration_coverage()
    # process variants: a multi-product organization keeps several (platform, derivative, accessory…); `process` is the default one
    if not d.get("processes"): d["processes"] = [{"id": "default", **d["process"]}]
    if not any(x.get("id") == d.get("default_process", "default") for x in d["processes"]): d["default_process"] = d["processes"][0]["id"]
    d.setdefault("default_process", "default")
    d["process"] = next(x for x in d["processes"] if x["id"] == d["default_process"])
    return d

def process_variant(org: dict, vid: str | None) -> dict:
    return next((x for x in org.get("processes", []) if x.get("id") == vid), None) or org["process"]

def save(data_root: str, org: dict) -> dict:
    os.makedirs(os.path.dirname(path(data_root)), exist_ok=True)
    keep = {k: org.get(k) for k in ("name", "created", "processes", "default_process", "structure", "teams", "members", "tools", "policy")}
    if not keep.get("processes"): keep["processes"] = [{"id": "default", **(org.get("process") or {})}]
    keep["process"] = next((x for x in keep["processes"] if x["id"] == keep.get("default_process")), keep["processes"][0])
    yaml.safe_dump(keep, open(path(data_root), "w"), sort_keys=False, allow_unicode=True); return keep

def apply_ops(org: dict, m: dict, start_date: str, variant: str | None = None, only: set | None = None) -> list[dict]:
    """patch ops that install the organization's teams (with members by email) and process into a project.
    `only` restricts to a set of element ids (re-sync of chosen items); `variant` picks a process variant."""
    ops = []
    members_of = {}
    for u in org.get("members", []):
        for t in u.get("teams", []): members_of.setdefault(t, []).append(u["email"])
    for t in org.get("teams", []):
        v = {"name": t["name"], "kind": t.get("kind", "functional"), "focus": t.get("focus") or view_of(org, t), "unit": t.get("unit"), "unit_path": unit_path(org, t.get("unit")), "discipline": t.get("discipline", ""), "lead": t.get("lead", ""), "members": sorted(set(members_of.get(t["id"], [])) | set(m.get("teams", {}).get(t["id"], {}).get("members", [])))}
        if t.get("kind") == "subsystem": v.update(parts=[p for p in t.get("parts", []) if p in m["parts"]], lcs=[l for l in t.get("lcs", []) if l in m["logical_components"]], moes=[x for x in t.get("moes", []) if x in m["moes"]])
        ops.append({"op": "update" if t["id"] in m.get("teams", {}) else "add", "kind": "teams", "id": t["id"], "value": v})
    pr = process_variant(org, variant) or {}
    if pr.get("phases"): ops += PDP.apply_ops(m, {"phases": pr["phases"], "gates": pr["gates"], "deliverables": pr["deliverables"]}, start_date, int(pr.get("spacing_days", 45)))
    if only is not None: ops = [o for o in ops if o["id"] in only]
    return ops

# ---- tailoring: how a project's process differs from the organization's variant it was taken from
_FIELDS = {"phases": ("name", "order", "stage", "gate"), "gates": ("exit",), "deliverables": ("name", "gate", "team", "team_kind", "focus", "check", "required")}
def tailoring(org: dict, m: dict) -> dict:
    src = (m.get("program") or {}).get("pdp_source") or {}
    pr = process_variant(org, src.get("variant"))
    out = {"variant": pr.get("id", "default"), "variant_name": pr.get("name", ""), "applied": src.get("applied"), "items": [], "removed": [], "summary": {}}
    for kind in ("phases", "gates", "deliverables"):
        org_items = {x["id"]: x for x in pr.get(kind, [])}; proj = m.get(kind, {})
        for i, v in proj.items():
            if kind == "gates" and i not in org_items and not any(p.get("gate") == i for p in m.get("phases", {}).values()) and v.get("phase") is None:
                continue   # project gates outside the process (e.g. engineering builds) are not tailoring
            if i not in org_items: st = "added"
            else:
                o = org_items[i]
                norm = lambda d, f: (d.get(f, True) if f == "required" else (d.get(f) if d.get(f) not in ("", None, {}) else None))
                diff = [f for f in _FIELDS[kind] if norm(v, f) != norm(o, f)]
                st = "tailored" if diff else "inherited"
            if kind == "deliverables" and v.get("waived"): st = "waived"
            out["items"].append({"kind": kind, "id": i, "name": v.get("name") or v.get("exit", "")[:60], "status": st, "diff": diff if st == "tailored" else [], "waived": v.get("waived") if st == "waived" else None, "org": org_items.get(i)})
        for i, o in org_items.items():
            if i not in proj: out["removed"].append({"kind": kind, "id": i, "name": o.get("name") or o.get("exit", "")[:60]})
    for st in ("inherited", "tailored", "added", "waived"): out["summary"][st] = len([x for x in out["items"] if x["status"] == st])
    out["summary"]["removed"] = len(out["removed"])
    return out

def member_teams(org: dict, email: str) -> list[str]:
    e = (email or "").lower()
    return [t for u in org.get("members", []) if u.get("email", "").lower() == e for t in u.get("teams", [])]

def role_of(org: dict, email: str) -> str:
    e = (email or "").lower()
    for u in org.get("members", []):
        if u.get("email", "").lower() == e: return u.get("role", "engineer")
    return "admin" if not org.get("members") else "viewer"   # first users before anyone is listed are admins
