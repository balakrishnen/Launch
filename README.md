# Launch — agentic systems engineering for hardware

**Launch** (package `launch-se`, CLI `launch`, formerly `sethread`) is to a hardware product what a coding agent is to a codebase. You open a terminal in the project
directory and talk to it; it reads and writes the engineering files (CAD scripts, KiCad projects, Modelica/FMUs,
firmware, test results, datasheets), runs the toolchain on your machine, and keeps **one system model** — the digital
thread — under everything it produces. Design documentation, SysML v2, FMEA, verification matrix, certification plan
and the reliability plan are *generated* from that model, never hand-written.

The recent "brief → working prototype" demos (OpenAI's CAD/EDA work with Codex; Anthropic's three Diode-built boards
with Fable 5.2) stop at the files. Their own limitations lists are the same: no electrical validation, no thermal or
antenna sign-off, no certification, no durability, no instrument loop. That gap — requirements, architecture, FMEA,
V&V, certification, traced to every file — is what sethread adds.

## Claude for physical-product engineers, driven by the MBSE graph

The primary interface is the conversation. A project has many **conversations** (Conversations in the sidebar, or the Agent drawer beside any page); each is its own agent session, persisted and shared across the team, and all of them are grounded in the same model graph: the agent reads the elements before answering, cites ids (which the app turns into links), and proposes patches instead of describing changes. Every message carries what the engineer is looking at — the element, form, table or run on screen — so "this" means this. The hero prompt on the project home starts a new conversation; "Review", "Plan a change", "ask the agent to fill this" buttons on every page start one in context.

## What makes Launch different

1. **The agent harness is a product surface, not a prompt.** *Agent harness* in the sidebar shows and sets the policy (which kinds agents may apply on their own, which always need a reviewer and who that is, size limits), the roles, the tools they hold, the skills they consult, and the watchers that run after every applied patch. It is versioned with the project (`.sethread/harness.yaml`).
2. **Graph memory.** The model graph *is* the memory. For every message the harness recalls, for the element on screen and every id mentioned, its record, neighbourhood, the decisions and rationale that produced it, comments, notes, failure modes, test results, impact radius and earlier conversations — and hands that to the agent. The *Memory* tab on every element shows exactly what the agent is handed.
3. **Driven by MBSE.** Every artifact is derived from the model through the ISO 15288 processes; nothing is a free-floating document.
4. **Rich visuals for collaborative, iterative, agile execution.** Board (drag a work item = a patch), Timeline (gates, handoffs, work, results on one axis), Trend (the thread's burndown over revisions), gate readiness, team workspaces, conversations — all live over the same graph.

## Launch is an engineer OS

Not a suite of tools — an operating system for a hardware program. The **kernel** is the system model: one typed, event-sourced, revisioned graph. The only **syscall** is the patch: every change, by a person in a sheet or by an agent, is a patch with author, rationale and sources. **Permissions** are review: apply it yourself or stage it for someone else. **Processes** are the agent roles. The **window manager** is the INCOSE / ISO 15288 life-cycle navigation. **Applications** are the forms and tools (DFMEA, DVP&R, gate readiness, tables, notes, CAD next); they all read and write the kernel through the same syscall, so a BOM table, a failure mode, a test result and a drawing land in one thread with one provenance. **Drivers** are the few connectors worth having because the tool behind them does a deep job: TestRUNS and Kanalysis (results in), DOORS/Jama via OSLC, PLM later. Everything else is cheaper to build on the kernel than to integrate.

## Web app

**Phase 1 of the SaaS architecture is in:** with `DATABASE_URL` set, the model, patches, provenance and baselines live
in Postgres (`dbstore.py`; SQLite for dev and tests), event-sourced: `patches` is the append-only log, `elements` the
materialized current model, `projects.rev` the revision. `launch import <dir…> --database URL` migrates YAML projects
as an import patch; every surface (web, agents, forms, OSLC, MCP) runs unchanged. New endpoints: `/history`,
`/baselines` (name a revision), `/diff/{a}/{b}`; `load(rev)` folds the log for any past revision.
`docker compose up` starts Postgres and Launch together.

`launch serve --data /srv/sethread` runs the multi-project, multi-user service (or `docker compose up`). Users sign in
with a work email (plus an invite code when `SETHREAD_INVITE` is set), land on the project list, and open a project at
`/p/<id>`. Every view has a URL (`/p/ebike#/element/requirements/R-012`, `#/dfmea`, `#/graph/P-CELL`), so a link in a
review comment or a Jira ticket lands on the exact artifact. Patch approvals are recorded under the approving user.
Each project is a directory (`model.yaml`, `docs/`, `out/`, `.sethread/`) under the data root, so it can live in git.

**Single sign-on and provisioning.** Organization › Single sign-on connects an OpenID Connect identity provider (Okta,
Microsoft Entra ID, Google Workspace, Auth0, OneLogin, Ping, Keycloak): authorization code with PKCE, ID token verified
against the issuer's keys, email domains claimed per provider, optionally required for those domains. SCIM 2.0 at
`/scim/v2` (bearer token made on the same page) lets the identity provider add, update and deactivate people; a
deactivated person is signed out at once. New people join Members with the provider's default role, so roles and teams
stay in one list. `SETHREAD_PUBLIC_URL` sets the redirect base behind a proxy; `SETHREAD_ADMINS` names break-glass admins.

**Agent work runs outside the web process.** With a database, conversations, events, queued agent turns and tool
prompts live in it (`runtime.py`). Web processes enqueue and stream the shared event log (browsers can reconnect to any
process); workers claim turns with a lease, renew it while working, and another worker takes over if one dies. Workers
run inside the web process (`SETHREAD_WORKERS`, default 2; 0 = web only) or on their own with `launch worker`, so web
and agent capacity scale separately. Without a database the app keeps the single-process behaviour (`SETHREAD_RUNTIME=db`
turns the runtime on with SQLite in the data folder).

## Standard forms, in the app

Also: **N²** (physical and logical), **ICD index**, **Pugh / weighted trade matrices**, **fault trees** (tabular, top events from safety decisions, IEC 61025), **DRBFM** per architecture decision (built on the impact graph), and **dependency matrices** for any pair of collections.


Engineers judge a tool by whether its tables look like the forms they already sign. The app renders them live from the
model — no Excel export, no second copy:

| View | Format |
|---|---|
| **DFMEA** | AIAG & VDA FMEA Handbook (2019) form: structure analysis (next higher level / focus element / next lower level, merged across the rows of one element, from the part tree), function analysis, failure analysis (FE / FM / FC), risk analysis (S, O, D, **Action Priority**, special characteristic), optimization columns, rating-table anchors on demand |
| **DVP&R** | Design Verification Plan & Report (AIAG APQP): plan and report columns, one row per test, linked requirements and failure modes |
| **VCRM / RTM** | Verification Cross-Reference Matrix (ISO/IEC/IEEE 29148): requirement × verifying test, with realizing functions and allocated parts |
| **Requirements spec** | 29148 attributes: statement, measurable attribute, rationale/source, method, verified-by, disciplines |
| **Hazard register** | Safety-decision functions and S ≥ 9 failure modes with mitigations and verification |

The grid has sticky grouped headers, click-to-sort, a filter box per column, AP quick filters, empty-column hiding and
every id linked to its element page. Cells in the DFMEA and requirements spec are editable in place: **Save** applies
the change as a logged patch under your name; **Stage for review** hands it to a colleague. The agent pane collapses to
give a wide table the full screen. A CSV copy is one click when someone insists on a spreadsheet.

## The app

`sethread/web/dist` is the built frontend (React + TypeScript, Vite; source in `web/app`). It is served at `/app/` by the
same backend, so `pip install -e .` is enough to run it; rebuild with `cd web/app && npm install && npm run build`.
Design: an icon rail, a project tree by OOSEM stage, tabs for open artifacts, a ⌘K command palette that finds any element,
artifact or agent action, an artifact library with type/stage/freshness filters, element pages with Overview / Trace /
Failure modes / Impact / History, the standard forms in a sticky-header grid with inline editing, and the agent as a
drawer that pushes the content rather than covering it, with a review inbox for patches. Light and dark themes.
The single-file UI remains at `/legacy`. A read-only review build (`VITE_REVIEW=1 npm run build`) runs the same app over
a frozen `data.json` for sharing without a backend.

## Whole company, one thread

Launch is built for every stakeholder of a hardware launch — a 1,000-person company shipping a humanoid robot or a smart coffee maker — not only the systems engineers. The model carries the program layer as first-class elements, so each team sees its own forms while the agent keeps them consistent with the engineering thread.

| Stakeholder | What they work in | Model elements |
|---|---|---|
| Product / program management | Lifecycle overview, gate readiness (PDR/CDR/EVT/DVT/PVT/MP), risk register, work items, handoffs board | `gates`, `risks`, `work_items`, `handoffs`, `teams`, `program.stage` |
| Systems engineering | Needs → requirements → logical → physical, N², ICD, trade studies, budgets, impact | the digital thread |
| Mechanical / electrical / firmware | Parts by discipline, interfaces, design decisions, DFMEA rows for their functions | `parts`, `interfaces`, `arch_decisions`, `fmea` |
| Safety / reliability / quality | AIAG-VDA DFMEA, hazard register, FTA, DRBFM, findings log, scorecard | `fmea`, `hazards`, `findings`, `reviews` |
| Manufacturing / NPI | Process flow, PFMEA (process steps × process guide words), control plan | `process_steps`, `fmea` (process), `work_items` |
| Sourcing / supply chain | Approved vendor list, make/buy, supplier risk and lifecycle | `suppliers`, `parts.supplier`, `parts.make_buy` |
| Test / V&V | DVP&R, VCRM, test status and freshness vs. the requirement revision | `tests.status`, `tests.result_rev`, `tests.samples` |
| Field / service / customer quality | FRACAS: field events linked to failure modes, corrective-action work items | `field_events`, `fmea`, `work_items` |
| Reviewers / leadership | Review inbox, convergence state per stage, blocking alerts, comments and @mentions | patches, `reviews`, comments, notifications |

**The app is arranged by the INCOSE SE Handbook / ISO/IEC/IEEE 15288 life cycle.** The sidebar is *stage → technical process → artifacts*: Concept (business or mission analysis; stakeholder needs and requirements definition) → Development (system requirements definition; system architecture definition; design definition; system analysis; implementation; integration; verification) → Production (transition; validation) → Utilization (operation) → Support (maintenance) → Retirement (disposal), with the ISO 15288 technical-management processes (project planning, assessment and control, decision, risk, configuration, information management, measurement, quality assurance) as a cross-cutting group. Every collection and form lives under the process that produces it, and the convergence panel names both the stage and the process the model is currently converging on. Gates are placed by the stage they close (SRR/SDR → Concept, PDR/CDR/TRR/EVT/DVT → Development, PRR/PVT → Production, ORR/SOP → Utilization).

The lifecycle layer (`sethread/lifecycle.py`) computes, from the model alone:

- **Convergence** per stage — how settled Requirements, Architecture, Detailed Design, V&V and Manufacturing are, from change rate and open gaps.
- **Evidence readiness** for the next gate — exit criteria per stage, verification coverage, verification *freshness* (tests whose result predates the requirement's last revision are stale), finding closure, accepted handoffs.
- **Alerts** — stale items whose upstream evolved, stale verification links, blocking conformance findings, required handoffs not yet accepted.
- **Concurrent workflows** — cross-team handoffs and who is waiting on whom; **team workload** — open items per team.

Each team has an agent role (`manufacturing`, `sourcing`, `program`, `field_quality`, plus the engineering roles), and every change any of them proposes lands in the same review inbox as a patch.

## Two front ends, one engine

* **`launch ui <dir>`** (one local project) / **`launch serve --data <root>`** (hosted, many projects and users) — the app most people use. A browser window with three panes: the digital thread on the left
  (OOSEM stages → collections → elements), the artifact in the middle, and the agent chat on the right. Every id anywhere
  is a link; every element page shows its fields, upstream, downstream, failure modes, provenance and an **impact
  analysis** ("if this changes: these requirements, functions, parts, failure modes; these tests must be re-run"). The
  graph view focuses on any element's neighbourhood. Patches arrive as cards in the chat with per-element diffs and the
  coverage delta if approved; Approve / Reject / "Ask for changes" are one click. Shell and file writes stop for a
  permission card; read-only tools do not. Works offline (no CDN), so it can run inside an ITAR network.
* **`launch <dir>`** — the same agent in a terminal, for engineers who prefer it.

## Versus CATIA Magic (Cameo), Flow Engineering and Dalus

CATIA Magic / Cameo Systems Modeler is the incumbent MBSE tool: full SysML, diagram editors, dependency matrices,
relation maps, simulation toolkit, Teamwork Cloud, DOORS sync, report wizard. It is a *drawing and recording* tool —
the engineer builds the model element by element, draws every diagram, writes every requirement, and the FMEA, DVP&R
and ICDs still live in Excel and Word beside it. Flow (flowengineering.com) is the graph-shaped requirements system of
record; Dalus (dalus.io) is Cameo-class SysML v2 with a copilot. Launch's position on each axis:

| | CATIA Magic / Cameo · Dalus · Flow | Launch |
|---|---|---|
| Who builds the model | engineers, element by element, diagram by diagram | the agent, stage by stage (OOSEM), from the PRD, datasheets and standards; engineers review patches |
| Diagrams | hand-drawn, drift from the model | generated from the model, every build, 13 views + SysML v2 text |
| Dependency matrices, relation maps | Cameo's signature features | built in: any kind × any kind matrix, N² (physical and logical), impact panel on every element, graph focused on any element |
| FMEA, DVP&R, ICD, FTA, DRBFM, Pugh, hazard register | Excel beside the model | live forms rendered from the same graph, AIAG-VDA / APQP / 29148 / IEC 61025 layouts, editable in place, every id a link |
| FMEA completeness | whatever the team wrote | functions × guide words + interfaces × guide words + transitions × guide words — every candidate assessed or screened with a reason |
| Impact analysis, budgets | plugins, scripts | graph queries, free, on every element and as agent tools |
| Engineering tools | import/export connectors | the agent runs CadQuery/FreeCAD, KiCad, OpenModelica/FMPy, ngspice, firmware builds on your machine and imports results |
| Collaboration | Teamwork Cloud server, thick client, per-seat licences ($5–15k/seat) | web app, email sign-in, deep links to any artifact, staged patches with provenance, Docker, your model API key |
| Learning curve | weeks of SysML training | type what you want; the model stays correct because patches are validated against the schema and the graph |

What Cameo still does that Launch does not: free-form diagram editing, SysML v1 import, executable state machines /
Cameo Simulation Toolkit, formal SysML v2 API interchange. Diagram editing is deliberately absent
(diagrams are generated); the others are on the roadmap below.

## What makes it the best agentic MBSE platform, measurably

1. **A scorecard the agent cannot argue with.** `quality.py` scores every model deterministically: trace coverage,
   requirement quality (INCOSE Guide to Writing Requirements rules R1–R12: vague terms, escape clauses, compound
   statements, negatives, pronouns, no measurable quantity, no unit, passive voice, TBD), FMEA completeness, High-AP
   test coverage, architecture and verification completeness, provenance. The agent calls `check_requirement` before
   proposing any requirement (≥ 85 or rewrite) and `scorecard` to choose what to work on. `launch eval --min 80` is a
   CI gate, so a model cannot regress. The Scorecard page shows the same numbers and the worst requirements with the
   rule that fired.
2. **Engineering knowledge that compounds.** `library/` ships regulations by product trigger (radio, Li-ion, skin
   contact, mains, e-bike, vehicle, children, …) with the standards and a requirement hint; failure mechanisms by
   discipline with typical causes and controls; standard test methods with default severities. Companies add their
   own under `<project>/library/*.yaml`, merged over the built-ins. Agents use the library as prompts and must still
   tie every item to a real element.
2a. **Engineering correctness, not only traceability.** A model can trace every requirement to a test and still
   predict the wrong physics. `correctness.py` checks the numbers behind the design: one `quantities` collection
   (value, unit, owning element, status assumed/sourced/measured/reviewed, source, optional formula) shared by every
   analysis; units and arithmetic of derived quantities; constraint inputs that disagree with the quantity of the same
   name; constraints with a known evaluator re-run on consistent inputs against their requirements (and stale
   simulations); parts on the load path rated below the load; safety limits that stop a test from reaching its target;
   torque x speed against the power that feeds it; tests that cover only part of a requirement's range; methods that
   cannot show what the requirement asks. `launch correctness [dir]` exits 1 on any critical finding (a CI gate), and
   the Engineering correctness form shows the same findings. The DX-500 example is the acceptance test: the checks
   raise all six errors that two independent reviews found by hand.
2b. **Executable system models and design-space exploration.** A `system_models` entry names the chain of parts
   along a load path; Launch assembles the lumped model from the parts' quantities (roles: inertia, stiffness,
   gear_stiffness, rotor_inertia, ratio), computes every natural mode with what moves in it (the stand or the inside
   of the DUT), the torque response at the sensor and the requirement checks, and exports the same model to Modelica
   with each parameter tagged by its quantity id (runs in OpenModelica when `omc` is installed, opens in Dymola).
   A `design_spaces` entry lists design variables (catalog options with their costs and attributes, or values),
   uncertain quantities swept as scenarios, objectives and requirement constraints. `launch explore` scores every
   design with the system model, keeps the ones that meet the requirements in every scenario, returns the Pareto set,
   a weighted pick among feasible designs, the requirement that blocks an empty space, and what each requirement
   level costs. The options are generated and scored by physics instead of typed in and scored by judgement.
2c. **An independent correctness agent and gates that listen to it.** The `correctness` role reviews the model
   without seeing how it was built: it starts from the rule findings, recomputes key results by a different route,
   questions where driving requirements come from, and writes findings only (no design edits). Unwaived critical
   correctness findings hold every gate (`correctness_critical` exit criterion); a waiver needs a reason and stays on
   record. The Engineering correctness page shows every finding, every quantity with its status badge (assumed,
   sourced, measured, reviewed, derived) and where it is used, the system-model modes and the design-space trade-offs;
   an assumption is promoted by giving its source, as a patch in the provenance log.
2d. **Design of experiments and robust parameter design.** An `experiments` entry names factors and noise factors
   by the quantities they change, so the same experiment runs on the system model before hardware exists and is
   filled with measured results from test runs after. Designs: full and fractional factorials (smallest design of the
   asked resolution, with generators), Plackett-Burman, face-centred central composite, Latin hypercube; noise
   factors form the outer array. Analysis: effects with alias groups and Lenth's significance test, a quadratic
   response surface with its best point, and for robust designs the S/N per control factor, the recommended settings
   (robustness factors by S/N, adjustment factors to reach a nominal target) and a confirmation run on the system
   model. `launch doe`, the Design of experiments form and the agents' `analyse_experiment` tool.
2g. **SysML v2 studio.** `.sysml` files in the project's `sysml/` folder, edited as text or on diagrams, one model.
   - *Language:* an error-recovering parser for the SysML v2 textual notation that reads all 96 example models of the
     OMG SysML-v2-Release and all 58 Systems and Domain Library files with no syntax errors. Names resolve against the
     real standard library (bundled, EPL-2.0): ISQ and SI quantity types, Parts, Ports, Items and the other bases.
   - *Checks as you type:* unknown names, duplicates, typing by the wrong kind, redefinitions of nothing, port
     directions that need a conjugate (~), units that do not match the type (MassValue = 3 [m]), arithmetic that adds
     unlike units.
   - *Requirements evaluated on real values:* every `require constraint` is computed with the subject bound to the part
     that satisfies it, redefinitions winning over defaults, calc defs called (sqrt, min, max, ...). Each requirement
     shows met, not met with the numbers, or the value that is missing.
   - *Views, all eight standard kinds plus requirements:* general (the open package, or the selection and its neighbours),
     interconnection (ports, connections), action flow, state transition, sequence (lifelines and messages; Launch
     scenarios export as interactions), grid (requirements x satisfied by with live status, requirements x verification,
     allocation, N² from connections, attribute values), browser (membership tree with type, multiplicity, value and
     status), geometry (ShapeItems Box, Cylinder, Cone, Sphere, Torus placed by their coordinateFrame Translation and
     Rotation, drawn in 3D), requirements (satisfy and verify with status). Laid out with ELK.
   - *Diagram edits are text edits:* rename (every reference, every file), set an attribute value, add from the
     palette, delete, drag a connection between two ports.
   - *The thread:* `Generate` writes the Launch model out as valid SysML v2 with every id as the short name, quantities
     as typed attributes with units, and measured or predicted values (test runs, system model, simulations, gauge R&R,
     tolerance stacks) on the system so requirements are checked in SysML itself. `Sync` turns text changes back into a
     patch (parts, quantities, requirements, interfaces, functions, states); nothing in Launch is deleted by a sync.
     Launch's correctness findings show on the elements they concern.
   - `launch sysml [--generate] [--sync]`, the SysML v2 studio page and the agents' `sysml` tool (analyze, read,
     write with diagnostics back, generate, sync preview).
2f. **OpenModelica as the 1D modeling environment.** A `modelica_models` entry is either generated from a system
   model (`system_model: SM-01`) or authored (`file: modelica/DX500Enclosure.mo`). Its parameters are bound to
   quantities, it runs over named cases (parameter overrides), its outputs are reduced to metrics (max, min, final,
   mean, max_abs_dev from a reference, after a settling time) and the worst case is checked against requirements.
   The model is built once and run per case with `-override`; parameters omc evaluated at compile time (which it
   would silently ignore at run time) are found in the model's init.xml and get a rebuilt variant instead. Generated
   models are linearized in omc and every natural frequency is checked against Launch's own eigen-analysis
   (`launch sysmodel --run`). A run can be recorded as a `simulations` entry with the quantity values it used; the
   correctness rule `modelica` flags a record whose inputs have since changed and a record that fails its
   requirement. `launch modelica [--record]`, the Modelica page (source editor, parameters from quantities, runs by
   case with plots, the cross-check and FRF overlay) and the agents' `run_modelica` tool. Install with
   `scripts/install_openmodelica.sh` (conda-forge and GitHub only).
   Outputs can also be modal: `agg: stand_mode` (with the DUT-internal inertias named) or `agg: mode` linearizes
   each case in omc and picks the mode by kinetic-energy share, the same rule as Launch's eigen-analysis. A check can
   state its own limit and basis (for a requirement whose text holds more than its attr) and name the cases it
   judges. **Libraries:** `launch modelica --libs [filter]` lists 198 libraries from OpenModelica's package registry
   (`sethread/data/modelica_catalog.json`, rebuilt by `scripts/build_modelica_catalog.py`); `--install NAME[@VERSION]`
   fetches the exact registry commit from GitHub, with every library it uses (MSL 4.1.0 included when needed), into
   `~/.launch/modelica/libraries` and reports its licence; models load libraries from their `uses()` annotation.
   **DX-500 verification set** (example project): MM-03C calibrates the shaft line against RUN-05, MM-03 verifies
   R-05 on the revised line, MM-04 the drivetrain (R-01, R-02, R-14, R-15), MM-05 lockout discharge (R-16), MM-06 the
   linear module (R-23); `docs/dx500_modelica_verification.png`, design change ECO-DX-01 staged for approval.
2e. **Tolerance stacks, reliability and gauge R&R.** A `stacks` entry lists contributors (nominal, tolerance,
   sensitivity, normal or uniform, or a quantity id) against a requirement's limit: worst case, RSS, Monte Carlo
   yield and Cpk, and each contributor's share of the variance. `life_data` fits a Weibull by maximum likelihood with
   suspensions, converts accelerated test time (Arrhenius or inverse power), gives reliability at the mission with a
   likelihood-ratio lower bound and B10, and sizes the demonstration test (Lipson, zero or few failures).
   `msa_studies` runs a crossed gauge R&R by ANOVA (AIAG) with %GRR of tolerance and total variation and distinct
   categories. All three feed the correctness rule `robustness`. `launch stack`, `launch life`, `launch grr`, their
   forms and the agents' `robustness_analysis` tool.
3. **A watcher that works between sessions.** Every approved patch — from the agent, the table, a colleague or an
   OSLC client — triggers a triage: scorecard delta and the top new gaps, posted as a card with a one-click "ask the
   agent to close them". The model is never left silently inconsistent.
4. **Open by standard: OSLC.** Built to talk to IBM DOORS Next and Jama Connect specifically:
   - *DOORS Next / ELM as consumer:* Jazz-style `/oslc/rootservices` (RDF/XML, `jfs:oauth*` and `rm:rmServiceProviders`),
     OAuth 1.0a provider (consumer registration in the Integrations page, request/authorize/access tokens, HMAC-SHA1
     signature check honouring reverse-proxy headers), OSLC 2.0 headers accepted. Flow: ELM *Add Friend* → root services
     URI → paste consumer key/secret → project association → the user clicks Allow once on Launch's authorize page.
   - *Launch as consumer of DOORS Next:* `OSLC_AUTH=jazz` form login (`j_security_check`), `Configuration-Context` for
     global/local configurations, `oslc:nextPage` paging, `jazz_rm:primaryText` → requirement text.
   - *Jama Connect, Codebeamer, Polarion:* HTTP Basic with Launch API tokens, or `OSLC_AUTH=oauth2-client` for Jama's
     REST OAuth; selection and preview dialogs for link pickers.
   - Generic OSLC 3.0: Launch is an OSLC provider for RM, QM, AM and CM (patches are ChangeRequests) and a
   consumer: `/oslc/rootservices`, `/oslc/catalog`, service providers per project with query capabilities, creation
   factories, selection dialogs, resource shapes and compact previews; JSON-LD, Turtle and RDF/XML; `oslc.where`,
   `oslc.searchTerms`, paging; HTTP Basic with per-user API tokens. DOORS Next, Jama, Polarion, Codebeamer or
   Windchill can link to, preview and create Launch elements; Launch pulls their requirements into staged patches
   with origin URIs kept for round trips. Writes through OSLC go through the same validated-patch path and land in
   provenance under the authenticated user.

## How it works

```
┌──────────── engineer in a terminal ────────────┐
│ › design the charger board for the 2S pack     │
│   ⚙ model.model_summary  ⚙ model.list_gaps     │
│   ⚙ model.read_document datasheets/BQ25887.pdf │
│   ⚙ Write elec/charger/charger.kicad_sch       │
│   ⚙ Bash kicad-cli sch export netlist …        │   (asks before shell / writes)
│   ⚙ model.tool_pull kicad elec/charger.net     │
│   ⚙ model.propose_patch  (+ R-041, F18, P-CHG, │
│       IF-12, C-09, 6 FMEA assessments, T-27)   │
│ 2 patches staged — review now?  [diff] y/n/all │
└────────────────────────────────────────────────┘
          │ approve                                   model.yaml  (+ .sethread/provenance.jsonl)
          ▼
   launch build  →  out/sysml/*.sysml · out/views/*.png · out/docs/design_documentation.md (+ .docx)
```

* **Model** — `model.yaml`, 22 collections in OOSEM order: stakeholders, needs, MoEs → actors, use cases, scenarios,
  regulations, requirements → functions, logical components, logical interfaces → parts (with discipline), nodes,
  interfaces, states, transitions, architecture decisions, trades → constraints → tests, gates → FMEA assessments.
  `schema.py` validates fields and references; `derive.py` computes FMEA candidates (functions × guide words,
  interfaces × guide words, transitions × guide words), the verification matrix, certification plan, discipline
  matrix, trace graph and a coverage report with 18 checks.
* **Patches, not edits** — agents and tool imports can only *stage* a patch (ops + rationale + sources). You see a
  diff and approve or reject; approved patches are applied and logged with provenance per element.
* **Agent** — one interactive harness agent (`sethread`), plus eight narrow OOSEM role agents (`/stage <role>`,
  `launch agent <dir> <role|all>`): needs, requirements, logical, physical, analysis, risk, verification, reviewer.
  Built on the Claude Agent SDK; the model tools are an in-process MCP server, so the same tools can be served to
  Claude Code, Cursor or any MCP client with `launch serve-mcp <dir>`.
* **Tool adapters** — `adapters.py`: KiCad netlist ⇄ constraints, CAD BOM CSV ⇄ requirement sheet, STEP, FMU run
  (FMPy) with constraint checks, Modelica parameter record push, ALM CSV/JSON (Jama/Codebeamer shaped), test results
  (TestRUNS-style CSV/JSON), generic MCP adapter, vendor stubs (Onshape, Jama). `toolchain.py` detects what is
  installed (kicad-cli, FreeCAD, CadQuery, omc, FMPy, ngspice, gmsh/CalculiX, PlatformIO, …) and tells the agent.
* **Outputs** — SysML v2 textual packages (needs, use cases, requirements, logical, structure, behavior, states,
  analysis, risk), 13 model-rendered views, OOSEM-ordered design documentation with provenance columns, Word export.

## Launch as an MCP server, and named skills

Launch exposes the graph to any MCP client — Claude (desktop, Code, Cowork), an IDE, another agent — so the same tools the
app's agents use are available where engineers already work. The server runs two ways:

- **Streamable HTTP**, mounted on the web app at `/mcp/`, HTTP Basic `email:token` (the token is at `/api/token` once signed in).
  Claude Code: `claude mcp add --transport http launch https://your-launch/mcp/ --header "Authorization: Basic <base64 email:token>"`.
- **stdio**, for local clients: `launch mcp --data <workspace> [--database postgresql://…] [--tenant t] --user you@company.com`.

Tools (19): `list_projects`, `search`, `element`, `collection`, `form` (any standard form as rows), `coverage`, `procurement_plan`,
`rfq_package`, `quality` (PPM, CAPA, inspections), `trade_studies`, `leading_indicators`, `analytics`, `maturity` (TRL + CDA),
`gates`, `change_impact`, `skills`; writes are `propose_patch` (staged for review in the project inbox — a client never applies a
change itself) and three observation records applied under your name: `record_inspection`, `record_test_run`,
`record_station_result`. Resources: `launch://{pid}/form/{name}`.

**Skills** are packaged, repeatable jobs over the model, in the sense Anthropic uses for its manufacturing skills: each has a trigger,
what it reads, a procedure, what it leaves behind, and the role that runs it (`sethread/skills.py`). The catalog today:
options → trade decision, DFMEA from architecture, EOL test plan, certification & compliance plan, change-order impact,
inspection → CAPA, field-event 8D, supplier PPM review, design-review readiness, RFQ → award, tooling kickoff & T1 plan,
gate readiness review, steering-committee summary, maturity & TRL review, claims substantiation, service & FRU plan, and
"set us up" for a new organization. `GET /api/p/{pid}/skills` says which apply right now and why (open trades, parts without DFMEA,
lots with defects and no CAPA, …); the home page and the Skills page show them; `POST /api/p/{pid}/skill/{id}/run` runs one as its
role in a conversation, scoped to the chosen ids. MCP clients get the same catalog as prompts (`skill_<id>`).

## Install and run

```bash
pip install -e .              # python ≥3.10; needs the `claude` CLI on PATH (Claude Agent SDK)
pip install fmpy cadquery     # optional: simulation / parametric CAD

launch init my-product --name "E-Bike Drive Unit"   # model.yaml + docs/
cp PRD.md datasheets/*.pdf my-product/docs/
launch ui my-product         # web app (opens the browser)
launch my-product            # or: the terminal harness
```

Inside the harness:

```
› read the PRD and set up stakeholders, needs and MoEs
› derive the regulatory context (EU + US, 2.4 GHz radio, Li-ion pack) and write the requirements
› define the logical and physical architecture; the pack is 10S4P 21700, controller is a 3-phase FOC inverter
› /gaps                          # what is still untraced
› /fmea 20                       # unassessed failure-mode candidates
› assess all FMEA candidates for the inverter and the pack interface
› /sync pull kicad elec/controller.net --parent P-CTRL
› write a CadQuery script for the die-cast housing meeting R-012 and IPX6, export STEP, and import the part
› /build --docx                  # SysML + views + design documentation + Word
```

Non-interactive:

```bash
launch check <dir>                      # validation + coverage (exit 1 if gaps)
launch agent <dir> needs|requirements|logical|physical|analysis|risk|verification|reviewer|all [--auto-approve]
launch patches <dir>  ·  launch show <dir> <id>  ·  launch approve|reject <dir> <id…>
launch sync pull|push <dir> <adapter> <path>
launch build <dir> [--docx]
launch serve-mcp <dir>                  # expose model tools over stdio MCP
```

## No Excel, no Word: the office tools live inside the thread

Engineering teams run on spreadsheets and documents. Launch replaces them rather than importing from them forever:

- **Every collection is a sheet.** Requirements, parts, tests, work items, suppliers… open as an editable grid: click a cell, Tab/Enter through rows, add rows, add columns (custom attributes), paste rows straight from a spreadsheet, filter, sort, group, totals. Every edit is a patch with provenance — applied by you, or staged for someone else to approve.
- **Tables** (`tables` kind) are the ad-hoc spreadsheets: trackers, cost rollups, action lists. Columns can be formulas that reach into the model — `qty * unit_cost`, `part(part_id).attrs.mass`, `el('tests', test_id, 'status')`, `sum(cols.ext_cost)`, `days(start, due)` — evaluated by `sethread/tables.py` in a safe expression subset, with totals.
- **Notes** (`notes` kind) are the documents: specs, minutes, decision logs, test reports, written in Markdown in the app; every element id in the text becomes a link and is recorded on the note. The agent can draft or extend them with every claim traceable.
- **Import a spreadsheet once** (`/import`): upload .xlsx/.csv, pick a sheet, map columns to a collection's fields (auto-matched, required fields marked) or keep it as a table; rows land as a reviewable patch.

### Capability roadmap — build, don't integrate

Launch is agentic, so the tools a hardware team needs are built into the thread rather than bolted on; legacy tools are connected only where a company already has data there (OSLC for DOORS/Jama, spreadsheet import for everything else). Planned in-app capabilities, each an agent role plus standard forms:

| Capability | What it replaces | Shape in Launch |
|---|---|---|
| Test execution (TestRUNS-class) | LabVIEW/TestStand sequences, lab notebooks | test procedures as model elements, runs with instrument setup, results written to `tests.result` with the revision verified; EoL and DV share the thread |
| Time-series test analytics (Kanalysis-class) | MATLAB/Excel post-processing | run data attached to tests, limit checks against requirement attributes, trend/capability views, anomalies become findings |
| Simulation | Simulink/Modelica/FEA run outside the thread | FMU co-simulation already tooled (`simulate_fmu`); budgets and derived MoEs recomputed from runs, parameters traced to parts |
| CAD / mechanical | PDM check-in/out, drawings, tolerance stacks | parts carry geometry facts (mass, envelope, materials) from STEP/CAD exports; DFM/DFA and tolerance forms; interfaces get mechanical ICDs |
| Electrical | Altium/ECAD, derating sheets | netlist-derived interfaces, derating and EMC/ESD analysis forms, BOM with AVL |
| Firmware/software | Jira + Git + release notes | software requirements, variants/configurations as a model concept, releases tied to tests and gates |
| Compliance evidence | Shared drives of PDFs | evidence attached per requirement/regulation, certification plan drives the test program |
| Program | MS Project/Asana | gates, work items, handoffs, risks (done) + schedule lanes |

## All-in-one for small teams: native authoring tools

A small hardware team should not need SolidWorks, Altium, Jama, a PLM and six spreadsheets around Launch. So the authoring tools live inside it, built on open-source kernels the agents can drive as code:

- **Native CAD** (`sethread/cad.py`): a part's geometry is build123d code (OpenCascade) kept in the thread as a `cad_models` element. *Build* runs it sandboxed, exports STEP/STL, measures volume, mass (from `density_g_cm3`) and envelope, writes them to the part's attrs, attaches the STEP (role `cad`), and **checks the geometry against the thread** — mass vs `attrs.mass_budget_g`, envelope vs `attrs.envelope_mm`, a declared mating feature (`mates[interface_id]`) for every mechanical interface, and mass/volume requirement attributes. The part page shows the 3D model (three.js), the code, the checks and the downloads. The agent models parts from the **CAD brief** (`cad_brief` → `cad_build` tools) and iterates until the checks pass. Engineers with SolidWorks take the STEP, or hand the same brief to a CAD copilot (MecAgent, Zoo).
- Next on the same pattern: **native EDA** (SKiDL/KiCad: interface items → nets, parts → components, BOM vs AVL, ERC/DRC as watchers), **simulation** (FMU/Modelica, ngspice), and the TestRUNS/Kanalysis loop for test.

## Digital interconnectedness and live SysML v2 diagrams

Every record and every artifact is connected both ways. A record page shows **Appears in** — every form row (DFMEA, DVP&R, DRBFM, ICD, N², AVL…), subsystem scope, table row, note, DfX evidence, deliverable, test result, work item, finding, handoff, file and conversation that carries it — and every form row's ids open their records. And every record and artifact renders a **live SysML v2 diagram** from the model (`sethread/diagrams.py`, Graphviz, SysML v2 notation with «part», «requirement», «action», «state», «verification», «occurrence», and allocate / satisfy / verify / derive / refine dependencies): parts and logical components get an interconnection view (children, ports, connections, allocated actions, satisfied requirements), requirements a requirement view (derive from needs, refine regulations, satisfy by actions and parts, verify by tests, threatened by failure modes), functions an action view, states the state machine, tests a verification view, failure modes a fault chain (cause → mode → effect, detecting tests), subsystem teams a boundary diagram (scope inside, boundary interfaces crossing). Every node is a link. Forms carry a *Show SysML v2 view* filtered to their rows; *SysML v2 diagrams* under System architecture definition shows the whole-artifact views (interconnection, logical, requirements, verification, states, failure network, process, use cases), and each record has a *SysML v2* tab with the textual excerpt. The static review build renders the same DOT with viz.js in the browser.

## Design for X

Fifteen DfX apps, each a guideline set under `sethread/library/dfx/` evaluated against the model: **manufacturing, assembly, testability, reliability, safety, maintainability, service, transportation & packaging, cost, environment & sustainability, EMC & electrical compliance, security, usability & ergonomics, quality, supply chain**. Items are either **automatic** (a coverage key, an attribute share on parts/tests/interfaces, an FMEA severity rule, a regulation present, a test method planned, a requirement type present, a collection size) or **manual**, which a reviewer or the `dfx` agent sets with evidence ids and a justification; a reviewer can also override an automatic result. Review state is the `dfx_reviews` kind, so every status is a patch with a name and date, and scores (pass = 1, partial = ½ over applicable items) are reproducible. *System analysis → Design for X* lists the sets with scores; the organization enables which apply under Tools; a PDP deliverable can require a DfX score (`{"type":"dfx","x":"manufacturing","min":90}`); companies add their own guidelines under `.sethread/dfx/<x>.yaml`.

## Organization: defined once, inherited by every project

*Organization* (from the projects page) is where a company defines itself: its **process** (phases, gates, deliverables — start from a template, tailor in place), its **team catalog** (subsystem and functional teams with kind and focus), its **members** (email, role — admin, program manager, engineer, reviewer, viewer — and team membership), the **tools** it uses (Launch apps to enable, integrations to connect: TestRUNS, Kanalysis, DOORS/Jama via OSLC, PLM, Git, Jira, SSO), and **harness policy defaults**. Stored per tenant (`<data>/.org/org.yaml`). New projects inherit it; existing projects re-apply it as one reviewable patch (teams gain members, process is added or updated, gate dates are kept). Team membership here drives *My team* and reviewer routing in every project; SSO/SCIM will populate members when connected.

## Project tailoring of the organization's process

A multi-product organization keeps several **process variants** (platform, derivative, accessory…) with one default; a project picks one when created and then **tailors** it: edits phases, gates and deliverables, adds its own, removes some, or **waives** a deliverable with a recorded reason, name and date (waived deliverables evaluate as n/a). The project's *Development process* page shows the tailoring against the organization's variant — inherited / tailored (which fields) / added / waived / removed — and lets a project pull organization updates for everything or for single items (reset a tailored item, restore a removed one). The organization's process stays the reference; the project's is the record.

## The company's own product-development process

Every company runs its own PDP with its own degree of systems-engineering rigour. In Launch the PDP is data in the model: **phases** in order, each closed by a **gate**, and **deliverables** owed per team (a named team, every subsystem team, or every team with a focus such as reliability or manufacturing) at each gate. Every deliverable carries a **check the model evaluates** — a coverage key within the team's scope (subsystem DFMEA complete, requirements with tests, boundary ICD populated), attachments of a role on the team's parts (released CAD/schematics), a final note of a kind (PPAP package, signed risk register), a collection minimum (process flow exists), or a test-pass share. *Development process* under Project planning shows the phase track and the **gate × team matrix** with done / partial / missing per deliverable, each linking to its evidence; team workspaces show *our deliverables by gate*; gate readiness folds the deliverables into "ready". Templates under `sethread/library/pdp/`: generic stage-gate, NPI EVT/DVT/PVT/MP, APQP, ISO 15288/INCOSE decision gates — adopt one as a reviewable patch, keep existing gate dates, then tailor (or ask the agent to).

## Two axes of teams: subsystem and functional

Products are organised along two axes, and so is Launch. **Subsystem teams** own a slice of the architecture — a washing machine's wash-system-performance team, a coffee machine's brew-performance team, an EV's BMS or drive-system team. A subsystem team's `teams.parts` / `teams.lcs` name its root parts and logical components; Launch computes the closure: the part subtree, the functions allocated, the requirements realised, the **boundary interfaces** (the subsystem ICD), the failure modes, the tests, the MoEs it is accountable for, and the mass/cost/power rollup. **Functional teams** cut across every subsystem with a `focus` — reliability, quality, safety, compliance, test, manufacturing, sourcing, program — and get the cross-cutting view that focus is made of (all High-AP modes, all open findings, all regulations without requirements…). Both get the same workspace (KPIs, work, records, handoffs, activity); subsystem teams get a *Subsystem* tab, functional teams a *Focus* tab. The agent can propose subsystem teams from the architecture.

## A system of record for every team

Each team has a workspace (`/team/<id>`, and "My team" in the sidebar for members): KPI tiles (open and overdue work, findings, handoffs waiting on them and that they wait for, tests passed, High-AP failure modes on their parts, open risks), what is due next, every record they own by kind as an editable sheet (parts, tests, work items, findings, risks, process steps, suppliers, tables, notes, simulations), the functions, interfaces and requirements that hang off their parts, activity on their records, and the conversations that touched them. Membership is by email on `teams.members` / `teams.lead`. Every element is a record page with fields, upstream/downstream, failure modes, impact, files (CAD, drawings, schematics, reports attached with a role), test results (for tests), comments and history.

## No Excel, no Word: the office layer

Engineers must not need a spreadsheet or a document tool beside Launch. So every collection is an editable sheet (click a cell, add/paste rows, add columns, group, filter — each change is a patch with provenance), and three more things live in the model:

- **Tables** — ad-hoc trackers, rollups and lists with **formula columns** that reach into the model: `qty * unit_cost`, `part(part_id).attrs.mass`, `el('tests', test_id, 'status')`, `sum(cols.ext_cost)`, `if_()`, `days()`. Totals row, grouping, paste from any sheet.
- **Notes** — specs, minutes, decision logs, reports written in-app (Markdown); every element id in the text becomes a link and is recorded on the note.
- **Import spreadsheet** — the migration path: upload the last .xlsx/.csv once, map columns to a collection's fields (or keep it as a table), stage or apply.

Build, don't integrate — for small teams. Launch is agentic, so team tools are easier to build on the kernel than to bolt on, and a small team has nothing to bolt on anyway. Where a company already runs a deep tool, Launch is its best customer instead: **TestRUNS** and **Kanalysis** post results into `POST /api/p/{pid}/runs`; CAD and EDA copilots (MecAgent, CopperPilot) take a brief derived from the graph and return the artifact as an attachment.

## Examples

The projects page has an **Examples** section: shipped product models under `examples/<id>/` (`example.yaml` metadata, `model.yaml` seed, `docs/` source documents) with one-click "Create project from example". Each card says what is seeded, why the product is a good test of the app, what to assess and prompts to try. Seeds leave deliberate gaps for the agents to close.

| Example | Product | Why |
|---|---|---|
| `also-tmb` | [ALSO TM-B](https://ridealso.com/) — pedal-by-wire modular e-bike (Rivian spinout) | software-defined pedal feel, class/country variants in signed config, immobiliser, UL 2849/2271 vs EN 15194, app/cloud dependence |
| `sabi` | Sabi Cap — EEG cap with flexible electrode array | flagship: complete thread through Production, every form populated |
| `ebike` | E-bike drive unit | minimal one-page-PRD seed; watch the agents build the thread |
| `humanoid-actuator` | KA-250 humanoid leg actuator (fictional): frameless PMSM, 15:1 planetary, integrated 48 V GaN drive, EtherCAT, STO/SS1 | electromagnetics, gearing, heat, power electronics, control and functional safety in 2.4 kg; continuous torque misses at 40 °C on EVT; a humanoid falls when torque is removed, so safe stop must crouch first |
| `humanoid-actuator-family` | H1 humanoid body actuators (fictional): all 30 joints (neck, waist, shoulder, elbow, wrist, hip, knee, ankle) from five shared types, three rotary and two linear | joint map from whole-body simulation to actuator types; commonality vs mass and cost (40.6 kg vs 38, $8,649 vs $7,500); arm contact-force limits; roller screws in the ankles |
| `actuator-dyno` | DX-500 modular actuator dynamometer cell (fictional): 600 Nm direct-drive load, torque flange plus back-drive module, quick-change fixtures, 10 kN linear module, containment and safety PLC | test infrastructure designed with MBSE in OOSEM order (docs/mbse_method.md); apply 600 Nm and measure 0.05 Nm on one line; catalog coupling stiffness vs measured torsional mode; modular vs dedicated cells |

Add an example: create `examples/<id>/example.yaml` (title, company, url, category, summary, why, seeded, assess, prompts), a `model.yaml` that passes `launch check`, and `docs/`.

## Worked example

`examples/sabi/` is a complete thread for a non-invasive EEG BCI beanie: 7 stakeholders, 12 needs, 13 regulations,
39 requirements, 27 functions, 12 logical components, 32 parts across textile/electrical/chemical/firmware/software,
9 interfaces, 16 transitions, 8 constraints, 50 tests, 246 FMEA candidates (98 assessed, 148 screened with reason),
trace clean. `launch build examples/sabi --docx` regenerates the 47-page design documentation.

`/tmp/ebike` in this session: `launch init` + a six-line PRD → the needs agent staged 5 stakeholders, 14 needs
and 14 MoEs with numeric targets in two patches (reviewed and approved from the CLI) → `launch build`.

## Layout

```
sethread/
  schema.py store.py derive.py sysml.py views.py docs.py docx_export.py adapters.py cli.py
  agents/   tools.py (MCP tools) roles.py (OOSEM role prompts) orchestrator.py (stage runner / pipeline)
  harness/  repl.py (interactive terminal) prompt.py (harness system prompt) toolchain.py (tool detection)
  web/      server.py (FastAPI: workspace, login, model/graph/impact/budgets/matrix/forms/patches/chat-SSE) static/index.html (the app, no build step)
  quality.py  requirement quality rules (INCOSE GtWR) and the model scorecard · library/ regulations, failure mechanisms, test methods (YAML)
  oslc.py     OSLC 3.0 provider (RM/QM/AM/CM) · adapters.OslcRmAdapter consumer
  forms.py    AIAG-VDA DFMEA · DVP&R · VCRM · 29148 requirements spec · hazard register · N² (physical/logical) · ICD index · Pugh matrices · FTA (tabular) · DRBFM · dependency matrices
Dockerfile docker-compose.yml
examples/sabi/  model.yaml out/{sysml,views,docs}
```

## Roadmap

* Live instrument loop: TestRUNS / DAQ adapters so a test result closes a requirement automatically.
* Vendor APIs behind the stubs (Onshape, Fusion, Altium 365, Jama, Windchill) and a KiCad/FreeCAD MCP pair.
* Model diffs as pull requests (git-backed store), multi-user review, and a web view of the thread.
* SysML v2 API/KerML export for Cameo/Syside interchange.
