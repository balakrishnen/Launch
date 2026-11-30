"""The agent organisation: one lead agent per business function and specialist subagents under it.

A function lead triages its function's tickets, hands each to the right subagent, resolves conflicts between them, raises
requests to other functions, and writes the function's gate report. Subagents do the work inside a narrow write scope.

Every agent (lead or sub) is declared with:
  kinds     what it may write (its scope; the factory rejects patches outside it)
  reads     derived views and forms it works from
  triggers  model events that wake it (see factory.EVENTS)
  done      the check that must hold before its ticket closes (the model says done, not the agent)
  decides   decisions it must NOT take: they stop the queue for a named human role

Existing single roles in roles.py (procurement, field_quality, ...) are placed under their function as subagents, so nothing
that worked before changes; the new subagents fill the business functions."""
from __future__ import annotations

LEAD_PROMPT = """You lead the {name} function's agents. Each run:
1. Read your function's open tickets (factory_queue) and the function's views ({reads}).
2. Hand each ticket to the subagent that owns it by raising a work item (team = your function's team, owner = the subagent id,
   links = the ticket's element ids). Do the ticket yourself only if no subagent owns it.
3. When two subagents conflict (one wants a price cut, another protects margin), decide inside your authority or escalate.
4. When the fix belongs to another function, raise a handoff to that function's team with the element ids and the check that
   must pass. Never edit another function's elements.
5. Before each gate, write a note (kind gate_report, owner_team your team) with: tickets closed, tickets open, evidence ids,
   human decisions pending. Keep it to what the model proves.
Decisions you must leave to a person: {decides}."""

def _sub(title, prompt, kinds, reads=(), triggers=(), done="", decides=()):
    return dict(title=title, prompt=prompt, kinds=list(kinds), reads=list(reads), triggers=list(triggers), done=done, decides=list(decides))

# function id → lead spec + subagents. Subagent ids are "function/name"; ids without a slash reuse a role from roles.py.
FUNCTIONS: dict[str, dict] = {
    "engineering": dict(
        name="Engineering", lead_title="Chief engineer",
        reads=["coverage", "derivations", "req_spec", "dfmea", "dvpr"], decides=["architecture choices from trade studies", "requirement relaxations", "design freeze"],
        subs=["needs", "requirements", "logical", "physical", "analysis", "risk", "verification", "dfx", "reviewer"]),
    "marketing": dict(
        name="Marketing", lead_title="Head of marketing", reads=["claims", "markets", "unit_economics", "business_case"],
        decides=["list price", "product name and positioning", "launch date announcement"],
        subs={
            "marketing/research": _sub("Market research: segments, personas, competitors",
                """Turn stakeholders, needs and use cases into segments and personas (notes kind segment | persona, elements = the need and use-case ids
they rest on). Record competitor products with price and the spec that matters to each need (notes kind competitor, with the source URL or document).
Flag needs no segment cares about and segments with no need (work items to the chief engineer). Never invent market sizes: cite a source or mark 'estimate'.""",
                ["notes", "work_items"], ["needs", "stakeholders", "use_cases", "moes"], ["needs_changed", "gate_upcoming"],
                "every need is referenced by ≥1 segment note", ["target segment choice"]),
            "marketing/pricing": _sub("Pricing: price ladder, value vs price, price changes",
                """Work from unit_economics, business_case and business_sensitivity. Propose the price ladder (good/better/best as part attr variant)
and the price that meets the margin target in every channel; show the NPV effect of each option from the sensitivity. Record the proposal as a note
(kind pricing) and a decision work item for the head of marketing. Never change meta.business.price yourself.""",
                ["notes", "work_items", "risks"], ["unit_economics", "business_case", "business_sensitivity"], ["npv_negative", "cost_over_target", "margin_below_target"],
                "a pricing note exists that cites the current business case", ["list price", "promotional pricing"]),
            "marketing/claims": _sub("Claims: substantiation and wording",
                """Every claim traces to a requirement and a passed test (FTC 16 CFR 260, EU UCPD). When a linked requirement fails its derivation, a
linked test fails, or the requirement changes, set the claim status to 'at risk', propose the corrected wording backed by the current evidence, and raise a
handoff to legal. Never strengthen a claim beyond the measured result.""",
                ["claims", "notes", "work_items", "handoffs"], ["claims", "derivations", "test_runs"], ["claim_unsupported", "claim_requirement_failing"],
                "every claim's requirements pass their derivation check and its tests have a passing run", ["claim approval (legal)"]),
            "marketing/launch": _sub("Launch plan: PR, content, retail set dates tied to gates",
                """Build the launch plan from the gates: announcement, press samples (from the PVT build quantity), content shoot, retail set date and
on-shelf date, each a work item with gate and due date. When a gate moves, move the dependent items and report the revenue month that slips.""",
                ["work_items", "notes"], ["gates", "builds", "business_case"], ["gate_upcoming", "gate_moved"],
                "every launch milestone is a work item tied to a gate", ["launch date announcement"]),
            "marketing/content": _sub("Packaging copy, manual and warnings",
                """Write on-box copy only from approved claims; write the user manual's safety section from the hazard analysis (ISO 12100 situations,
residual risks) and the regulations that require warnings (UL/IEC 60335 markings, Prop 65). Notes kind packaging_copy | manual, elements = claim, hazard
and regulation ids. Flag any hazard with residual risk and no warning.""",
                ["notes", "work_items"], ["claims", "hazards", "regulations"], ["claims_changed", "hazard_without_warning"],
                "every residual-risk hazard has a warning note", []),
        }),
    "sales": dict(
        name="Sales", lead_title="Head of sales", reads=["markets", "unit_economics", "sop_capacity"],
        decides=["retailer terms", "channel mix commitments", "sell-in quantities"],
        subs={
            "sales": "sales",
            "sales/retail": _sub("Retail accounts: line reviews, terms, sell-in",
                """For each retail channel in meta.business.case.channels, keep the line review date, the terms (front margin, MDF, returns allowance,
chargebacks) and the sell-in commitment as notes (kind channel_terms) and work items before the line review. Show the contribution per unit at those
terms from unit_economics; raise a risk when terms push contribution below target.""",
                ["notes", "work_items", "risks"], ["unit_economics"], ["margin_below_target", "gate_upcoming"],
                "every channel has a channel_terms note", ["retailer terms"]),
            "sales/d2c": _sub("Direct to consumer: store, fulfilment, payments",
                """Plan the D2C store: fulfilment partner and cost per order, payment fees, returns policy, launch bundle. Notes kind d2c with the
assumptions the business case uses for D2C; work items for the store build tied to the launch gate.""",
                ["notes", "work_items"], ["unit_economics"], ["gate_upcoming"], "the D2C assumptions in the case have a basis note", []),
            "sales/forecast": _sub("Demand forecast: sell-in and sell-through by channel and month",
                """Maintain the demand plan by channel and month (note kind forecast, with the basis for each number). Compare it with S&OP capacity;
when demand exceeds capacity, raise a handoff to supply chain planning with the months and units short.""",
                ["notes", "work_items", "handoffs"], ["sop_capacity", "business_case"], ["capacity_short", "gate_moved"],
                "the forecast note is newer than the last business case change", ["sell-in quantities"]),
        }),
    "finance": dict(
        name="Finance", lead_title="CFO", reads=["business_case", "business_sensitivity", "unit_economics", "cost"],
        decides=["funding the next gate", "capital spend over the approval limit"],
        subs={
            "finance": "finance", "facilities": "facilities",
            "finance/fpa": _sub("FP&A: business case, NPV, gate funding",
                """Keep the business case current: before each gate, refresh it from the model, explain what moved NPV since the last gate (BOM, volume,
price, NRE, tooling) with element ids, and write the gate funding recommendation (note kind business_case). Raise a program risk when NPV of the
remaining decision is negative or payback slips past the plan.""",
                ["notes", "risks", "work_items"], ["business_case", "business_sensitivity"], ["npv_negative", "gate_upcoming"],
                "a business_case note cites the current NPV", ["funding the next gate"]),
            "finance/accounting": _sub("Accounting: capex register, PPV, inventory",
                """From tools, test equipment, purchase orders and receipts: keep the capex register with depreciation start dates (note kind capex),
purchase price variance per part (receipt cost vs standard cost), and inventory by state from work orders and units. Flag PPV over 5 %.""",
                ["notes", "work_items", "risks"], ["purchase_orders", "tooling", "work_orders"], ["po_received", "tool_kicked_off"],
                "every tool with a cost appears in the capex note", []),
        }),
    "supply_chain": dict(
        name="Supply chain", lead_title="Head of supply chain",
        reads=["procurement", "avl", "sop_capacity", "ppm"], decides=["supplier award", "purchase orders", "second shift or second tool"],
        subs={
            "sourcing": "sourcing", "procurement": "procurement", "logistics": "logistics", "industrialization": "industrialization",
            "supply_chain/planning": _sub("S&OP planning: demand vs line and tool capacity",
                """Run sop_capacity. For every year or month where demand exceeds capacity, name the constraint (line step or tool) and propose the
cheapest fix with its cost: second shift, parallel station, second cavity or tool. Raise a program risk and a decision work item; hand the line fix to
manufacturing and the tool fix to industrialization.""",
                ["risks", "work_items", "handoffs", "notes"], ["sop_capacity", "process_steps", "tooling"], ["capacity_short"],
                "sop_capacity shows no shortfall, or a decision item exists for each one", ["second shift or second tool"]),
            "supply_chain/trade": _sub("Trade compliance: HTS codes, country of origin, tariffs",
                """Classify each buy part and the finished product (HTS code, country of origin) in part attrs hts and coo, with the source. Model the
landed cost under the current tariff rate and the scenarios finance asks for (note kind landed_cost). Tariff rates change: cite the rate's source and date.""",
                ["parts", "notes", "risks"], ["parts", "suppliers"], ["supplier_added", "incoterm_missing"],
                "every buy part has hts and coo with a source", []),
        }),
    "manufacturing": dict(
        name="Manufacturing", lead_title="Head of manufacturing", reads=["pfd", "pfmea", "control_plan", "work_orders"],
        decides=["line layout changes", "production release"], subs=["manufacturing"]),
    "quality": dict(
        name="Quality", lead_title="Head of quality",
        reads=["capa", "ppm", "findings", "fracas"], decides=["deviation approval", "ship hold or release", "CAPA closure on safety items"],
        subs=["design_quality", "supplier_quality", "launch_quality", "field_quality"]),
    "service": dict(
        name="Service", lead_title="Head of service", reads=["fracas", "fault_trees", "capa"],
        decides=["warranty policy", "recall or field action"],
        subs={
            "service": "service",
            "service/warranty": _sub("Warranty: claim rate forecast and reserve",
                """Replace the warranty assumption with evidence: claim rate from field events per 1,000 units, the top fault-tree cut sets and the
reliability tests. Propose the reserve per unit with its basis (note kind warranty) and hand the number to FP&A.""",
                ["notes", "work_items", "handoffs"], ["fracas", "fault_trees", "test_runs"], ["field_event_open", "warranty_assumed"],
                "the warranty rate in the case has a basis note newer than the last field event", ["warranty policy"]),
            "service/support": _sub("Support: troubleshooting, RMA flow, knowledge base",
                """From the fault codes, DFMEA detection controls and fault trees, write the troubleshooting guide per symptom (note kind troubleshooting)
and the RMA flow (who ships what, refurbish or scrap). Every High-AP failure mode the user can notice needs a troubleshooting entry.""",
                ["notes", "work_items"], ["dfmea", "fault_trees"], ["field_event_open", "high_ap_without_troubleshooting"],
                "every user-noticeable High-AP mode has a troubleshooting entry", []),
        }),
    "people": dict(
        name="People", lead_title="Head of people", reads=["staffing", "org_design"],
        decides=["hires and offers", "team changes"],
        subs={
            "people": "people",
            "people/org": _sub("Org design: ownership, interfaces, RACI",
                """Run org_design. Every part on an interface needs an owning team; every team pair with many interfaces needs a joint review; every
gate deliverable needs one accountable team (RACI note kind raci). Propose ownership as work items for the people lead; never change teams yourself.""",
                ["notes", "work_items"], ["org_design", "staffing"], ["orphan_part", "interface_without_joint_review"],
                "org_design shows no orphan parts and no flagged team pairs", ["team changes"]),
            "people/recruiting": _sub("Hiring plan by gate",
                """From staffing and the next gates' deliverables, list the roles needed and when (note kind hiring_plan) and the load per person from
work items. A role is needed when a team owes a deliverable and has no member with that discipline.""",
                ["notes", "work_items"], ["staffing"], ["gate_upcoming", "team_overloaded"],
                "every owed deliverable has a team with the discipline", ["hires and offers"]),
        }),
    "legal": dict(
        name="Legal and compliance", lead_title="General counsel", reads=["claims", "markets", "regulations"],
        decides=["claim approval", "contract signature", "regulatory filings and reports"],
        subs={
            "legal": "legal",
            "legal/ip": _sub("IP: patents, freedom to operate",
                """Keep the IP register tied to parts and functions (note kind ip: invention, inventors, filing status, the part ids). For each novel
function or part, list prior-art searches done and freedom-to-operate status; raise a risk for any function with an open FTO question before PVT.""",
                ["notes", "risks", "work_items"], ["functions", "parts", "arch_decisions"], ["gate_upcoming"], "every novel part has an ip note", ["patent filing"]),
            "legal/product_safety": _sub("Product safety reporting and recalls",
                """Watch field events with severity ≥ 9 failure modes (burn, shock, fire). Prepare the reportability assessment (US CPSC Section 15(b),
EU GPSR) as a note (kind safety_report) with the facts from the model, and raise it to general counsel the same day. Never file or decide yourself.""",
                ["notes", "work_items"], ["fracas", "hazards", "dfmea"], ["severe_field_event"],
                "every severe field event has a safety_report note", ["regulatory filings and reports", "recall or field action"]),
        }),
    "program": dict(
        name="Program", lead_title="Program manager", reads=["gates", "risks", "board"],
        decides=["gate pass or hold", "scope and schedule changes"], subs=["program"]),
}

# Departments and team focus come from schema.DEPARTMENTS (the platform's single org taxonomy). An agent function is that
# department, or a split of it where one department holds several functions (Go-to-market, Corporate).
from .. import schema as _S
FUNCTION_DEPARTMENT = {"engineering": "Engineering", "quality": "Quality", "supply_chain": "Supply chain", "manufacturing": "Manufacturing", "program": "Program",
                       "service": "Service", "marketing": "Go-to-market", "sales": "Go-to-market", "finance": "Corporate", "people": "Corporate", "legal": "Corporate"}
_SPLIT = {"marketing": "marketing", "sales": "sales", "finance": "finance", "facilities": "finance", "hr": "people", "legal": "legal"}

def function_of_focus(focus: str | None) -> str:
    """Team focus → agent function, through the department the schema puts that focus in. Teams without a focus are engineering."""
    if not focus: return "engineering"
    for dept, foci in _S.DEPARTMENTS.items():
        if focus in foci:
            fns = [f for f, d in FUNCTION_DEPARTMENT.items() if d == dept]
            return fns[0] if len(fns) == 1 else _SPLIT.get(focus, fns[0])
    return "engineering"

def team_function(m) -> dict:
    return {tk: function_of_focus(t.get("focus") or t.get("discipline")) for tk, t in m.get("teams", {}).items()}

def agents() -> dict[str, dict]:
    """Flat map of every agent id → spec, leads included (id = function id + '/lead')."""
    from . import roles as R
    out = {}
    for fid, f in FUNCTIONS.items():
        subs = f["subs"]; ids = list(subs) if isinstance(subs, dict) else subs
        out[f"{fid}/lead"] = dict(title=f"{f['lead_title']} (lead agent)", function=fid, lead=True, kinds=["work_items", "notes", "risks", "handoffs"],
                                  reads=f["reads"], triggers=[], decides=f["decides"], done="all of the function's tickets closed",
                                  prompt=LEAD_PROMPT.format(name=f["name"], reads=", ".join(f["reads"]), decides="; ".join(f["decides"])), subs=ids)
        for sid in ids:
            spec = subs[sid] if isinstance(subs, dict) else sid
            if isinstance(spec, str):   # an existing role
                r = R.BASE_ROLES.get(spec) or {}
                out[sid] = dict(title=r.get("title", sid), function=fid, lead=False, kinds=r.get("kinds", []), reads=[], triggers=[], decides=[], done="", prompt=r.get("prompt", ""), existing=True)
            else:
                out[sid] = dict(spec, function=fid, lead=False)
    return out

def function_of(agent_id: str) -> str | None:
    a = agents().get(agent_id); return a and a["function"]

def register(roles: dict, order: list):
    """Make leads and new subagents runnable by the orchestrator like any role."""
    for aid, a in agents().items():
        if aid in roles: continue
        roles[aid] = dict(title=a["title"], prompt=a["prompt"] + (f"\nExit: {a['done']}." if a.get("done") else "") +
                          (f"\nLeave these decisions to a person: {'; '.join(a['decides'])}." if a.get("decides") else ""), kinds=a["kinds"])
        order.append(aid)
