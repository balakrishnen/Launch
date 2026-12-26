"""Market landscape: the companies, products and research reviewed while building Launch (products and startups only; training providers are out of scope) (Settings › Landscape, admins).
Each entry records what it is, why it matters to Launch, the stance we take (compete / partner / learn / watch) and the roadmap
items it produced, so a later conversation can reference it instead of re-reading the source."""
import os, time, yaml

CATEGORIES = ["competitor", "prospect", "partner candidate", "adjacent", "incumbent", "research", "standard", "event", "person", "technology"]
STANCES = ["compete", "partner", "learn", "watch", "integrate"]

SEED = [
    dict(id="LS-01", name="Leo AI", url="https://www.getleo.ai/", category="partner candidate", stance="partner",
         what="CAD-side agent for mechanical teams: text/image to parametric parts and assemblies, Inspector design review on STEP (geometry, tolerances, GD&T, company standards), part search over PLM and 120M vendor parts, cited calculations. Claims a Large Mechanical Model trained on 3D CAD; CAD-agnostic (SOLIDWORKS, NX, Creo, Onshape, Fusion, Teamcenter, Windchill). Per-user annual enterprise pricing. 2026-11-25 post: autonomous motion (NVIDIA Newton), FEA verified on 185 NAFEMS/textbook cases, thermal, DFM/DFA and auto-fix loop ('Ansys is dead').",
         relevance="Owns geometry inside one engineer's CAD session; Launch owns the program graph. Launch should define what 'passes' means (requirements, CDAs, FMEA) and record Leo's results as evidence.",
         roadmap=["RM-40", "RM-41", "RM-42", "RM-37"], first_seen="2026-11-25", last_seen="2026-11-25", sources=["https://www.getleo.ai/", "LinkedIn launch post 2026-11-25 (Moti Moravia, co-founder and CTO)"],
         notes="Reaction to the 'Ansys is dead' post (2026-11-25), from simulation practitioners (Blue Origin, Constellium, ECM Space, ANSYS consultants): NAFEMS cases are a prerequisite, not real workflows; Ansys is bought for edge cases (anisotropic single-crystal blades, temperature-dependent viscoplasticity, turbomachinery, explicit rupture dynamics, DEM) and for its proven, supported codes; software cost is a small share of project cost; the 'dead' framing hurt the brand. The CTO's replies narrowed the claim: Ansys stays for advanced cases; Leo's edge is setting up large assemblies (every screw, weldment, connection and boundary condition) in minutes instead of days, works on existing SOLIDWORKS or STEP assemblies, live for all Leo users, full verification report 'soon'. Read: Leo targets routine design-engineer analysis, not the analyst seat. Launch angle holds: the market distrusts unverified automated analysis, which is the gap RM-37 (verification evidence per method) and RM-33 (hard-constraint gate) fill."),
    dict(id="LS-02", name="Neural Concept", url="https://www.neuralconcept.com/", category="adjacent", stance="learn",
         what="AI surrogates and an agentic design loop (brief, size, shape, check, evaluate, correct) inside the customer's CAD/CFD; Design Copilot UI; Evolving Design Space plus Bayesian optimisation. Vendor-reported cases: hydropower turbine +0.6 pt efficiency, bid in half the time; MAHLE blower 14% more efficient, 2.9 dB quieter; axial fan brief of 1,105 sourced facts from a one-line request; over 96% of designs assessed without CFD.",
         relevance="Deep in one physics domain where Launch is wide across the program. Validates check-before-simulate and fidelity ladders; source of the sourced-brief idea.",
         roadmap=["RM-36", "RM-37", "RM-38", "RM-39"], first_seen="2026-11-25", last_seen="2026-11-25", sources=["https://www.neuralconcept.com/industry-stories/agentic-engineering-design-turbomachinery-case-studies"]),
    dict(id="LS-03", name="PLE benchmark (Google Cloud AI Research)", url="https://arxiv.org/pdf/2610.30537", category="research", stance="learn",
         what="Physical-Engineering's Last Exam: 85 long-horizon tasks (electrical, mechanical, civil, structural) producing billable deliverables from messy corpora in MCP sandboxes; expert pool from Mercor. Best: Claude Opus 5.5 in Claude Code 50.6% at about $17 per task; mechanical 40.5%. Deliverables meet about 91% of constraints but only 41% meet every hard constraint. Model spread about 50 points vs harness spread about 3.",
         relevance="Evidence for hard-constraint gates on agent output and for a Launch-Bench; harness alone is not a moat. Does not cover MBSE, FMEA or the hardware life cycle: an opening for the INCOSE paper.",
         roadmap=["RM-32", "RM-33", "RM-34", "RM-35"], first_seen="2026-11-23", last_seen="2026-11-23", sources=["https://arxiv.org/pdf/2610.30537"]),
    dict(id="LS-04", name="Violet Labs", url="https://www.violetlabs.com/", category="competitor", stance="compete",
         what="Hardware engineering data platform and single source of truth across PLM, MES, ERP, purchasing and test. Rule-based sync of part data between tools (e.g. only Released parts; Teamcenter, Windchill, SolidWorks PDM, ION, NetSuite, Acumatica); Build Velocity (every BOM part with PLM, test and purchasing data: clear-to-build, three-way match); hardware data ontology with unit normalisation; parameters live-linked to data that drive tests and scripts; math-aware requirements with live compliance and VCRM; continuous reports; rule-based approvals; filtered notifications to Slack. Data Lab gives one query across the stack. Targets mechanical, supply chain, satellite mission teams and PMs who reference data without authoring licences.",
         relevance="Closest overlap with Launch's graph-plus-query story. Violet connects and syncs the tools a company already has; Launch derives the engineering and business deliverables (FMEA, FTA, DVP&R, control plan, PPAP, business case, gates) from one model and runs agents on it with checks. Violet's strength is connectors: 80+ no-code integrations in 19 categories (CAD electrical and mechanical, data, developer tools, EVM, ERP, MES, MBSE, modelling and simulation, PDM/PLM, project management, purchasing and accounting, QMS, requirements, space, supply chain and inventory, team, testing and operations, work and productivity). Launch covers 11 of the 19 today, mostly through open standards, MCP or by doing the job itself, and lacks PLM/ERP/MES/PM/team connectors (RM-31, RM-64). Drove the clear-to-build view (RM-63) and filtered notifications (RM-64).",
         roadmap=["RM-29", "RM-30", "RM-31", "RM-63", "RM-64"], first_seen="2026-11-22", last_seen="2026-12-01", sources=["https://www.violetlabs.com/blog/introducing-data-lab-one-query-across-your-entire-hardware-stack", "https://docs.violetlabs.com/getting-started/what-is-violet", "https://www.violetlabs.com/integrations"]),
    dict(id="LS-05", name="MOVEdot (moveOS)", url="https://www.movedot.com/", category="adjacent", stance="watch",
         what="Launched moveOS, an operating layer for engineering work with AI agents.",
         relevance="Prompted workflow-style skills, per-organization AI cost controls, customer-cloud deployment and an organization knowledge index. Mentioned in the INCOSE paper.",
         roadmap=["RM-25", "RM-26", "RM-27", "RM-28"], first_seen="2026-11-17", last_seen="2026-11-17", sources=["https://www.movedot.com/blog/introducing-moveos"]),
    dict(id="LS-06", name="Navier AI (Prism)", url="", category="adjacent", stance="learn",
         what="Prism: agents that message each other across roles.",
         relevance="Source of role-to-role work requests between agent threads on the graph.",
         roadmap=["RM-24"], first_seen="2026-11-13", last_seen="2026-11-13", sources=["LinkedIn post 2026-11-13"]),
    dict(id="LS-07", name="nTop", url="https://www.ntop.com/", category="adjacent", stance="learn",
         what="Computational design / implicit modelling; post on ten agents generating design variants.",
         relevance="Prompted organization-owned skills and recorded trade evaluation conditions.",
         roadmap=["RM-21", "RM-22"], first_seen="2026-11-12", last_seen="2026-11-12", sources=["LinkedIn post 2026-11-12"]),
    dict(id="LS-08", name="Autodesk Fusion + Google Gemini (FEA loop)", url="", category="adjacent", stance="integrate",
         what="Demonstration of an LLM driving a closed CAD to FEA loop in Fusion.",
         relevance="Launch sends the simulation brief and records results (record_simulation) rather than running FEA itself.",
         roadmap=["RM-01"], first_seen="2026-11-12", last_seen="2026-11-12", sources=["LinkedIn post 2026-11-12"]),
    dict(id="LS-09", name="Brian Moberley (SysML v2 cookbook)", url="", category="person", stance="learn",
         what="'How to Model Anything in SysML v2': modelling recipes per element kind.",
         relevance="Source of modelling recipes with a coverage check per kind.",
         roadmap=["RM-23"], first_seen="2026-11-12", last_seen="2026-11-12", sources=["LinkedIn post 2026-11-12"]),
    dict(id="LS-10", name="MBSE Insights (MCP servers for SysML v2)", url="https://www.mbseinsights.com/posts/mcp-servers-mbse-agentic-sysml-v2/", category="research", stance="learn",
         what="Article on MCP servers as the agent interface to SysML v2 models.",
         relevance="Supports Launch's MCP server design; cited in the INCOSE IS 2027 paper.",
         roadmap=["RM-13", "RM-15"], first_seen="2026-11-13", last_seen="2026-11-13", sources=["https://www.mbseinsights.com/posts/mcp-servers-mbse-agentic-sysml-v2/"]),
    dict(id="LS-11", name="Confetti", url="https://confetti.build/", category="adjacent", stance="watch",
         what="Reviewed and tried on 2026-11-13 for the INCOSE paper; product summary to be refreshed on the next visit.",
         relevance="Referenced in the paper's related work.", roadmap=[], first_seen="2026-11-13", last_seen="2026-11-13", sources=["https://confetti.build/"]),
    dict(id="LS-12", name="Omniconn / UL Solutions (UL 3115)", url="", category="standard", stance="learn",
         what="Case study of evaluating an AI-enabled product against UL 3115 (AI safety) with UL Solutions.",
         relevance="UL 3115 and the EU AI Act added to Launch's regulations library (triggered by AI functions).",
         roadmap=[], first_seen="2026-11-18", last_seen="2026-11-18", sources=["UL Solutions web case study"]),
    dict(id="LS-13", name="Future of Engineering Summit", url="", category="event", stance="watch",
         what="Industry summit on AI in engineering; recap reviewed.", relevance="Market signal for agentic engineering; contacts and talks to follow up.",
         roadmap=[], first_seen="2026-11-17", last_seen="2026-11-17", sources=["Summit recap"]),
    dict(id="LS-14", name="Bild", url="", category="competitor", stance="compete",
         what="Cloud PDM for hardware teams.", relevance="Benchmark for the agent-first PDM/PLM plan; Launch's part, BOM and ECO kinds overlap.",
         roadmap=["RM-31"], first_seen="2026-10-17", last_seen="2026-10-17", sources=[]),
    dict(id="LS-15", name="Ansys", url="https://www.ansys.com/", category="incumbent", stance="integrate",
         what="Incumbent simulation suite (now part of Synopsys).", relevance="Qualified solver history matters for certification; AI-native solvers are accepted per the fidelity ladder evidence.",
         roadmap=["RM-37"], first_seen="2026-11-25", last_seen="2026-11-25", sources=[]),
    dict(id="LS-16", name="Requirements tools: Jama, IBM DOORS, Siemens Polarion", url="", category="incumbent", stance="integrate",
         what="Incumbent requirements management tools named in SE job descriptions.", relevance="Import/export via OSLC and ReqIF so Launch can sit beside them.",
         roadmap=["RM-06"], first_seen="2026-11-10", last_seen="2026-11-10", sources=[]),
    dict(id="LS-17", name="PLM/ERP: Siemens Teamcenter, Arena, PTC Windchill, SAP", url="", category="incumbent", stance="integrate",
         what="Incumbent PLM and ERP systems of record.", relevance="Read-side ingest so Launch's forms and checks run on real data before replacing anything.",
         roadmap=["RM-11", "RM-31"], first_seen="2026-11-12", last_seen="2026-11-22", sources=[]),
    dict(id="LS-18", name="NVIDIA Newton", url="", category="technology", stance="watch",
         what="Open physics engine; powers Leo's motion simulation.", relevance="Candidate engine behind simulation briefs for motion and load extraction.",
         roadmap=["RM-01"], first_seen="2026-11-25", last_seen="2026-11-25", sources=[]),
]

SEED += [
    dict(id="LS-19", name="OpenBOM (Oleg Shilovitsky)", url="https://www.openbom.com/", category="adjacent", stance="watch",
         what="Cloud BOM and data management for hardware teams; Oleg Shilovitsky (CEO, BeyondPLM blog) is a widely read PLM commentator.",
         relevance="Overlaps Launch's part/BOM/ECO kinds; his commentary is a useful read of how the PLM community receives AI-agent claims (skeptical of Leo's 'Ansys is dead').",
         roadmap=["RM-31"], first_seen="2026-11-25", last_seen="2026-11-25", sources=["Comment on Leo AI post 2026-11-25"]),
    dict(id="LS-20", name="MatAlytics (Dr. Benedikt Engel)", url="", category="adjacent", stance="watch",
         what="Physics-informed AI startup (CEO and co-founder Benedikt Engel); asked whether Leo handles anisotropic, temperature-dependent viscoplastic single-crystal blades.",
         relevance="Material-model depth is where AI-native solvers will be tested; a possible source of material behaviour models for simulation briefs.",
         roadmap=["RM-37"], first_seen="2026-11-25", last_seen="2026-11-25", sources=["Comment on Leo AI post 2026-11-25"]),
]
SEED += [dict(id=i, name=n, url=u, category=c, stance=st, what=w, relevance=r, roadmap=rm, first_seen="2026-11-10", last_seen="2026-11-10", sources=[u] if u else []) for i, n, u, c, st, w, r, rm in [
    ("LS-21", "Flow Engineering", "https://www.flowengineering.com/", "competitor", "compete", "Requirements and systems engineering tool for hardware teams with live engineering values. Dec 2026: founder Pari Singh designed a 5 kN liquid rocket engine with 5 role agents (chief, analysis, design, verification/simulation, plus one) on Flow + Grok + SolidCraft CAD + OpenFOAM, looping overnight until requirements passed; found the agent had run 7 of ~40 tests, all on outdated CAD, until asked to decompose requirements into tests and proof.", "Same thesis as Launch's factory (doer vs checker, requirements as the done contract, role agents). Launch's answer to the 7-of-40 failure is built in: evidence freshness against released changes and CAD/PLM revisions, and the check ladder refuses a pass on stale evidence (RM-67). Next frontier they name: calibrate 0D/1D models from hot-fire data, which Launch's calibration does.", ["RM-67"]),
    ("LS-22", "Dalus", "https://www.dalus.io/", "competitor", "compete", "AI-native MBSE / systems design platform.", "Direct comparison point for agentic MBSE.", ["RM-13"]),
    ("LS-23", "Trace.Space", "", "competitor", "compete", "AI requirements and traceability platform for hardware.", "Overlaps Launch's requirements and trace views.", ["RM-06"]),
    ("LS-24", "Syndeia (Intercax)", "", "adjacent", "integrate", "Digital-thread integration across MBSE, PLM, ALM and simulation tools.", "Integration-layer alternative; Launch keeps the thread in its own graph and connects via OSLC/MCP.", ["RM-06", "RM-31"]),
    ("LS-25", "Nominal", "https://nominal.io/", "adjacent", "watch", "Test and operations data platform for hardware (aerospace, defense).", "Adjacent to TestRUNS/Kanalysis rather than Launch; test evidence would flow into Launch's runs.", ["RM-03"]),
    ("LS-26", "MecAgent", "", "partner candidate", "partner", "CAD-side copilot for mechanical design.", "Same seat as Leo AI; candidate for the CAD-side agent connector.", ["RM-42"]),
    ("LS-27", "CopperPilot", "", "partner candidate", "partner", "Electronics-side (EDA) copilot.", "EDA counterpart to the CAD-side connector; Launch sends the electrical brief and records results.", ["RM-11"]),
]]

SEED += [dict(id="LS-28", name="The Innovation Lab", url="https://theinnovationlab.ai/", category="prospect", stance="watch",
    what="Agentic product design consultancy (UK): one human director, Nathan Imhasly (formerly Innovation Director at Dyson, 16 years in premium consumer devices), plus seventeen specialist AI agents working in parallel on research, design, engineering and documentation. Tiers: Starter (competitor research, 3 to 5 concepts, renders, film, printed model), Builder (working prototype, production-intent CAD, supplier quotes), Delivery (committed manufacturer, NDA supplier onboarding, quote comparison, supplier visit). Concept iterations from £6,000. Tagline 'Human decisions. Machine throughput.' No named clients or case studies.",
    relevance="The operating model Launch is built for: a few humans directing many agents through concept, design, sourcing and manufacturer handoff, in consumer products (our first market). Their agents need a shared system of record with requirements, trades, BOM, quotes and supplier evidence; Launch's graph and gates could be that. Also a signal that small agentic studios may compete with in-house NPI for early-stage hardware.",
    roadmap=["RM-25", "RM-36"], first_seen="2026-11-27", last_seen="2026-11-27", sources=["https://theinnovationlab.ai/"])]
SEED += [dict(id="LS-31", name="Hyperagent (Airtable): teams of AI employees", url="https://www.hyperagent.com/waitlist",
    category="adjacent", stance="learn",
    what="Horizontal platform from Airtable's founder for hiring, managing and collaborating with teams of AI agents ('AI employees'). Agents are hired like people, check in and propose work schedules for approval, work in group chats and calls with hand-offs and approval requests, turn each day's work into a company wiki overnight so new agents start with what the team knows, and are managed through priorities, plain-English rules and one queue for decisions. Persistent agents with skills and memory; freemium, launched Sep 2026; customers are small service businesses, no hardware or engineering focus.",
    relevance="Same management model as Launch's agent factory and operating model (seats, decision queue, cadence), aimed at general business work. What Launch has that it does not: the engineering model as the shared context and the checks that decide done. What to take from it: plain-English rules per seat and agents that learn from their own returned work. Drove RM-66 (seat rules and lessons from returned patches).",
    roadmap=["RM-66"], first_seen="2026-12-15", last_seen="2026-12-15", sources=["https://www.hyperagent.com/waitlist"])]
SEED += [dict(id="LS-32", name="Kelvin: open-source KiCad 10 editor with an agent (MCP) interface", url="https://github.com/hridaya423/kelvin",
    category="tool", stance="integrate",
    what="Rust editor that opens and saves KiCad 10 projects: schematic, board, Gerber, 3D, symbol and footprint views in one window, autorouter, ngspice simulation, DRC/ERC, fabrication outputs, assembly view. Agents work through `kelvin mcp` (stdio, MCP 2025-06-18; default tools open, search, do, render; 690 with --full-tools) or attach to the open app, where a Review mode shows each proposed change for approval and stale writes are refused. `do` runs a JavaScript body over kelvin.* (find, drc, erc, build, apply, fab). Claims 56% fewer agent tokens than KiCad on eight PCB tasks. GPL-3.0, beta 0.2.2 (Dec 2026).",
    relevance="The electrical counterpart of the CAD connectors: Launch reads the board's BOM (by MPN, with reference designators) and DRC/ERC results through Kelvin's MCP server, so electrical parts, their changes and board check failures land in the model and its evidence. GPL is no obstacle: Launch talks to it over MCP as a separate process. Next: the write side, sending a board brief built from the ICD (parts, nets, rails) to kelvin.build.",
    roadmap=["RM-68"], first_seen="2026-12-23", last_seen="2026-12-23", sources=["https://github.com/hridaya423/kelvin"])]
SEED += [dict(id="LS-33", name="Open Maker (Afterlight Engineering): local AI text-to-CAD for 3D printing", url="https://github.com/afterlight-engineering/open-maker",
    category="tool", stance="watch",
    what="Open-source desktop app (Mac/Windows) where Claude Code, Codex, Cursor or an API key writes parametric build123d models: sliders for key sizes, STEP/STL/3MF out, sandboxed execution of AI-written CAD code, versions, exploded views and assembly steps, a tip-over test, a mesh-based printability check (overhangs, bed fit, open edges; no wall thickness or strength), plugins, and an MCP server that hands calls to the running desktop app. AGPL-3.0, beta, first release 24 Dec 2026.",
    relevance="Same CAD kernel Launch already uses (build123d), so it adds an interactive app, not modelling capability. Not a core: two days old, aimed at hobby 3D printing rather than product engineering, desktop-bound MCP, AGPL. Ideas to borrow into Launch's own CAD: sandboxed execution of agent-written CAD code, key dimensions as sliders bound to model attributes, a quick printability check for prototype parts. Revisit as an optional local connector (like Kelvin) if customers ask or it adds engineering checks.",
    roadmap=[], first_seen="2026-12-26", last_seen="2026-12-26", sources=["https://github.com/afterlight-engineering/open-maker", "https://open-maker.app/"])]
SEED += [dict(id="LS-30", name="MathWorks Simulink and Polyspace Agentic Toolkits (TÜV SÜD AI tool classification)", url="https://itbrief.co.uk/story/mathworks-expands-tuv-sud-certification-for-ai-workflows",
    category="incumbent", stance="integrate",
    what="17 Nov 2026: MathWorks extended its TÜV SÜD certification with generic ISO 26262 tool classification guidance for selected AI-assisted workflows (MATLAB, Simulink, Stateflow, System Composer in the IEC Certification Kit). Simulink Agentic Toolkit lets agents read model structure, build and change designs, run simulations, generate tests and link requirements; Polyspace Agentic Toolkit covers code robustness, coding standards and defect detection. Built on MCP, works with Claude Code, Copilot, Codex, Gemini CLI. Engineers stay responsible for validating AI output.",
    relevance="Sets the bar regulated customers will ask Launch to meet: a tool classification (TI, TD, TCL) for each AI-assisted workflow, with evidence. Launch's check ladder is the error-detection argument (TD), and the private benchmark (RM-60) is the evidence. Integration, not competition: Launch owns requirements, architecture, safety analyses and the program; Simulink owns behaviour models and code; both speak MCP. Drove RM-61 (tool classification kit) and RM-62 (Simulink/Polyspace MCP integration).",
    roadmap=["RM-61", "RM-62"], first_seen="2026-12-01", last_seen="2026-12-01", sources=["https://itbrief.co.uk/story/mathworks-expands-tuv-sud-certification-for-ai-workflows"])]
SEED += [dict(id="LS-29", name="syseng-toolkit (Stephen Mock, Seena Vafaee)", url="https://syseng-toolkit.github.io/", category="competitor", stance="compete",
    what="Free, CC BY 4.0 systems engineering templates for small hardware teams in Google Sheets and Excel. Requirements template v1.0.0 (2026-11-25): REQ-### rows with parent flow-down, related links, MoSCoW priority, status (Draft, Needs Review, Accepted, Verified, Obsolete), verification (Test, Design, Analysis, Inspection), rationale and owner; a Check column for missing 'shall', verification or bad links; trace tree, change log with was/now/reason, document release tab and dashboard.",
    relevance="The spreadsheet status quo Launch replaces for small hardware teams. Import is a one-way exit from the sheet: Launch never exports back to spreadsheets. Drove three Launch features: requirement parent flow-down with a trace tree in the requirements spec, suspect links when a parent, need or requirement changes (tests re-run, children reviewed), and a one-step importer that recognizes this template including its change log.",
    roadmap=[], first_seen="2026-11-27", last_seen="2026-11-27", sources=["https://syseng-toolkit.github.io/templates/requirements/"])]

FIELDS = ("id", "name", "url", "category", "stance", "what", "relevance", "roadmap", "first_seen", "last_seen", "sources", "notes")

def path(root): return os.path.join(root, ".org", "landscape.yaml")

def load(root: str) -> dict:
    p = path(root)
    d = (yaml.safe_load(open(p)) or {}) if os.path.exists(p) else {"seeded": time.strftime("%Y-%m-%d")}
    d.setdefault("items", []); have = {x.get("id") for x in d["items"]}
    d["items"] += [dict(x) for x in SEED if x["id"] not in have]
    d["categories"] = CATEGORIES; d["stances"] = STANCES
    return d

def save(root: str, items: list[dict], by: str) -> dict:
    os.makedirs(os.path.dirname(path(root)), exist_ok=True); cur = load(root)
    clean = [{k: it.get(k) for k in FIELDS} for it in items if it.get("id") and it.get("name")]
    yaml.safe_dump({"items": clean, "seeded": cur.get("seeded"), "updated": time.strftime("%Y-%m-%d"), "updated_by": by}, open(path(root), "w"), sort_keys=False, allow_unicode=True)
    return load(root)
