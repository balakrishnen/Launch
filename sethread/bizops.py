"""Business functions derived from the model, beyond the engineering artifacts.

  sop(m)         S&OP rough-cut capacity: demand by year (meta.business.case.ramp) against line capacity (bottleneck process
                 step: cycle_s / parallel stations, shifts × hours × OEE) and tool capacity (tooling.capacity_per_week).
                 Names the constraint and the year it binds.
  org_design(m)  Conway check: the interfaces between parts owned by different teams are the conversations the organisation
                 has to sustain. Counts cross-team interfaces per team pair, flags pairs with many interfaces and no shared
                 lead or review, and parts with no owning team.
  coverage(m)    every business function (MBA core taxonomy: accounting, finance, marketing, sales, operations and supply
                 chain, strategy, decisions, people and org design, service, legal and society, economy) with what the model
                 already supplies, which Launch artifacts serve it, and the open gaps."""
from __future__ import annotations
from collections import defaultdict

def _case(m):
    from .bizcase import _case as C
    return C(m)

def sop(m) -> dict:
    c = _case(m); shifts = float(c.get("shifts", 2)); hours = float(c.get("hours_per_shift", 7.5)); days = float(c.get("days_per_year", 250)); oee = float(c.get("oee", 0.75))
    avail = shifts * hours * 3600 * days * oee
    steps = [s for s in m.get("process_steps", {}).values() if s.get("cycle_s")]
    line = []
    for k, s in m.get("process_steps", {}).items():
        if not s.get("cycle_s"): continue
        eff = float(s["cycle_s"]) / max(1, int(s.get("parallel") or 1)); line.append({"step": k, "name": s.get("name"), "station": s.get("station"), "cycle_s": s["cycle_s"], "parallel": int(s.get("parallel") or 1), "takt_s": eff, "capacity": avail / eff})
    line.sort(key=lambda x: -x["takt_s"])
    tools = []
    for k, t in m.get("tooling", {}).items():
        if t.get("capacity_per_week"): tools.append({"tool": k, "part": t.get("part"), "capacity": float(t["capacity_per_week"]) * days / 5, "status": t.get("status", "")})
    tools.sort(key=lambda x: x["capacity"])
    years = []
    for y, d in enumerate(c.get("ramp") or [], 1):
        lc = line[0]["capacity"] if line else None; tc = tools[0]["capacity"] if tools else None
        cap = min(v for v in (lc, tc) if v is not None) if (lc or tc) else None
        bind = None
        if cap is not None and d > cap: bind = f"line ({line[0]['step']} {line[0]['name']})" if cap == lc else f"tool {tools[0]['tool']} ({tools[0]['part']})"
        years.append({"year": y, "demand": d, "line_capacity": lc, "tool_capacity": tc, "utilisation": d / cap if cap else None, "short": max(0.0, d - cap) if cap else None, "constraint": bind})
    return {"line": line, "tools": tools, "years": years, "basis": f"{shifts:g} shifts × {hours:g} h × {days:g} days × OEE {oee:.0%}"}

def org_design(m) -> dict:
    parts = m.get("parts", {}); teams = m.get("teams", {}); owner = {}
    for tk, t in teams.items():
        for p in t.get("parts") or []: owner.setdefault(p, tk)
    def own(p):
        seen = set()
        while p and p not in seen:
            if p in owner: return owner[p]
            seen.add(p); p = (parts.get(p) or {}).get("parent")
        return None
    pairs = defaultdict(list); orphan = set()
    for ik, i in m.get("interfaces", {}).items():
        a, b = i.get("from") or i.get("a") or i.get("source"), i.get("to") or i.get("b") or i.get("target")
        ta, tb = own(a), own(b)
        for p, t in ((a, ta), (b, tb)):
            if p in parts and t is None: orphan.add(p)
        if ta and tb and ta != tb: pairs[tuple(sorted((ta, tb)))].append(ik)
    revs = m.get("reviews", {}); rows = []
    for (ta, tb), ifs in sorted(pairs.items(), key=lambda kv: -len(kv[1])):
        la, lb = teams[ta].get("lead"), teams[tb].get("lead")
        joint = [r for r, v in revs.items() if {ta, tb} <= set(v.get("attendees") or []) or (la and lb and {la, lb} <= set(v.get("attendees") or []))]
        rows.append({"teams": (ta, tb), "names": (teams[ta].get("name"), teams[tb].get("name")), "interfaces": ifs, "joint_reviews": joint, "flag": len(ifs) >= 3 and not joint})
    return {"pairs": rows, "orphan_parts": sorted(orphan), "teams": len(teams)}

# function → (MBA core area, what the model supplies, Launch artifacts/views, gaps). Coverage numbers are computed live.
FUNCTIONS = [
    ("Accounting", "Financial and managerial accounting", ["parts.attrs.cost_usd", "tooling.cost_usd", "process_steps.cycle_s"], ["cost", "unit_economics", "business_case"],
     ["Standard cost per SKU and purchase price variance from received POs", "Capex register and depreciation schedule for tools and test equipment", "Inventory valuation (raw, WIP, finished) from work orders and units"]),
    ("Finance", "Corporate finance, capital budgeting", ["meta.business", "teams", "tooling", "gates"], ["business_case", "business_sensitivity"],
     ["Funding plan and cash runway across gates", "Working capital (inventory days, payables, receivables by channel terms)", "Portfolio NPV across products sharing platform parts"]),
    ("Marketing", "Marketing strategy, pricing, new products, brand", ["needs", "claims", "markets", "regulations"], ["claims", "markets"],
     ["Segments and personas tied to needs and use cases", "Pricing ladder and good/better/best SKU plan as product variants", "Launch plan (PR, content, retail set dates) tied to gates", "Packaging and on-box claims checked against claims substantiation"]),
    ("Sales", "Channel strategy, entrepreneurial selling", ["meta.business.channels", "meta.business.case.channels"], ["unit_economics"],
     ["Retailer line review calendar and sell-in commitments per channel", "Channel terms (margin, MDF, returns, chargebacks) per retailer", "Sell-in vs sell-through forecast feeding S&OP"]),
    ("Supply chain", "Operations management, supply chain strategy", ["suppliers", "quotes", "purchase_orders", "tooling.capacity_per_week", "process_steps"], ["procurement", "avl", "ppm", "sop_capacity", "pfd", "control_plan"],
     ["Monthly S&OP with inventory targets and safety stock", "Landed cost per lane (incoterm, freight, duty, tariff scenarios)", "Second-source and country-of-origin risk"]),
    ("Strategy", "Competitive and technology strategy, platforms", ["landscape (org level)", "products and parts reuse"], ["landscape"],
     ["Platform reuse map: which parts and modules are shared across products", "Competitive benchmark per product (teardown, price, spec)"]),
    ("Decisions", "Decision modeling, data, statistics", ["trade studies", "risks", "test_runs"], ["trades", "risk_register", "business_sensitivity"],
     ["Monte Carlo on the business case using spec distributions from test data"]),
    ("People", "Managing organizations, HR", ["teams.members", "teams.fte", "work_items.owner"], ["staffing"],
     ["Hiring plan by gate (roles needed vs on staff)", "Skills matrix against disciplines the architecture needs", "Load per person from work items vs capacity"]),
    ("Org design", "Strategy and structure", ["teams.parts", "interfaces", "reviews"], ["org_design"],
     ["RACI per deliverable and gate", "Team topology recommendations from interface clustering"]),
    ("Service", "Managing service operations", ["field_events", "fault_trees", "parts"], ["fracas", "capa"],
     ["Service BOM and spare parts list (field-replaceable units)", "Repair and returns process, RMA flow, refurbishment", "Warranty cost forecast from reliability (FTA, test) feeding the business case"]),
    ("Legal and society", "Legal infrastructure, ESG, ethics", ["regulations", "claims", "materials"], ["claims", "markets", "compliance"],
     ["IP register (patents, freedom to operate) tied to parts", "Product carbon footprint and EPR / take-back by market", "Contract register (supply, CM, retailer agreements)"]),
    ("Economy", "Macro and international business", ["meta.business.incoterm", "suppliers.country"], [],
     ["Tariff and FX scenarios on landed cost and margin", "Country-of-origin plan and duty engineering"]),
]

def _has(m, path):
    cur = m; parts = path.split(" ")[0].split(".")
    if parts[0] not in m: return False
    vals = [m[parts[0]]]
    for p in parts[1:]:
        nxt = []
        for v in vals:
            if isinstance(v, dict):
                if p in v: nxt.append(v[p])
                else: nxt += [x[p] for x in v.values() if isinstance(x, dict) and x.get(p) not in (None, "", [], {})]
        vals = nxt
    return any(v not in (None, "", [], {}) for v in vals)

def coverage(m) -> list[dict]:
    from .forms import FORMS
    out = []
    for fn, area, data, arts, gaps in FUNCTIONS:
        have = [d for d in data if _has(m, d) or "(org level)" in d]
        out.append({"function": fn, "area": area, "data": data, "data_present": have, "artifacts": [a for a in arts if a in FORMS], "gaps": gaps})
    return out
