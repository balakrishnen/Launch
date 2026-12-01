"""AI tool classification for Launch's agent workflows (ISO 26262-8 clause 11; IEC 61508-3 7.4.4).

For each agent (workflow):
  TI  tool impact: TI2 when the agent writes a model element whose error could introduce or mask a safety-relevant error
      (requirements, failure-mode ratings, tests, safety statuses, interfaces, ...), else TI1.
  TD  tool error detection: how confidently Launch's own measures catch such an error, per element kind, in two modes:
      autonomous (only the deterministic checks of the check ladder) and with approval (a person reviews every patch).
  TCL ISO 26262-8 Table 3: TI1 → TCL1; TI2 with TD1 → TCL1, TD2 → TCL2, TD3 → TCL3. The workflow takes its worst kind.

The detection table is Launch's own engineering judgement, written down so an assessor can challenge it line by line.
This is classification guidance for the customer's safety case, not a certificate: a certificate needs an assessor
(TÜV SÜD, exida, ...) to evaluate the use cases, as MathWorks did for its Simulink workflows."""
from __future__ import annotations

# kind → (TD autonomous, TD with approval, what the checks detect, what they do not)
DETECTION = {
    "requirements": (2, 1, "schema, derivation against sources, flow-down cycles, suspect links, coverage to needs/regulations/tests, missing rationale",
                     "a wrong limit that no derivation or parent constrains; ambiguous wording"),
    "fm_assessments": (3, 2, "unassessed candidates, high action priority without tests, severe modes without an exception scenario, AP computed per AIAG-VDA",
                       "an under-rated severity, occurrence or detection"),
    "tests": (2, 1, "requirements without tests, undefined or unreferenced tests, test status claims need a passing run",
              "a test whose procedure or limits do not exercise the requirement"),
    "capa": (1, 1, "closure blocked without a passing verification run", "a root cause that is wrong but verified by a weak test"),
    "claims": (1, 1, "approval and substantiation blocked without passing runs; claims on failing requirements flagged", "claim wording broader than the test"),
    "interfaces": (2, 1, "interfaces without functions, ICD fields, pin and signal consistency, cross-team ownership", "a wrong signal level or protocol value"),
    "functions": (2, 1, "requirements not realised, functions not allocated or in no scenario", "a missing function nobody required"),
    "logical_components": (2, 1, "functions not in or in several components, components without parts", "a poor partition"),
    "logical_interfaces": (2, 1, "schema and coverage", "a wrong flow"),
    "scenarios": (2, 1, "use cases without off-nominal scenarios, severe modes without an exception scenario", "a missing hazardous situation"),
    "states": (3, 2, "schema only", "a missing or unsafe state"), "transitions": (3, 2, "schema only", "an unsafe transition"),
    "parts": (2, 1, "schema, allocation, cost roll-up, PPAP elements, team ownership", "a wrong part rating or derating"),
    "constraints": (2, 1, "schema and derivation where expressed", "a wrong constraint value"),
    "regulations": (2, 1, "regulations without requirements", "a missed applicable regulation"),
    "arch_decisions": (3, 2, "decisions without requirements", "a wrong decision"),
    "process_steps": (3, 2, "schema, PFD/PFMEA/control plan consistency", "a missing special characteristic control"),
    "inspections": (2, 1, "schema, PPM against target", "a wrong disposition"),
    "field_events": (2, 1, "open events and severity ≥ 9 events routed to quality and legal the same day", "a severe event logged with a low severity"),
    "hazards": (2, 1, "ISO 12100 hazard table derived from exception scenarios and FTA", "a hazard with no scenario"),
}
SAFETY_KINDS = set(DETECTION)
TCL = {(1, 1): 1, (1, 2): 1, (1, 3): 1, (2, 1): 1, (2, 2): 2, (2, 3): 3}
METHODS = {2: "ISO 26262-8 Table 5: increased confidence from use, evaluation of the tool development process, or validation of the tool (ASIL dependent)",
           3: "ISO 26262-8 Table 4: as TCL2, with validation of the tool or development to a safety standard highly recommended for ASIL C/D"}

def classify(m=None) -> list[dict]:
    from .agents import org as O
    from . import opmodel as OM
    om = OM.get(m) if m is not None else None
    seat = {a: r for r in (om or {}).get("roles", {}).values() for a in (r.get("agents") or [])}
    out = []
    for aid, a in O.agents().items():
        kinds = [k for k in a["kinds"] if k in SAFETY_KINDS]
        ti = 2 if kinds else 1
        auto = max((DETECTION[k][0] for k in kinds), default=1); appr = max((DETECTION[k][1] for k in kinds), default=1)
        tcl_a, tcl_h = TCL[(ti, auto)], TCL[(ti, appr)]
        limit = [k for k in kinds if DETECTION[k][0] == auto] if kinds else []
        s = seat.get(aid) or {}
        finding = ""
        if s.get("seat") == "agent" and tcl_a > 1: finding = f"seat runs the agent alone, but autonomous use is TCL{tcl_a}: require approval or qualify the workflow"
        out.append({"agent": aid, "title": a["title"], "function": a["function"], "safety_kinds": kinds, "TI": ti, "TD_auto": auto, "TCL_auto": tcl_a, "TD_approval": appr,
                    "TCL_approval": tcl_h, "limiting": limit, "iec61508": "T2" if ti == 2 else "T1", "methods": METHODS.get(tcl_h, "none required (TCL1)"),
                    "seat": s.get("title", ""), "seat_type": s.get("seat", ""), "finding": finding,
                    "not_detected": "; ".join(f"{k}: {DETECTION[k][3]}" for k in limit)})
    return sorted(out, key=lambda r: (-r["TCL_auto"], r["function"], r["agent"]))
