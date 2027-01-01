"""Industry-standard artifact forms, generated from the model and rendered in the app (not exported to Excel).

- AIAG & VDA FMEA Handbook (2019) DFMEA form sheet — the 7-step layout (structure / function / failure / risk /
  optimization) with Action Priority, one row per (failure effect, failure mode, failure cause) chain.
- DVP&R (Design Verification Plan & Report), the AIAG APQP layout used by automotive and consumer-durable OEMs.
- VCRM / RTM (Verification Cross-Reference Matrix / Requirements Traceability Matrix), ISO/IEC/IEEE 29148-style.
- Requirements specification sheet (29148 attributes: id, type, statement, rationale/source, verification method,
  verifying tests, parent need/regulation, disciplines).
- Hazard / safety-class register (from safety-decision functions and S>=9 failure modes).

Every row carries the model ids it was derived from, so the sheet is a *view* of the thread, not a second truth.
Call form(model, name) -> {title, standard, groups, headers, widths, rows, assess_key?}; names in FORMS."""
from __future__ import annotations
import os, datetime as dt
from . import derive as D

def _focus(m, f):
    """Structure analysis for a failure mode row: next higher level / focus element / next lower level, from the part tree."""
    parts = m["parts"]; alloc = D.element_parts(m, f["kind"], f["element"]) if hasattr(D, "element_parts") else []
    alloc = [p for p in alloc if p in parts]
    if not alloc: return (m["meta"].get("name", "System"), f["element_name"], "—")
    focus = alloc[0]; parent = parts[focus].get("parent"); kids = [parts[c]["name"] for c, cv in parts.items() if cv.get("parent") == focus]
    higher = parts[parent]["name"] if parent in parts else m["meta"].get("name", "System")
    return (higher, ", ".join(parts[p]["name"] for p in alloc[:3]), ", ".join(kids[:4]) or "—")

def _func_levels(m, f):
    """Function analysis: function of next higher level (the requirement the element realizes), of focus element, of next lower level."""
    reqs = D.element_reqs(m, f["kind"], f["element"]) if hasattr(D, "element_reqs") else []
    cut = lambda t: t if len(t) <= 70 else t[:68].rsplit(" ", 1)[0] + "…"
    higher = "; ".join(f"{r}: {cut(m['requirements'][r]['text'])}" for r in reqs[:2] if r in m["requirements"]) or "—"
    if f["kind"] == "functions": focus = f"{f['element']}: {f['element_name']}" + (f" ({m['functions'][f['element']].get('perf','')})" if m["functions"][f["element"]].get("perf") else "")
    elif f["kind"] == "interfaces": focus = f"{f['element']}: carry {', '.join(m['interfaces'][f['element']].get('items', []))}"
    else: focus = f"{f['element']}: {f['element_name']}"
    return higher, focus

def _lower_function(m, f):
    """Next lower level function or characteristic (AIAG-VDA step 3, column 3): the assessment's char if given, else the
    characteristics of the lower-level parts that carry the focus function (rating, MPN, material, CTQ from their attributes)."""
    if f.get("char"): return f["char"]
    parts = m["parts"]; keep = ("ctq", "mpn", "rating", "power_W", "material", "ul_file")
    out = []
    for p in [p for p in f.get("parts", []) if p in parts][:2]:
        a = parts[p].get("attrs") or {}; ch = [f"{k}={a[k]}" for k in keep if a.get(k) not in (None, "")][:1]
        out.append(f"{parts[p]['name']}" + (f" ({'; '.join(ch)})" if ch else ""))
    return "; ".join(out) or "—"

def _structure(m, f):
    """AIAG-VDA step 2 for one row: next higher level (the product), focus element (the logical component that performs the
    function, the interface or the station), next lower level (the parts that realise it)."""
    short = lambda t: t if len(t) <= 28 else t[:26].rsplit(" ", 1)[0] + "…"
    if f["kind"] == "function":
        lcs = [f"{l} {v['name']}" for l, v in m.get("logical_components", {}).items() if f["element"] in v.get("funcs", [])]
        focus = ", ".join(lcs) or f["focus"]
    elif f["kind"] == "interface": focus = f"{f['element']} {m['interfaces'][f['element']]['name']}"
    else: focus = f["focus"]
    lower = ", ".join(short(m["parts"][p]["name"]) for p in f.get("parts", [])[:4] if p in m["parts"]) or f["lower"]
    return m["meta"].get("name", "System"), focus, lower

def _who(m, owner):
    if not owner: return ""
    t = m.get("teams", {}).get(owner)
    return f"{t.get('lead') or t['name']} ({t['name']})" if t else owner

def dfmea(m):
    rows = []; fm = D.fmea(m)
    for i, f in enumerate(fm, 1):
        hi, fo, lo = _structure(m, f); fh, ff = _func_levels(m, f)
        det = "; ".join(f"{t} {m['tests'][t]['name']}" for t in f["tests"] if t in m["tests"]) or "—"
        acts = f.get("actions") or []
        pa = [a for a in acts if a.get("type", "prevention") == "prevention"]; da = [a for a in acts if a.get("type") == "detection"]
        if acts:
            j = lambda xs, k: "; ".join(str(a.get(k, "")) for a in xs if a.get(k)) 
            st = sorted({a.get("status", "open") for a in acts}); done = [a for a in acts if a.get("completed")]
            rv = f.get("revised") or {}
            rS, rO, rD = rv.get("S", f["S"]), rv.get("O", ""), rv.get("D", "")
            rap = D.ap(int(rS), int(rO), int(rD)) if rO not in ("", None) and rD not in ("", None) else ""
            opt = [j(pa, "action") or "—", j(da, "action") or "—", "; ".join(sorted({_who(m, a.get("owner")) for a in acts if a.get("owner")})), max(str(a.get("due", "")) for a in acts),
                   " / ".join(st), j(acts, "evidence") or "", max(str(a["completed"]) for a in done) if done and len(done) == len(acts) else "", rS if rv else "", rO, rD, rap]
        elif f["AP"] == "L":
            opt = ["None required (AP L, current controls adequate)", "None required", "", "", "Not required", "", "", "", "", "", ""]
        else:
            opt = ["— action required (AP " + f["AP"] + ")", "", "", "", "Open, no action assigned", "", "", "", "", "", ""]
        rows.append([i, f["id"], f.get("history") or "Initial issue", hi, fo, lo, fh, ff, _lower_function(m, f), f["effect"], f["S"], f["mode"], f["cause"], f["controls"], f["O"], det, f["D"], f["AP"],
                     f.get("filter") or ("SC" if f["S"] >= 9 else ("CC" if f["S"] >= 7 else "")), *opt, f"{f['element']} / {f['guide']}; disciplines: {', '.join(f.get('disciplines', []))}"])
    groups = [("", 3), ("STRUCTURE ANALYSIS (STEP 2)", 3), ("FUNCTION ANALYSIS (STEP 3)", 3), ("FAILURE ANALYSIS (STEP 4)", 4), ("RISK ANALYSIS (STEP 5)", 6), ("OPTIMIZATION (STEP 6)", 13)]
    headers = ["Issue #", "FM id", "History / Change Authorization", "1. Next Higher Level", "2. Focus Element", "3. Next Lower Level or Characteristic Type",
               "1. Next Higher Level Function and Requirement", "2. Focus Element Function and Requirement", "3. Next Lower Level Function and Requirement or Characteristic",
               "1. Failure Effects (FE) to the Next Higher Level Element and/or End User", "Severity (S) of FE", "2. Failure Mode (FM) of the Focus Element", "3. Failure Cause (FC) of the Next Lower Element or Characteristic",
               "Current Prevention Control (PC) of FC", "Occurrence (O) of FC", "Current Detection Controls (DC) of FC or FM", "Detection (D) of FC/FM", "DFMEA AP", "Filter Code (Optional)",
               "DFMEA Prevention Action", "DFMEA Detection Action", "Responsible Person's Name", "Target Completion Date", "Status", "Action Taken with Pointer to Evidence", "Completion Date", "Severity (S)", "Occurrence (O)", "Detection (D)", "DFMEA AP", "Remarks"]
    widths = [4, 7, 9, 7, 11, 16, 20, 12, 18, 18, 5, 16, 20, 18, 5, 18, 5, 5, 5, 20, 18, 12, 9, 10, 18, 9, 5, 5, 5, 5, 12]
    return groups, headers, widths, rows

def _runs(m, tid):
    return sorted([dict(id=r, **v) for r, v in m.get("test_runs", {}).items() if v.get("test") == tid], key=lambda r: str(r.get("date", "")))

def dvpr(m):
    vm = D.verification_matrix(m); rows = []
    for i, t in enumerate(vm, 1):
        req_txt = "; ".join(f"{r}: {m['requirements'][r]['text']}" for r in t["reqs"] if r in m["requirements"])
        runs = _runs(m, t["id"]); st = t.get("status", "planned")
        team = m.get("teams", {}).get(t.get("owner_team"), {})
        resp = (f"{team.get('lead')} ({team['name']})" if team.get("lead") else team.get("name", "")) if team else ""
        start = t.get("start") or (str(runs[0]["date"]) if runs else "")
        end = t.get("end") or (str(runs[-1]["date"]) if runs and st in ("passed", "failed", "conditional") else "")
        npass = sum(1 for r in runs if r.get("result") == "pass"); nfail = sum(1 for r in runs if r.get("result") == "fail")
        res = t.get("result") or ""
        if runs:
            last = runs[-1]; met = "; ".join(f"{k}={v}" for k, v in (last.get("metrics") or {}).items())
            res = (res + " | " if res else "") + f"{npass} pass / {nfail} fail over {len(runs)} runs" + (f"; last {last['id']}: {met}" if met else "")
        notes = t.get("notes") or "; ".join(str(r["notes"]) for r in runs if r.get("notes")) or ("Not started" if st == "planned" else "")
        rows.append([i, t["id"], t["name"], t["method"], req_txt, t["passfail"], t.get("units", ""), resp, t.get("samples", ""), t["gate"], start, end, res, st, notes, ", ".join(t["fms"]), ", ".join(t["constraints"]) or "—"])
    groups = [("TEST PLAN", 10), ("TEST REPORT", 5), ("TRACE", 2)]
    headers = ["Item #", "Test id", "Test Name / Description", "Test Procedure / Specification (standard, severity)", "Design Requirement(s) verified", "Acceptance Criteria", "Units", "Responsibility",
               "Sample Size / Qty", "Test Stage (gate)", "Timing — Start", "Timing — Complete", "Test Results (actual)", "Pass / Fail / Status", "Notes / Deviations", "Failure modes covered", "Constraints evaluated"]
    widths = [6, 8, 26, 34, 44, 30, 8, 16, 10, 10, 11, 11, 34, 12, 28, 20, 16]
    return groups, headers, widths, rows

def vcrm(m):
    rows = []
    for rid, r in m["requirements"].items():
        funcs = [f for f, fv in m["functions"].items() if rid in fv["reqs"]]
        parts = sorted({p for f in funcs for p in m["functions"][f]["alloc"] if p in m["parts"]})
        for t in (r["tests"] or ["—"]):
            tv = m["tests"].get(t, {})
            rows.append([rid, r["type"], r["text"], ", ".join(r.get("from_", []) + r.get("regs", [])), ", ".join(funcs), ", ".join(m["parts"][p]["name"] for p in parts), r["verify"], t, tv.get("name", ""), tv.get("method", ""), tv.get("gate", ""), tv.get("passfail", ""), tv.get("status", "planned")])
    groups = [("REQUIREMENT", 6), ("VERIFICATION", 7)]
    headers = ["Req id", "Type", "Requirement statement", "Parent (need / regulation)", "Realized by functions", "Allocated to parts", "Method (A/I/D/T)", "Test id", "Test name", "Procedure", "Stage", "Acceptance criteria", "Status"]
    widths = [8, 8, 50, 16, 16, 28, 9, 8, 24, 30, 8, 28, 10]
    return groups, headers, widths, rows

def req_spec(m):
    dm = D.discipline_matrix(m); rows = []; reqs = m["requirements"]
    kids = {}
    for rid, r in reqs.items():
        if r.get("parent"): kids.setdefault(r["parent"], []).append(rid)
    sus = {}
    for up, down, why in D.suspect_links(m):
        for x in (up, down):
            if x in reqs: sus.setdefault(x, []).append(why)
    def depth(rid, d=0):
        p = reqs[rid].get("parent"); return d if not p or p not in reqs or d > 20 else depth(p, d + 1)
    order = []
    def walk(rid):   # parent-first, children indented under their parent (flow-down tree)
        if rid in order: return
        order.append(rid)
        for c in kids.get(rid, []): walk(c)
    for rid, r in reqs.items():
        if not r.get("parent") or r["parent"] not in reqs: walk(rid)
    for rid in reqs: walk(rid)
    from . import derivation as DV
    chk = {c["req"]: c for c in DV.check(m)}
    for rid in order:
        r = reqs[rid]; src = r.get("from_", []) + r.get("regs", [])
        rationale = (r.get("attrs") or {}).get("rationale") or (r.get("derive") or {}).get("basis") or "; ".join((m["needs"].get(s, {}).get("text") or m["regulations"].get(s, {}).get("trigger") or s) for s in src)
        rows.append([("· " * depth(rid)) + rid, r["type"], r["text"], r.get("attr", ""), rationale, ", ".join(src), r.get("parent") or "", ", ".join(kids.get(rid, [])),
                     r.get("priority", ""), r["verify"], ", ".join(r["tests"]), ", ".join(dm.get(rid, [])), ", ".join(r.get("uc") or []) if isinstance(r.get("uc"), list) else (r.get("uc") or ""),
                     "approved" if r.get("status") is None else r["status"], f"{r.get('rev', 1)}" + (f" ({r['changed']})" if r.get("changed") else ""), "; ".join(sus.get(rid, [])),
                     (r.get("derive") or {}).get("expr", ""), (("✓ " if chk[rid]["ok"] else "✗ ") + (f"derived {chk[rid]['derived']:g}; " if chk[rid]["derived"] is not None else "") + chk[rid]["why"]) if rid in chk else ""])
    groups = [("REQUIREMENTS SPECIFICATION (ISO/IEC/IEEE 29148 attributes; flow-down tree)", 18)]
    headers = ["Id", "Type", "Statement", "Attribute / measurable condition", "Rationale (source need / regulation)", "Source ids", "Parent", "Children", "Priority", "Verification method", "Verified by", "Disciplines", "Use case", "Status", "Rev (changed)", "Suspect links", "Derived from (expression)", "Derivation check"]
    widths = [9, 7, 52, 20, 36, 12, 8, 12, 7, 10, 14, 14, 8, 9, 9, 26, 26, 30]
    return groups, headers, widths, rows

HAZ_TYPES = [("electrical", ("shock", "insulation", "live", "earth", "leakage", "hipot", "mains", "creepage", "current")), ("thermal", ("burn", "overheat", "fire", "temperature", "hot", "heat", "dry boil", "ignit", "scald")),
             ("mechanical", ("cut", "pinch", "crush", "glass", "sharp", "fracture", "drop", "tip")), ("material / substance", ("migration", "food", "rohs", "toxic", "material", "chemical", "battery", "electrolyte")),
             ("radiation", ("rf ", "radiat", "laser", "uv")), ("noise", ("noise", "acoustic")), ("ergonomic", ("lift", "posture", "ergonom")), ("cyber / misuse", ("unauthor", "attack", "pairing", "credential"))]
STEP1 = ("by design", "independent", "tco", "creepage", "isolat", "material", "rating", "inherent", "keyed", "geometry", "standoff", "ledge", "barrier", "class b", "redundan")
STEP3 = ("label", "warning", "manual", "instruction", "user guide", "card", "marking")

def _haz_type(text):
    t = text.lower()
    return next((k for k, kws in HAZ_TYPES if any(w in t for w in kws)), "functional / other")

def hazards(m):
    """ISO 12100:2010 / ISO/IEC Guide 51 risk assessment register: hazard type and source, hazardous situation, hazardous event,
    harm, risk estimate (severity × probability, before and after reduction) and the three-step risk reduction method
    (1 inherently safe design, 2 safeguarding and protective measures, 3 information for use), verification and trace."""
    fm = D.fmea(m); trees = fault_trees(m); rows = []; n = 0
    from . import fta as FT
    ptop = {}
    for tid, t in trees.items():
        a = FT.analyse(t, trees)
        for f in [t.get("function")] + list(t.get("functions") or []):
            if f and not a.get("errors"): ptop[f] = (tid, a["top_mcub"])
    def row(src, name, fms, situation):
        nonlocal n
        n += 1; worst = max(fms, key=lambda x: (x["S"], x["O"])); S = worst["S"]
        text = " ".join([situation, name] + [x["effect"] + " " + x["mode"] for x in fms])
        acts = [a for x in fms for a in (x.get("actions") or [])]
        ctl = [x["controls"] for x in fms if x["controls"]] + [a.get("action", "") for a in acts]
        s1 = "; ".join(sorted({c for c in ctl if any(w in c.lower() for w in STEP1)}))
        s3 = "; ".join(sorted({c for c in ctl if any(w in c.lower() for w in STEP3)}))
        s2 = "; ".join(sorted({c for c in ctl if c and c not in s1 and c not in s3}))
        f_ = next((x["element"] for x in fms if x["element"] in ptop), src if src in ptop else None)
        prob = f"{ptop[f_][1]:.1e} ({ptop[f_][0]})" if f_ in ptop else f"O = {worst['O']} (DFMEA)"
        rv = [x.get("revised") or {} for x in fms]; o2 = min([int(r.get("O")) for r in rv if r.get("O") not in (None, "")] or [worst["O"]])
        lvl = lambda s_, o_: "high" if s_ >= 9 and o_ >= 4 else ("medium" if s_ >= 9 or (s_ >= 7 and o_ >= 4) else "low")
        rows.append([f"HZ-{n:02d}", _haz_type(text), f"{src} {name}", situation, "; ".join(sorted({x["mode"] for x in fms}))[:220], "; ".join(sorted({x["effect"] for x in fms}))[:220], S, prob,
                     lvl(S, worst["O"]), s1 or "—", s2 or "—", s3 or "—", lvl(S, o2), ", ".join(sorted({t for x in fms for t in x["tests"]})) or "—", ", ".join(sorted({x["id"] for x in fms}))])
    for f, fv in m["functions"].items():
        fms = [x for x in fm if x["element"] == f and x["S"] >= 8]
        if fv.get("safety_decision") and fms:
            sit = [sc["name"] for sc in m.get("scenarios", {}).values() if sc.get("kind") == "exception" and f in set(sc.get("steps", [])) | set(sc.get("concurrent", []))]
            row(f, fv["name"], fms, "; ".join(sit) or fv["safety_decision"])
    done = {r[2].split(" ")[0] for r in rows}
    for x in fm:
        if x["S"] >= 9 and x["element"] not in done and x["kind"] != "function":
            row(x["element"], x["element_name"], [x], x["cause"])
    groups = [("HAZARD IDENTIFICATION", 6), ("RISK ESTIMATION", 3), ("RISK REDUCTION (ISO 12100 three-step method)", 3), ("RESIDUAL", 3)]
    headers = ["Hazard id", "Hazard type (ISO 12100 Annex B)", "Hazard source", "Hazardous situation", "Hazardous event", "Harm", "Severity", "Probability of harm", "Risk (initial)",
               "1. Inherently safe design", "2. Safeguarding / protective measures", "3. Information for use", "Residual risk", "Verification", "Trace (FMEA rows)"]
    return groups, headers, [7, 12, 18, 26, 30, 30, 6, 12, 8, 28, 30, 20, 8, 18, 18], rows

RATING_TABLES = {
    "Severity (S)": [(10, "Affects safe operation / regulatory non-compliance without warning"), (9, "…with warning"), (8, "Loss of primary function"), (7, "Degradation of primary function"), (6, "Loss of secondary function"), (5, "Degradation of secondary function"), (4, "Appearance/noise, noticed by most"), (3, "…by many"), (2, "…by discriminating customers"), (1, "No discernible effect")],
    "Occurrence (O)": [(10, "Extremely high; new technology, no prevention"), (8, "High; new design with changes"), (6, "Moderate; similar design, some changes"), (4, "Low; proven design, minor changes"), (2, "Very low; carry-over with field history"), (1, "Extremely low; failure eliminated by design")],
    "Detection (D)": [(10, "No test or analysis"), (8, "Pass/fail test after design freeze"), (6, "Test on prototype, verified before freeze"), (4, "Analysis + test correlated"), (2, "Proven analysis or test to failure, correlated"), (1, "Failure mode cannot occur / fully prevented")],
}

FORMS = {
    "dfmea": ("DFMEA — AIAG & VDA form", "AIAG & VDA FMEA Handbook (2019) form sheet; Action Priority per Table AP", dfmea),
    "dvpr": ("DVP&R", "Design Verification Plan & Report (AIAG APQP)", dvpr),
    "vcrm": ("VCRM / RTM", "Verification Cross-Reference Matrix (ISO/IEC/IEEE 29148)", vcrm),
    "reqspec": ("Requirements specification", "System Requirements Specification attributes (ISO/IEC/IEEE 29148)", req_spec),
    "hazards": ("Hazard register", "ISO 12100 risk assessment: hazard, hazardous situation, harm, risk and three-step reduction", hazards),
}

def form(m, name):
    title, std, fn = FORMS[name]; groups, headers, widths, rows = fn(m)
    rows = [[(", ".join(map(str, c)) if isinstance(c, (list, tuple, set)) else c) for c in r] for r in rows]
    out = {"name": name, "title": title, "standard": std, "groups": groups, "headers": headers, "widths": widths, "rows": rows}
    if name == "dfmea":
        out["rating_tables"] = RATING_TABLES
        # which assessment each row edits, and which columns map to which assessment field
        fm = D.fmea(m); idx = {(a["element"], a["guide"]): k for k, a in m["fm_assessments"].items()}
        out["row_keys"] = [idx.get((f["element"], f["guide"])) for f in fm]
        out["editable"] = {headers.index(h): fld for h, fld in [
            ("1. Failure Effects (FE) to the Next Higher Level Element and/or End User", "effect"), ("Severity (S) of FE", "S"), ("2. Failure Mode (FM) of the Focus Element", "mode"),
            ("3. Failure Cause (FC) of the Next Lower Element or Characteristic", "cause"), ("Current Prevention Control (PC) of FC", "controls"), ("Occurrence (O) of FC", "O"), ("Detection (D) of FC/FM", "D")]}
        out["merge_cols"] = [3, 4, 5, 6, 7]   # structure/function cells merge across consecutive rows of the same element
        out["row_elements"] = [f["element"] for f in fm]
    if name in ("work_items", "findings", "handoffs", "risks", "fracas"):
        kind = {"work_items": "work_items", "findings": "findings", "handoffs": "handoffs", "risks": "risks", "fracas": "field_events"}[name]
        out["row_keys"] = [r[0] for r in rows]; out["kind"] = kind
        ed = {"work_items": {"Title": "title", "Priority": "priority", "Status": "status", "Owner": "owner", "Due": "due", "Notes": "notes"},
              "findings": {"Title": "title", "Severity": "severity", "Status": "status", "Owner": "owner", "Action": "action", "Due": "due", "Closed": "closed"},
              "handoffs": {"Evidence / deliverable": "what", "Due": "due", "Status": "status", "Accepted by": "accepted_by", "Note": "note"},
              "risks": {"Risk statement": "title", "Likelihood (1-5)": "prob", "Impact (1-5)": "impact", "Owner": "owner", "Treatment / mitigation": "mitigation", "Status": "status", "Review date": "review"},
              "fracas": {"Symptom": "symptom", "Disposition": "disposition", "8D status": "eight_d", "Status": "status", "FM id": "fm"}}[name]
        out["editable"] = {headers.index(h): f for h, f in ed.items() if h in headers}
    if name == "pfmea":
        fm = [f for f in D.fmea(m) if f["kind"] == "process"]; idx = {(a["element"], a["guide"]): k for k, a in m["fm_assessments"].items()}
        out["row_keys"] = [idx.get((f["element"], f["guide"])) for f in fm]; out["kind"] = "fm_assessments"
        out["editable"] = {headers.index(h): fld for h, fld in [("Failure effect (FE)", "effect"), ("S", "S"), ("Failure mode (FM)", "mode"), ("Failure cause (FC)", "cause"), ("O", "O"), ("D", "D")]}
        out["rating_tables"] = RATING_TABLES; out["merge_cols"] = [2, 3, 4]; out["row_elements"] = [f["element"] for f in fm]
    from . import standards as STD
    out["conformance"] = STD.of(name)
    if name == "control_plan": out["doc_header"] = control_plan_header(m)
    if name in ("dfmea", "pfmea"): out["doc_header"] = fmea_header(m, "D" if name == "dfmea" else "P")
    if name == "dvpr": out["doc_header"] = dvpr_header(m)
    if name == "pfd": out["figures"] = [{"title": "Process flow diagram", "url": "/pfd.svg"}]
    if name == "operating_model": out["figures"] = [{"title": "Org chart", "url": "/opmodel.svg"}]
    if name == "monte_carlo":
        from . import montecarlo as MC
        out["figures"] = [{"title": f"{r['req']} {r['var']} ({'predicted' if r['mode'] == 'predict' else 'derived'})", "url": f"/mc/{r['req']}.svg?mode={r['mode']}"} for r in MC.requirements(m, 2000)["rows"]][:6]
    if name == "monte_carlo_business": out["figures"] = [{"title": "NPV of the remaining decision", "url": "/mc/npv.svg"}]
    if name in ("fta", "fta_cutsets"):
        out["figures"] = [{"title": f"{k} {t['name']}", "url": f"/fta/{k}.svg"} for k, t in fault_trees(m).items()]
    if name == "reqspec":
        out["row_keys"] = [str(r[0]).lstrip("· ") for r in rows]; out["kind"] = "requirements"
        out["editable"] = {headers.index("Statement"): "text", headers.index("Attribute / measurable condition"): "attr", headers.index("Type"): "type", headers.index("Verification method"): "verify"}
    return out


# ---------------------------------------------------------------------------------------------------------------------
# Matrices and analysis forms derived from the architecture (no new model content needed)

def n2(m):
    """N² diagram: physical parts (or logical components) on the diagonal; off-diagonal cells list the interfaces/items."""
    parts = [p for p, pv in m["parts"].items() if pv.get("parent")]  # leaf-ish: anything below a root
    leafs = [p for p in parts if not any(cv.get("parent") == p for cv in m["parts"].values())]
    used = sorted({x for iv in m["interfaces"].values() for x in (iv["a"], iv["b"])})
    nodes = [p for p in leafs if p in used] + [p for p in used if p not in leafs and p in m["parts"]]
    nodes = list(dict.fromkeys(nodes))
    cell = {}
    for iid, iv in m["interfaces"].items():
        cell.setdefault((iv["a"], iv["b"]), []).append(f"{iid}: {', '.join(iv['items'])}")
        cell.setdefault((iv["b"], iv["a"]), []).append(f"{iid}: {', '.join(iv['items'])}")
    headers = ["↓ from / to →"] + [m["parts"][p]["name"] for p in nodes]
    rows = []
    for a in nodes:
        rows.append([f"{a} {m['parts'][a]['name']}"] + [("■ " + m["parts"][a]["name"]) if a == b else "; ".join(cell.get((a, b), [])) for b in nodes])
    return [("N² — physical interfaces", len(headers))], headers, [18] + [14] * len(nodes), rows

def n2_logical(m):
    lcs = list(m["logical_components"]); cell = {}
    for li, lv in m["logical_interfaces"].items():
        cell.setdefault((lv["a"], lv["b"]), []).append(f"{li}: {lv['flow']}"); cell.setdefault((lv["b"], lv["a"]), []).append(f"{li}: {lv['flow']}")
    headers = ["↓ from / to →"] + [m["logical_components"][l]["name"] for l in lcs]
    rows = [[f"{a} {m['logical_components'][a]['name']}"] + [("■ " + m["logical_components"][a]["name"]) if a == b else "; ".join(cell.get((a, b), [])) for b in lcs] for a in lcs]
    return [("N² — logical interfaces", len(headers))], headers, [18] + [16] * len(lcs), rows

def icd(m):
    """Interface control document index (NASA SE Handbook App. L): both sides and owners, type, items crossing, characteristics,
    connector, pin count, functions, requirements, failure modes, verification, ICD document revision and approvals."""
    fm = D.fmea(m); rows = []
    for iid, iv in m["interfaces"].items():
        pa, pb = m["parts"].get(iv["a"], {}), m["parts"].get(iv["b"], {})
        reqs = sorted({r for f in iv["funcs"] if f in m["functions"] for r in m["functions"][f]["reqs"]})
        fms = [x for x in fm if x["element"] == iid]; at = iv.get("attrs") or {}
        attrs = "; ".join(f"{k}={v}" for k, v in at.items() if k != "connector")
        ap = iv.get("approvals") or {}; doc = iv.get("icd") or {}
        sig = lambda side: (f"{ap[side].get('by', '')} {ap[side].get('date', '')}".strip() if ap.get(side) else "pending")
        rows.append([iid, iv["name"], f"{iv['a']} {pa.get('name','')} [{pa.get('discipline','')}]", f"{iv['b']} {pb.get('name','')} [{pb.get('discipline','')}]", iv["kind"], ", ".join(iv["items"]),
                     attrs or "—", at.get("connector", ""), len(iv.get("pins") or []) or "", ", ".join(iv["funcs"]), ", ".join(reqs), ", ".join(x["id"] for x in fms), ", ".join(sorted({t for x in fms for t in x["tests"]})),
                     f"{doc.get('doc', '')} rev {doc.get('rev', '')}".strip() if doc else "", f"{iv.get('owner_a', '')}: {sig('a')}", f"{iv.get('owner_b', '')}: {sig('b')}"])
    groups = [("INTERFACE", 9), ("TRACE", 4), ("CONTROL", 3)]
    headers = ["ICD id", "Interface", "Side A (part, discipline)", "Side B (part, discipline)", "Type", "Items crossing", "Characteristics", "Connector", "Pins", "Functions", "Requirements",
               "Failure modes", "Verified by", "ICD document", "Side A approval", "Side B approval"]
    return groups, headers, [7, 20, 20, 20, 10, 18, 30, 16, 5, 10, 14, 14, 14, 12, 14, 14], rows

def icd_pins(m):
    """Connector pin-out per interface: pin, signal, direction, electrical type, level/rating and the net on each side."""
    rows = []
    for iid, iv in m["interfaces"].items():
        for p in iv.get("pins") or []:
            rows.append([iid, iv["name"], (iv.get("attrs") or {}).get("connector", ""), p.get("pin", ""), p.get("signal", ""), p.get("dir", ""), p.get("type", ""), p.get("rating", ""),
                         p.get("a", ""), p.get("b", ""), p.get("notes", "")])
    headers = ["ICD id", "Interface", "Connector", "Pin", "Signal", "Direction (A→B)", "Type", "Level / rating", "Side A net", "Side B net", "Notes"]
    return [("CONNECTOR PIN-OUT (ICD detail)", len(headers))], headers, [7, 20, 20, 5, 16, 9, 10, 16, 14, 14, 20], rows

PPAP_ELEMENTS = ["Design records", "Authorized engineering change documents", "Customer engineering approval", "Design FMEA", "Process flow diagram", "Process FMEA", "Control plan",
                 "Measurement system analysis", "Dimensional results", "Material / performance test results", "Initial process studies", "Qualified laboratory documentation",
                 "Appearance approval report", "Sample production parts", "Master sample", "Checking aids", "Customer-specific requirements", "Part Submission Warrant"]
# AIAG PPAP 4th ed. Table 4.2 retention/submission: S = submit to customer, R = retain and make available, * = retain, submit on request
PPAP_LEVELS = {1: "RRRRRRRRRRRRSRRRRS", 2: "SSRRRRRRSSRSSSRRRS", 3: "SSSSSSSSSSSSSSRRSS", 4: "*****************S", 5: "RRRRRRRRRRRRRRRRRR"}

def ppap(m):
    """AIAG PPAP 4th ed.: per purchased or tooled part, submission level, the 18 elements (required S/R by level and whether the
    evidence is on file in the model) and the Part Submission Warrant."""
    fm = D.fmea(m); rows = []; tools = {}
    for t in m.get("tooling", {}).values(): tools.setdefault(t["part"], []).append(t)
    for p, v in m["parts"].items():
        if (v.get("make_buy") != "buy" and p not in tools) or not v.get("parent"): continue   # purchased or tooled parts; not the product itself
        pp = v.get("ppap") or {}; tl = tools.get(p, [])
        lvl = int(pp.get("level") or next((t.get("ppap_level") for t in tl if t.get("ppap_level")), 0) or (3 if any(f["S"] >= 9 and p in f.get("parts", []) for f in fm) else 1))
        have = {
            1: any(a.get("element") == p for a in m.get("attachments", {}).values()), 2: any(p in (c.get("affected") or []) for c in m.get("change_orders", {}).values()) or None,
            4: any(p in f.get("parts", []) for f in fm), 5: any(p in (s.get("parts") or []) for s in m.get("process_steps", {}).values()),
            6: any(p in (m["process_steps"].get(f["element"], {}).get("parts") or []) for f in fm if f["kind"] == "process"),
            7: any(p in (s.get("parts") or []) and s.get("characteristics") for s in m.get("process_steps", {}).values()),
            9: any(i.get("part") == p and i.get("qty") for i in m.get("inspections", {}).values()), 16: any(t.get("tool_id") for t in tl) or None,
            18: any(t.get("ppap") == "approved" for t in tl)}
        el = pp.get("elements") or {}
        req = PPAP_LEVELS.get(lvl, PPAP_LEVELS[3]); cells = []
        for i, name in enumerate(PPAP_ELEMENTS, 1):
            r = req[i - 1]; st = el.get(str(i)) or el.get(i)
            if not st: st = "on file" if have.get(i) else ("n/a" if have.get(i) is None and i in have else ("open" if r in "S*" else "retain"))
            cells.append(f"{r}: {st}")
        psw = pp.get("psw") or next((f"approved {t.get('fai', '')}" for t in tl if t.get("ppap") == "approved"), "") or next((f"{t.get('ppap')}" for t in tl if t.get("ppap")), "not submitted")
        sup = m.get("suppliers", {}).get(v.get("supplier") or "", {}).get("name", "")
        rows.append([p, v["name"], sup, lvl, *cells, psw])
    headers = ["Part", "Name", "Supplier", "Level"] + [f"{i}. {n}" for i, n in enumerate(PPAP_ELEMENTS, 1)] + ["PSW status"]
    groups = [("PART", 4), ("PPAP ELEMENTS (S submit, R retain, * on request)", 18), ("", 1)]
    return groups, headers, [8, 18, 16, 4] + [9] * 18 + [14], rows

def pugh(m):
    """Pugh / weighted decision matrix per trade study; scores optional (−1/0/+1 or weighted), datum marked."""
    rows = []
    for tid, t in m["trades"].items():
        w = t.get("weights") or [1] * len(t["criteria"]); sc = t.get("scores") or {}
        for i, c in enumerate(t["criteria"]):
            row = [tid if i == 0 else "", t["name"] if i == 0 else "", c, w[i] if i < len(w) else 1]
            for o in t["options"]: row.append(sc.get(o, {}).get(c, "") if isinstance(sc.get(o), dict) else "")
            rows.append(row)
        tot = [tid, "Σ weighted", "", ""]
        for o in t["options"]:
            s_ = sc.get(o, {}) if isinstance(sc.get(o), dict) else {}
            tot.append(sum((w[i] if i < len(w) else 1) * float(s_.get(c, 0) or 0) for i, c in enumerate(t["criteria"])) if s_ else "")
        rows.append(tot); rows.append([tid, "Recommendation", t.get("recommendation") or t.get("decision") or "— open", "", *[("← datum" if t.get("datum") == o else "") for o in t["options"]]]); rows.append(["", "affects " + ", ".join(t.get("affects", [])), "", ""] + [""] * len(t["options"]))
    maxo = max([len(t["options"]) for t in m["trades"].values()] or [2])
    headers = ["Trade", "Study", "Criterion", "Weight"] + [f"Option {i+1}" for i in range(maxo)]
    rows = [r + [""] * (len(headers) - len(r)) for r in rows]
    # put option names in the first row of each trade
    out = []; seen = set()
    for r in rows:
        if r[0] and r[0] not in seen and r[0] in m["trades"]:
            seen.add(r[0]); t = m["trades"][r[0]]; hdr = [r[0], t["name"], "options →", ""] + list(t["options"]) + [""] * (maxo - len(t["options"])); out.append(hdr); r = ["", ""] + r[2:]
        out.append(r)
    return [("PUGH / WEIGHTED DECISION MATRIX", len(headers))], headers, [7, 26, 20, 7] + [22] * maxo, out

# AIAG DFMEA occurrence → probability over the product life (classic AIAG table), used only to seed draft trees
O_Q = {10: 1e-1, 9: 5e-2, 8: 2e-2, 7: 1e-2, 6: 2e-3, 5: 5e-4, 4: 1e-4, 3: 1e-5, 2: 1e-6, 1: 1e-7}

def fault_trees(m):
    """Authored trees (kind fault_trees) plus, for every safety-decision function without one, a draft derived from the
    DFMEA: OR of its severity >= 9 failure modes (function, interfaces and transitions feeding it) as basic events with
    probabilities from their occurrence ratings. Drafts are marked so engineers replace them with the real gate logic."""
    trees = {k: dict(v, id=k) for k, v in (m.get("fault_trees") or {}).items()}
    covered = {v.get("function") for v in trees.values()} | {f for v in trees.values() for f in v.get("functions") or []}
    fm = D.fmea(m); n = len(trees)
    for f, fv in m["functions"].items():
        if not fv.get("safety_decision") or f in covered: continue
        feeds = {f} | {i for i, iv in m["interfaces"].items() if f in iv.get("funcs", [])} | {t for t, tv in m["transitions"].items() if tv.get("func") == f}
        rows = [x for x in fm if x["element"] in feeds and x["S"] >= 9]
        if not rows: continue
        n += 1; tid = f"FT-D{n:02d}"; ev = {"TOP": {"type": "top", "gate": "OR", "text": f"Hazard from {f} {fv['name']} ({fv['safety_decision']})", "children": []}}
        for x in rows:
            k = x["key"] or x["id"]; ev["TOP"]["children"].append(k)
            ev[k] = {"type": "basic", "text": x["mode"] + ": " + x["cause"], "fm": k, "q": O_Q.get(int(x["O"]), 1e-3), "basis": f"draft: AIAG occurrence {x['O']}"}
        trees[tid] = {"id": tid, "name": f"Draft: {fv['name']}", "top": "TOP", "events": ev, "function": f, "status": "draft (derived from DFMEA)", "hazard": fv["safety_decision"]}
    return trees

def fta(m):
    """IEC 61025 event table: every event of every tree with its symbol, gate logic, probability, basis and trace."""
    from . import fta as FT
    trees = fault_trees(m); rows = []
    for tid, t in trees.items():
        a = FT.analyse(t, trees)
        if a.get("errors"): rows.append([tid, "", "ERROR", "; ".join(a["errors"]), "", "", "", "", "", "", "", ""]); continue
        def walk(k, d):
            e = t["events"][k]; ty = e.get("type"); g = e.get("gate", "")
            sym = {"top": "rectangle (top)", "intermediate": "rectangle", "basic": "circle", "undeveloped": "diamond", "house": "house", "transfer": "triangle"}.get(ty, ty)
            gate = (f"{e.get('k')}/{len(e['children'])} VOTE" if g == "VOTE" else g) if ty in ("top", "intermediate") else ""
            qv = f"{a['q'][k]:.2e}" if k in a["q"] else ""
            rows.append([tid, ("· " * d) + k, sym, e.get("text", ""), gate, ", ".join(e.get("children") or []) if gate else "", qv, e.get("basis", "") or (f"λ {e['lambda_fit']} FIT × {e.get('hours')} h" if e.get("lambda_fit") is not None else ""),
                         e.get("fm", ""), e.get("part", ""), f"{a['fv'][k]:.1%}" if k in a["fv"] else "", f"{a['birnbaum'][k]:.2e}" if k in a["birnbaum"] else ""])
            if ty in ("top", "intermediate"):
                for c in e["children"]: walk(c, d + 1)
        walk(t["top"], 0)
    headers = ["Tree", "Event", "Symbol (IEC 61025)", "Event description", "Gate", "Inputs", "q (probability)", "Basis", "FMEA row", "Part", "Fussell-Vesely", "Birnbaum"]
    return [("FAULT TREE EVENT TABLE (IEC 61025:2006)", len(headers))], headers, [7, 16, 12, 40, 8, 18, 9, 22, 16, 8, 8, 8], rows

def fta_cutsets(m):
    """IEC 61025 §7 qualitative and quantitative results: minimal cut sets ranked by probability, order, contribution,
    single points of failure and common-cause warnings."""
    from . import fta as FT
    trees = fault_trees(m); rows = []
    for tid, t in trees.items():
        a = FT.analyse(t, trees)
        if a.get("errors"): continue
        ccf = {x for _, sh in a["ccf"] for x in sh}
        rows.append([tid, "TOP", t["name"], "", f"{a['top_mcub']:.2e}", "100%", f"rare-event {a['top_rare']:.2e}; " + ", ".join(f"{v} of order {k}" for k, v in a["orders"].items()), "; ".join(f"{g}: {', '.join(sh)} under every input" for g, sh in a["ccf"]) or ""])
        for i, (c, qc) in enumerate(a["cut_sets"], 1):
            txt = " AND ".join(f"{x} ({a['leaves'][x].get('text', '')[:48]})" for x in c)
            rows.append([tid, i, txt, len(c), f"{qc:.2e}", f"{(qc / a['top_mcub'] if a['top_mcub'] else 0):.1%}", "single point of failure" if len(c) == 1 else "", "common cause: " + ", ".join(sorted(set(c) & ccf)) if set(c) & ccf else ""])
    headers = ["Tree", "Rank", "Minimal cut set", "Order", "q (cut set)", "Share of top", "Finding", "Common cause"]
    return [("MINIMAL CUT SETS AND TOP-EVENT PROBABILITY (IEC 61025 §7)", len(headers))], headers, [7, 5, 70, 5, 9, 8, 20, 24], rows

def drbfm(m):
    """SAE J2886 DRBFM worksheet per change point (architecture decision): what changed (from / to), concerns about the change,
    causes, effects on the customer and their severity, design actions to remove the concern, verification and results,
    responsibility. Concerns, causes and effects come from the DFMEA rows of the functions the change touches."""
    rows = []; fm = D.fmea(m); teams = m.get("teams", {})
    for ad, a in m["arch_decisions"].items():
        im = D.impact(m, ad)
        funcs = sorted({f for r in a["reqs"] for f, fv in m["functions"].items() if r in fv["reqs"]})
        hm = [x for x in fm if x["element"] in funcs and x["AP"] in ("H", "M")]
        acts = [ac for x in hm for ac in (x.get("actions") or [])]
        tests = sorted({t for x in hm for t in x["tests"]}); st = {t: m["tests"].get(t, {}).get("status", "") for t in tests}
        own = sorted({(teams.get(ac.get("owner")) or {}).get("lead") or ac.get("owner", "") for ac in acts if ac.get("owner")})
        rows.append([ad, a["title"], a.get("change_from") or "new design", a["decision"], "; ".join(a.get("concerns") or a.get("consequences", [])) or "; ".join(sorted({x["mode"] for x in hm}))[:240],
                     "; ".join(sorted({x["cause"] for x in hm}))[:240], "; ".join(sorted({f"{x['effect']} (S{x['S']})" for x in hm}))[:240], ", ".join(funcs),
                     "; ".join(sorted({ac.get("action", "") for ac in acts if ac.get("type", "prevention") == "prevention"}))[:300] or a["rationale"],
                     ", ".join(tests) or "—", ", ".join(im["tests_to_rerun"]) or "—", "; ".join(f"{t} {s_}" for t, s_ in st.items() if s_) or "—", ", ".join(own)])
    groups = [("CHANGE POINT", 4), ("CONCERNS (GD³ creative worry)", 4), ("DESIGN ACTIONS", 1), ("EVALUATION", 3), ("", 1)]
    headers = ["Change point", "Change", "Changed from", "Changed to", "Concerns about the change", "Causes / factors", "Effect on customer (severity)", "Functions affected",
               "Design actions to remove the concern", "Verification", "Tests to re-run (impact)", "Results", "Responsibility"]
    return groups, headers, [7, 18, 16, 22, 30, 28, 28, 10, 32, 14, 14, 18, 14], rows

def dependency_matrix(m, rows_kind, cols_kind):
    """Generic dependency matrix (the Cameo 'dependency matrix'): rows × columns, cell = relation names from the trace graph."""
    E = D.trace(m); rk = m[rows_kind]; ck = m[cols_kind]; cell = {}
    for a, rel, b in E:
        if a in rk and b in ck: cell.setdefault((a, b), set()).add(rel)
        if b in rk and a in ck: cell.setdefault((b, a), set()).add(rel + " ←")
    def nm(k, i): v = m[k][i]; return v.get("name") or v.get("text", "")[:30] or v.get("title", "") or i
    headers = [f"{rows_kind} ↓ / {cols_kind} →"] + [f"{c} {nm(cols_kind, c)[:18]}" for c in ck]
    rows = [[f"{r} {nm(rows_kind, r)[:30]}"] + ["; ".join(sorted(cell.get((r, c), []))) for c in ck] for r in rk]
    rows = [r for r in rows if any(x for x in r[1:])]
    return [(f"DEPENDENCY MATRIX {rows_kind} × {cols_kind}", len(headers))], headers, [26] + [12] * len(ck), rows

FORMS.update({
    "n2": ("N² diagram — physical", "Interface N² matrix over parts (DoD SE Fundamentals / NASA SE Handbook)", n2),
    "n2l": ("N² diagram — logical", "Interface N² matrix over logical components", n2_logical),
    "icd": ("Interface Control Document index", "One row per interface: sides, items, characteristics, trace (MIL-STD-961/NASA ICD outline)", icd),
    "pugh": ("Trade studies — Pugh / weighted matrix", "Decision matrix per trade study (Pugh 1981; INCOSE SEH §4.3)", pugh),
    "fta": ("Fault trees", "IEC 61025:2006 symbols and event table; gate logic, probabilities and trace to the DFMEA", fta),
    "icd_pins": ("ICD connector pin-out", "Pin, signal, direction, type and rating per connector (ICD detail, NASA SE Handbook App. L)", icd_pins),
    "ppap": ("PPAP status", "AIAG PPAP 4th ed.: submission level, 18 elements and Part Submission Warrant per part", ppap),
    "fta_cutsets": ("FTA minimal cut sets", "Minimal cut sets, top-event probability, single points of failure, common cause (IEC 61025 §7)", fta_cutsets),
    "drbfm": ("DRBFM", "Design Review Based on Failure Mode — change-focused review of each architecture decision (Toyota GD³)", drbfm),
})

MATRIX_PAIRS = [("requirements", "functions"), ("functions", "parts"), ("requirements", "tests"), ("needs", "requirements"), ("regulations", "requirements"), ("logical_components", "parts"), ("functions", "logical_components"), ("constraints", "tests")]


# ---------------------------------------------------------------------------------------------------------------------
# Whole-company forms: manufacturing, supply chain, program, quality/field

def _chars(ps):
    out = []
    for c in ps.get("characteristics") or []:
        out.append(c if isinstance(c, dict) else {"name": str(c)})
    return out

def pfmea(m):
    """AIAG-VDA PFMEA: process steps × process guide words (candidates), rows from fm_assessments with element = process step."""
    fm = [f for f in D.fmea(m) if f["kind"] == "process"]; rows = []
    for i, f in enumerate(fm, 1):
        ps = m["process_steps"][f["element"]]
        acts = f.get("actions") or []
        rows.append([i, f["id"], ps["station"] + (f" / {ps['machine']}" if ps.get("machine") else ""), ps["name"], f.get("char") or ", ".join(c["name"] for c in _chars(ps)), f["effect"], f["S"], f["mode"], f["cause"], f["controls"] or ps.get("controls", ""), f["O"],
                     "; ".join(f"{t} {m['tests'][t]['name']}" for t in f["tests"] if t in m["tests"]) or (f"EOL {ps['eol_test']}" if ps.get("eol_test") else "—"), f["D"], f["AP"], f.get("filter") or ("SC" if f["S"] >= 9 else ("CC" if f["S"] >= 7 else "")),
                     "; ".join(a.get("action", "") for a in acts) or ("None required (AP L)" if f["AP"] == "L" else "— action required"), "; ".join(sorted({_who(m, a.get("owner")) for a in acts if a.get("owner")})), " / ".join(sorted({a.get("status", "open") for a in acts})) or ("Not required" if f["AP"] == "L" else "Open")])
    groups = [("", 2), ("STRUCTURE / PROCESS STEP", 3), ("FAILURE ANALYSIS", 4), ("RISK ANALYSIS", 6), ("OPTIMIZATION", 3)]
    headers = ["#", "FM id", "Station / machine", "Process step", "Product / process characteristic", "Failure effect (FE)", "S", "Failure mode (FM)", "Failure cause (FC)", "Prevention control", "O", "Detection control (incl. EOL test)", "D", "AP", "SC/CC", "Action", "Responsible", "Status"]
    return groups, headers, [4, 8, 18, 24, 26, 30, 5, 28, 30, 28, 5, 28, 5, 5, 5, 28, 16, 10], rows

def _cp_phase(m):
    gs = m.get("gates", {}); passed = lambda g: (gs.get(g) or {}).get("status") == "passed"
    return "Production" if passed("MP") else ("Pre-Launch (Safe Launch)" if passed("DVT") or passed("EVT") else ("Prototype" if gs else ""))

def control_plan(m):
    """AIAG Control Plan Reference Manual 1st ed. (2024): header block (plan number, phase, part, organisation, core team,
    approvals, dates) and the columns part/process number, process name, machine/device/jig/tools, characteristic number,
    product and process characteristic, special characteristic class, specification/tolerance, evaluation/measurement
    technique, sample size, frequency, control method, reaction plan. Pre-Launch adds the Safe Launch control."""
    rows = []; fm = D.fmea(m); phase = _cp_phase(m); pre = phase.startswith("Pre-Launch")
    for p, ps in sorted(m.get("process_steps", {}).items(), key=lambda kv: kv[1].get("seq", 0)):
        fms = [f for f in fm if f["element"] == p]
        for n, c in enumerate(_chars(ps) or [{"name": "—"}], 1):
            eol = m["tests"].get(ps.get("eol_test"), {}) if ps.get("eol_test") else {}
            sc = c["sc"] if "sc" in c else ("SC" if any(f["S"] >= 9 for f in fms) else "")
            prod_c, proc_c = (c["name"], "") if c.get("kind", "product") == "product" else ("", c["name"])
            safe = ("100 % inspection until 3 consecutive lots / 30 days with zero defects, then plan frequency" if sc in ("SC", "CC") else "doubled frequency for the first 30 days") if pre else ""
            rows.append([f"{ps.get('seq', '')}", p, ps["name"], ps.get("machine") or ps["station"], f"{ps.get('seq', '')}.{n}", prod_c, proc_c, sc, c.get("spec") or eol.get("passfail", ""),
                         c.get("method") or (eol.get("name", "") if eol else ""), c.get("size", ""), c.get("freq", ""), c.get("control") or ps.get("controls", ""), c.get("reaction", ""), safe,
                         ", ".join(f["id"] for f in fms)])
    groups = [("PROCESS", 4), ("CHARACTERISTICS", 4), ("METHODS", 5), ("", 3)]
    headers = ["Part / process number", "Step id", "Process name / operation description", "Machine, device, jig, tools for mfg.", "No.", "Product", "Process", "Special char. class",
               "Product / process specification / tolerance", "Evaluation / measurement technique", "Sample size", "Sample frequency", "Control method", "Reaction plan", "Safe Launch control (Pre-Launch)", "PFMEA rows"]
    return groups, headers, [6, 6, 22, 22, 5, 20, 16, 7, 22, 22, 7, 10, 24, 28, 22, 12], rows

def fmea_header(m, kind):
    """AIAG-VDA FMEA Step 1 planning and preparation header (form sheet top block)."""
    meta = m.get("meta") or {}; teams = m.get("teams", {}); b = meta.get("business") or {}
    lead = lambda t: (teams.get(t) or {}).get("lead") or ""
    passed = sorted(str(g.get("date")) for g in m.get("gates", {}).values() if g.get("date") and g.get("status") == "passed")
    hist = sorted(str(a.get("history", ""))[-30:] for a in m["fm_assessments"].values() if a.get("history"))
    core = ("TM-REL", "TM-SAFE", "TM-THERM", "TM-CTRL", "TM-BREW", "TM-DQ", "TM-SE") if kind == "D" else ("TM-MFG", "TM-IND", "TM-LQ", "TM-SQ", "TM-QA", "TM-REL")
    return [("Company name", meta.get("company") or meta.get("name", "")), ("Engineering location", (b.get("engineering_location") or b.get("plant") or "") if kind == "D" else (b.get("plant") or "")), ("Customer name", b.get("customer") or "consumers (retail and D2C)"),
            ("Model year / program(s)", f"{meta.get('name', '')}, launch {b.get('launch_date') or b.get('launch', '')}".strip(", ")), ("Subject", f"{meta.get('name', '')} {'design' if kind == 'D' else 'process'}"),
            (f"{kind}FMEA start date", passed[0] if passed else ""), (f"{kind}FMEA revision date", passed[-1] if passed else ""), (f"{kind}FMEA ID number", f"{kind}FMEA-{meta.get('name', 'X')[:3].upper()}-001"),
            ("Cross-functional team", ", ".join(x for x in (lead(t) for t in core) if x)), ("Design responsibility" if kind == "D" else "Process responsibility", lead("TM-REL" if kind == "D" else "TM-MFG")),
            ("Confidentiality level", "Business use")]

def dvpr_header(m):
    meta = m.get("meta") or {}; teams = m.get("teams", {}); top = next((p for p, v in m["parts"].items() if not v.get("parent")), "")
    nxt = next((g for g, v in sorted(m.get("gates", {}).items(), key=lambda kv: str(kv[1].get("date"))) if v.get("status") != "passed"), "")
    return [("DVP&R number", f"DVPR-{meta.get('name', 'X')[:3].upper()}-001"), ("Part name / number", f"{meta.get('name', '')} / {top}"), ("Model / program", meta.get("name", "")),
            ("Responsible engineer", (teams.get("TM-TEST") or {}).get("lead", "")), ("Next gate", nxt), ("Report date", max([str(r.get("date")) for r in m.get("test_runs", {}).values()] or [""]))]

def control_plan_header(m):
    meta = m.get("meta") or {}; teams = m.get("teams", {})
    lead = lambda t: (teams.get(t) or {}).get("lead") or ""
    gates = m.get("gates", {}); dates = sorted(str(g.get("date")) for g in gates.values() if g.get("date") and g.get("status") == "passed")
    revd = sorted(str(v.get("released")) for v in m.get("change_orders", {}).values() if v.get("released"))
    top = next((p for p, v in m["parts"].items() if not v.get("parent")), "")
    eco = sorted((v.get("released") or "", k) for k, v in m.get("change_orders", {}).items() if v.get("status") == "released")
    return [("Control plan number", f"CP-{meta.get('name', 'X')[:3].upper()}-001"), ("Phase", _cp_phase(m)),
            ("Part number / latest change level", f"{top} rev {m['parts'].get(top, {}).get('attrs', {}).get('rev', '')}" + (f", {eco[-1][1]}" if eco else "")), ("Part name / description", meta.get("name", "")),
            ("Organization / plant", (meta.get("business") or {}).get("plant") or "Line 1"), ("Key contact", lead("TM-MFG") or lead("TM-QA")),
            ("Core team", ", ".join(x for x in (lead(t) for t in ("TM-MFG", "TM-QA", "TM-LQ", "TM-IND", "TM-SE", "TM-SQ")) if x)),
            ("Organization approval / date", (lead("TM-QA") + " / " + (dates[-1] if dates else "")) if lead("TM-QA") else ""), ("Customer engineering approval / date", "not required (OEM)"),
            ("Date (orig.)", dates[0] if dates else ""), ("Date (rev.)", max([d for d in (revd[-1] if revd else "", dates[-1] if dates else "") if d] or [""]))]

def avl(m):
    rows = []
    for p, pv in m["parts"].items():
        if pv.get("parent") is None and not pv.get("make_buy"): continue
        sp = m.get("suppliers", {}).get(pv.get("supplier") or "", {})
        rows.append([p, pv["name"], pv.get("discipline", ""), pv.get("make_buy", ""), pv.get("lifecycle", "active"), pv.get("supplier") or "", sp.get("name", ""), sp.get("status", ""), sp.get("country", ""), sp.get("lead_time_d", ""), (m["suppliers"][sp["second_source"]]["name"] if sp.get("second_source") in m.get("suppliers", {}) else ""), pv.get("attrs", {}).get("cost_usd", ""), pv.get("attrs", {}).get("mass_g", ""), sp.get("risk", "")])
    headers = ["Part", "Name", "Discipline", "Make/buy", "Lifecycle", "Supplier id", "Supplier", "Status", "Country", "Lead time (d)", "Second source", "Cost (USD)", "Mass (g)", "Supply risk"]
    return [("APPROVED VENDOR LIST / SOURCING", len(headers))], headers, [7, 22, 10, 8, 9, 9, 20, 9, 9, 9, 18, 9, 8, 20], rows

def risk_register(m):
    """ISO 31000:2018 risk register: category, risk statement (cause, event, consequence), owner, likelihood × impact on a 5×5
    matrix, response strategy (avoid, mitigate, transfer, accept), treatment, residual rating, status and review date."""
    rows = []; teams = m.get("teams", {})
    cat_of = lambda t: {"TM-PROC": "supply", "TM-SC": "supply", "TM-SQ": "supply", "TM-COMP": "compliance", "TM-SAFE": "safety", "TM-REL": "technical", "TM-MFG": "manufacturing",
                        "TM-IND": "manufacturing", "TM-FIN": "cost", "TM-PM": "schedule"}.get(t or "", "technical")
    lvl = lambda sc: "H" if sc >= 15 else "M" if sc >= 8 else "L"
    for r, rv in m.get("risks", {}).items():
        p_, i_ = int(rv["prob"]), int(rv["impact"]); score = p_ * i_
        closed = rv.get("status") == "closed"
        rp, ri = int(rv.get("residual_prob") or (1 if closed else max(1, p_ - 1) if rv.get("mitigation") else p_)), int(rv.get("residual_impact") or i_)
        rows.append([r, rv.get("category") or cat_of(rv.get("team")), rv["title"], rv.get("cause", ""), rv.get("consequence", ""), rv.get("owner", ""), (teams.get(rv.get("team")) or {}).get("name", ""),
                     p_, i_, score, lvl(score), rv.get("response") or ("mitigate" if rv.get("mitigation") else "accept"), rv.get("mitigation", ""), rp * ri, lvl(rp * ri), rv.get("status", "open"), rv.get("review", ""), ", ".join(rv.get("links", []))])
    rows.sort(key=lambda r: -r[9])
    groups = [("RISK IDENTIFICATION", 7), ("ANALYSIS (5×5)", 4), ("TREATMENT", 2), ("RESIDUAL", 2), ("", 3)]
    headers = ["Risk", "Category", "Risk statement", "Cause", "Consequence", "Owner", "Team", "Likelihood (1-5)", "Impact (1-5)", "Score", "Level", "Response", "Treatment / mitigation",
               "Residual score", "Residual level", "Status", "Review date", "Linked elements"]
    return groups, headers, [6, 9, 26, 20, 20, 11, 11, 7, 7, 5, 5, 8, 30, 6, 6, 7, 9, 14], rows

def fracas(m):
    """MIL-HDBK-2155 FRACAS log: report, where found, item and life at failure, symptom, failure mode (DFMEA), root-cause
    category and cause, corrective action and its 8D, closure verification and status."""
    rows = []; fm = D.fmea(m)
    for e, ev in sorted(m.get("field_events", {}).items(), key=lambda kv: kv[1]["date"], reverse=True):
        f = next((x for x in fm if ev.get("fm") and ev.get("fm") in (x["id"], x.get("key"))), None)
        rows.append([e, ev["date"], ev.get("found_in", "field"), ev.get("unit", ""), ev.get("life", ""), ev["symptom"], ev.get("count", 1), ev.get("severity", ""),
                     ", ".join(m["parts"][p]["name"] for p in ev.get("parts", []) if p in m["parts"]), (f["id"] + " (" + ev["fm"] + ")") if f and f["id"] != ev.get("fm") else ev.get("fm", ""),
                     f["mode"] if f else "— not tied to a failure mode", f["AP"] if f else ev.get("ap", ""), ev.get("root_cause_category", ""), ev.get("root_cause", ""), ev.get("corrective") or ev.get("disposition", ""),
                     ev.get("capa", "") or ev.get("eight_d", ""), ev.get("verification", ""), ev.get("status", "open"), ev.get("closed", "")])
    groups = [("FAILURE REPORT", 9), ("ANALYSIS", 5), ("CORRECTIVE ACTION", 5)]
    headers = ["Event", "Date", "Found in", "Unit / lot", "Life at failure", "Symptom", "Count", "Severity", "Failed item", "FM id", "Failure mode (DFMEA)", "AP", "Root-cause category", "Root cause",
               "Corrective action", "CAPA / 8D", "Closure verification", "Status", "Closed"]
    return groups, headers, [7, 9, 8, 10, 9, 30, 5, 7, 18, 10, 26, 4, 12, 26, 26, 12, 22, 8, 9], rows

def work_items(m):
    rows = []
    order = {"blocked": 0, "open": 1, "in_progress": 2, "done": 3}
    for w, wv in sorted(m.get("work_items", {}).items(), key=lambda kv: (order.get(kv[1]["status"], 9), kv[1].get("due", ""))):
        rows.append([w, wv["title"], wv.get("priority", "P2"), wv["status"], wv["owner"], m.get("teams", {}).get(wv.get("team"), {}).get("name", ""), wv.get("due", ""), wv.get("gate") or "", ", ".join(wv.get("links", [])), wv.get("notes", "")])
    headers = ["Item", "Title", "Priority", "Status", "Owner", "Team", "Due", "Gate", "Linked elements", "Notes"]
    return [("WORK ITEMS", len(headers))], headers, [7, 34, 6, 10, 12, 12, 10, 6, 20, 24], rows

def findings_log(m):
    rows = []
    sev = {"critical": 0, "major": 1, "minor": 2}
    for f, fv in sorted(m.get("findings", {}).items(), key=lambda kv: (kv[1]["status"] == "closed", sev.get(kv[1]["severity"], 9))):
        rows.append([f, fv["title"], fv["severity"], fv["status"], fv.get("source", ""), fv.get("element", ""), fv.get("owner", ""), fv.get("action", ""), fv.get("due", ""), fv.get("gate") or "", fv.get("closed", "")])
    headers = ["Finding", "Title", "Severity", "Status", "Source", "Element", "Owner", "Action", "Due", "Gate", "Closed"]
    return [("FINDINGS (REVIEWS, AUDITS, TESTS, FIELD)", len(headers))], headers, [7, 34, 8, 8, 9, 10, 12, 30, 10, 6, 10], rows

def handoffs_board(m):
    rows = []; teams = m.get("teams", {})
    for h, hv in sorted(m.get("handoffs", {}).items(), key=lambda kv: (kv[1]["status"] != "pending", kv[1].get("due", ""))):
        rows.append([h, teams.get(hv["from_team"], {}).get("name", hv["from_team"]), teams.get(hv["to_team"], {}).get("name", hv["to_team"]), hv["what"], ", ".join(hv.get("elements", [])), hv.get("gate") or "", hv.get("due", ""), hv["status"], hv.get("accepted_by", ""), hv.get("note", "")])
    headers = ["Handoff", "From team", "To team", "Evidence / deliverable", "Elements", "Gate", "Due", "Status", "Accepted by", "Note"]
    return [("CROSS-FUNCTIONAL HANDOFFS", len(headers))], headers, [7, 14, 14, 32, 20, 6, 10, 9, 14, 24], rows

FORMS.update({
    "pfmea": ("PFMEA — AIAG & VDA", "Process FMEA over the process flow (process steps × process guide words)", pfmea),
    "control_plan": ("Control plan", "AIAG Control Plan 1st ed. (2024): header, characteristics, methods, reaction plan, Safe Launch", control_plan),
    "avl": ("AVL / sourcing", "Approved vendor list: supplier, status, lead time, second source, cost, lifecycle", avl),
    "risks": ("Program risk register", "5×5 probability × impact with owners and mitigations", risk_register),
    "fracas": ("FRACAS", "MIL-HDBK-2155 failure reporting, root cause, corrective action and closure, tied to the DFMEA", fracas),
    "work_items": ("Work items", "Program tasks with owners, teams, due dates, gates and linked elements", work_items),
    "findings": ("Findings", "Review, audit, test and field findings with closure", findings_log),
    "handoffs": ("Handoffs", "Cross-functional evidence handoffs between teams, pending until accepted", handoffs_board),
})

from . import business as _B
FORMS.update(_B.FORMS)   # claims, cost, markets, staffing
from . import ops as _OPS
FORMS.update(_OPS.FORMS)   # eco, work_orders, purchase_orders
from . import maturity as _MAT
FORMS.update(_MAT.FORMS)   # trl, cda
from . import correctness as _COR
from . import sysmodel as _SYS, dse as _DSE, doe as _DOE
FORMS["doe"] = ("Design of experiments and robust design", "Run matrix, effects with aliases and significance, response surface, robust settings by S/N and the confirmation run", _DOE.form)
from . import tolerance as _TOL, reliability as _REL, msa as _MSA
FORMS["tolerance"] = ("Tolerance stack analysis", "Worst case, RSS and Monte Carlo for each stack, with yield, Cpk and each contributor's share of the variance", _TOL.form)
FORMS["reliability"] = ("Reliability: Weibull and demonstration", "Weibull fit of life data with suspensions, reliability at the mission with a lower confidence bound, B10, and the demonstration test size", _REL.form)
FORMS["msa"] = ("Gauge R&R (measurement system analysis)", "Crossed gauge R&R by ANOVA: repeatability, reproducibility, %GRR of tolerance and total variation, distinct categories", _MSA.form)
FORMS["system_model"] = ("System model: natural modes", "Natural frequencies of the executable system model, what moves in each, and the requirement checks", _SYS.form)
FORMS["design_space"] = ("Design-space exploration", "Every design scored by the system model, feasibility, Pareto set, weighted pick and what each requirement costs", _DSE.form)
FORMS["correctness"] = ("Engineering correctness", "Consistency of quantities, physics, ratings, limits and verification coverage across the model (Launch correctness checks)", _COR.form)


# ---------------------------------------------------------------------------------------------------------------------
# Configuration, process and record artifacts that companies keep alongside the forms above

def bom(m):
    """Indented bill of materials from the part tree: level, part number, revision, qty, UoM, make/buy, supplier, cost, mass, lifecycle."""
    parts = m["parts"]; kids = {}
    for p, v in parts.items(): kids.setdefault(v.get("parent"), []).append(p)
    rows = []; roots = [p for p, v in parts.items() if v.get("parent") not in parts]
    def walk(p, lvl):
        v = parts[p]; a = v.get("attrs") or {}; sup = m.get("suppliers", {}).get(v.get("supplier") or "", {})
        rows.append([lvl, ("· " * lvl) + p, v["name"], a.get("rev", ""), a.get("qty", 1), a.get("uom", "ea"), v.get("make_buy", ""), sup.get("name", "") if sup else "", a.get("mpn", ""),
                     a.get("cost_usd", ""), a.get("mass_g", ""), v.get("lifecycle", "active"), v.get("discipline", ""), m.get("teams", {}).get(v.get("owner_team"), {}).get("name", ""), a.get("last_eco", "")])
        for c in sorted(kids.get(p, [])): walk(c, lvl + 1)
    for r in sorted(roots): walk(r, 0)
    headers = ["Level", "Part number", "Description", "Rev", "Qty", "UoM", "Make/buy", "Supplier", "MPN", "Unit cost (USD)", "Mass (g)", "Lifecycle", "Discipline", "Owner", "Last ECO"]
    return [("INDENTED BILL OF MATERIALS (from the part tree)", len(headers))], headers, [5, 14, 30, 5, 4, 4, 7, 22, 14, 8, 7, 8, 9, 14, 8], rows

FLOW_SYMBOL = {"operation": "○ operation", "inspection": "□ inspection", "operation+inspection": "⊡ operation with inspection", "transport": "⇨ transport", "storage": "▽ storage", "delay": "D delay"}

def _step_type(ps):
    if ps.get("type"): return ps["type"]
    t = (ps.get("name", "") + " " + ps.get("station", "")).lower()
    if any(w in t for w in ("test", "inspect", "leak", "ict", "check", "eol", "end-of-line")): return "inspection" if not any(w in t for w in ("flash", "program")) else "operation+inspection"
    if any(w in t for w in ("store", "warehouse", "stock")): return "storage"
    if any(w in t for w in ("move", "transfer", "ship", "transport")): return "transport"
    return "operation"

def pfd_steps(m):
    """The process flow including receiving, inter-station moves and storage around the authored steps."""
    steps = sorted(m.get("process_steps", {}).items(), key=lambda kv: kv[1].get("seq", kv[1].get("order", 0)))
    buy = [p for p, v in m["parts"].items() if v.get("make_buy") == "buy"]
    out = [("RCV", {"name": "Receive purchased parts", "station": "Receiving dock", "type": "transport", "parts": buy[:6]}),
           ("IQC", {"name": "Incoming inspection (AQL sampling per supplier lot)", "station": "IQC", "type": "inspection", "parts": buy[:6]}),
           ("STO", {"name": "Store in kitting supermarket (FIFO)", "station": "Warehouse", "type": "storage"})]
    for p, ps in steps: out.append((p, ps))
    out.append(("FG", {"name": "Store finished goods, ship FCA", "station": "Warehouse", "type": "storage"}))
    return out

def pfd(m):
    """AIAG APQP 3rd ed. process flow diagram (tabular companion to the drawing): every step with its flow symbol, inputs,
    machine, characteristics, controls and the PFMEA rows it carries, from receiving to shipping."""
    fm = D.fmea(m); rows = []; steps = pfd_steps(m)
    for i, (p, ps) in enumerate(steps):
        fms = [f for f in fm if f["element"] == p]; nxt = steps[i + 1][0] if i + 1 < len(steps) else "customer"
        rows.append([ps.get("seq", "") or "", p, FLOW_SYMBOL[_step_type(ps)], ps["name"], ps.get("station", ""), ps.get("machine", ""),
                     ", ".join(m["parts"][x]["name"] for x in ps.get("parts", []) if x in m["parts"]), ", ".join(c["name"] for c in _chars(ps)), ps.get("controls", ""), ps.get("cycle_s", "") or "",
                     (m["tests"].get(ps.get("eol_test"), {}) or {}).get("name", "") if ps.get("eol_test") else "", f"{len(fms)} ({sum(1 for f in fms if f['AP'] == 'H')} H)" if fms else "", nxt])
    headers = ["Seq", "Step", "Symbol", "Operation", "Station", "Machine / fixture", "Inputs (parts)", "Characteristics", "Controls", "Cycle (s)", "Test", "PFMEA rows", "Next"]
    return [("PROCESS FLOW DIAGRAM (AIAG APQP 3rd ed.; PFMEA and control plan follow this sequence)", len(headers))], headers, [5, 6, 14, 26, 12, 24, 24, 24, 22, 6, 14, 8, 7], rows

def pfd_svg(m):
    """Vertical process flow chart with the flow symbols, one step per row, with the station and key characteristic."""
    steps = pfd_steps(m); H = 70; W = 900; y0 = 40
    esc = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    P = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {y0 + H * len(steps) + 40}" font-family="Helvetica,Arial,sans-serif" font-size="12">',
         '<style>.s{fill:#fff;stroke:#222;stroke-width:1.4}.l{stroke:#222;stroke-width:1.2;fill:none}.m{fill:#555;font-size:10.5px}.b{font-weight:bold}</style>',
         f'<text x="20" y="22" class="b">Process flow diagram: {esc((m.get("meta") or {}).get("name", ""))}</text>']
    cx = 90
    for i, (p, ps) in enumerate(steps):
        y = y0 + i * H + 20; ty = _step_type(ps); r = 16
        if i: P.append(f'<path class="l" d="M{cx},{y - H + r + 4} V{y - r}"/>')
        if ty == "operation": P.append(f'<circle class="s" cx="{cx}" cy="{y}" r="{r}"/>')
        elif ty == "inspection": P.append(f'<rect class="s" x="{cx - r}" y="{y - r}" width="{2 * r}" height="{2 * r}"/>')
        elif ty == "operation+inspection": P.append(f'<rect class="s" x="{cx - r}" y="{y - r}" width="{2 * r}" height="{2 * r}"/><circle class="s" cx="{cx}" cy="{y}" r="{r - 4}"/>')
        elif ty == "transport": P.append(f'<path class="s" d="M{cx - r},{y - 8} H{cx + 2} V{y - r} L{cx + r + 4},{y} L{cx + 2},{y + r} V{y + 8} H{cx - r} Z"/>')
        elif ty == "storage": P.append(f'<path class="s" d="M{cx - r},{y - r + 2} H{cx + r} L{cx},{y + r} Z"/>')
        else: P.append(f'<path class="s" d="M{cx - r},{y - r} H{cx} A{r},{r} 0 0 1 {cx},{y + r} H{cx - r} Z"/>')
        P.append(f'<text x="{cx - 60}" y="{y + 4}" class="m">{esc(ps.get("seq", "") or "")}</text><text x="{cx + 34}" y="{y - 3}" class="b">{esc(p)}  {esc(ps["name"])}</text>')
        ch = ", ".join(c["name"] for c in _chars(ps))[:110]
        P.append(f'<text x="{cx + 34}" y="{y + 13}" class="m">{esc(ps.get("station", ""))}{" · " + esc(ps.get("machine", ""))[:70] if ps.get("machine") else ""}{"  |  " + esc(ch) if ch else ""}</text>')
    lg = [("operation", "○"), ("inspection", "□"), ("operation+inspection", "⊡"), ("transport", "⇨"), ("storage", "▽")]
    P.append(f'<text x="20" y="{y0 + H * len(steps) + 25}" class="m">Symbols: ' + "   ".join(f"{s} {k}" for k, s in lg) + "</text></svg>")
    return "\n".join(P)

def special_chars(m):
    """Special characteristics list (AIAG APQP; IATF 16949 §8.3.3.3): SC/CC from the DFMEA and PFMEA, carried to the control plan and drawings."""
    rows = []; fm = D.fmea(m)
    for f in fm:
        cls = f.get("filter") or ("SC" if f["S"] >= 9 else ("CC" if f["S"] >= 7 and f["kind"] == "process" else ""))
        if cls not in ("SC", "CC"): continue
        cp = []
        if f["kind"] == "process":
            cp = [f"{m['process_steps'][f['element']].get('seq', '')}.{n}" for n, c in enumerate(_chars(m["process_steps"][f["element"]]), 1) if c.get("sc") in ("SC", "CC")]
        rows.append([f["id"], cls, "process" if f["kind"] == "process" else "design", f["element"], f["element_name"], f["mode"], f["effect"], f["S"], ", ".join(f["tests"]) or "—", ", ".join(cp) or ("drawing / spec" if f["kind"] != "process" else "—"), ", ".join(f.get("parts", [])[:3])])
    for p, ps in m.get("process_steps", {}).items():
        for n, c in enumerate(_chars(ps), 1):
            if c.get("sc") in ("SC", "CC"): rows.append([f"CP {ps.get('seq', '')}.{n}", c["sc"], "control plan", p, ps["name"], c["name"], c.get("spec", ""), "", c.get("method", ""), f"{ps.get('seq', '')}.{n}", ", ".join(ps.get("parts", []))])
    headers = ["Source", "Class", "Origin", "Element", "Element name", "Characteristic / failure mode", "Effect or spec", "S", "Verified by", "Control plan line", "Parts"]
    return [("SPECIAL CHARACTERISTICS (SC safety/regulatory, CC critical fit/function)", len(headers))], headers, [9, 5, 9, 8, 24, 30, 30, 4, 18, 10, 18], rows

def test_log(m):
    """Test report log: every run with date, unit, station, operator, measured values against limits and the build revision."""
    rows = []
    for r, v in sorted(m.get("test_runs", {}).items(), key=lambda kv: (str(kv[1].get("date", "")), kv[0])):
        t = m["tests"].get(v["test"], {}); lim = v.get("limits") or {}
        rows.append([r, str(v.get("date", "")), v["test"], t.get("name", ""), v.get("rev") or "", v.get("unit", ""), v.get("station", ""), v.get("operator", ""),
                     "; ".join(f"{k}={x}" for k, x in (v.get("metrics") or {}).items()), "; ".join(f"{k} {x}" for k, x in lim.items()), v.get("result", ""), v.get("notes", "")])
    headers = ["Run", "Date", "Test", "Test name", "Build", "Unit", "Station", "Operator", "Measured", "Limits", "Result", "Notes"]
    return [("TEST REPORT LOG (ISO/IEC/IEEE 29119-3 test log; one row per run)", len(headers))], headers, [7, 9, 7, 24, 5, 10, 16, 11, 22, 14, 6, 26], rows

def reviews(m):
    """Technical review record (IEEE 15288.2): gate, date, attendees, decision, findings raised and their state."""
    rows = []
    for r, v in sorted(m.get("reviews", {}).items(), key=lambda kv: str(kv[1].get("date", ""))):
        fs = [m.get("findings", {}).get(f, {}) for f in v.get("findings", [])]
        rows.append([r, v["name"], v.get("gate", ""), str(v.get("date", "")), ", ".join(m.get("teams", {}).get(t, {}).get("name", t) for t in v.get("attendees", [])), v.get("decision", ""),
                     "; ".join(f"{f} ({m['findings'][f]['severity']}, {m['findings'][f]['status']})" for f in v.get("findings", []) if f in m.get("findings", {})),
                     sum(1 for x in fs if x.get("status") != "closed"), v.get("notes", "")])
    headers = ["Review", "Name", "Gate", "Date", "Attendees", "Decision", "Findings raised", "Open", "Notes"]
    return [("DESIGN REVIEW RECORD (IEEE 15288.2 technical reviews)", len(headers))], headers, [6, 20, 5, 9, 34, 34, 36, 5, 30], rows

FORMS.update({
    "bom": ("Indented BOM", "Bill of materials from the part tree: level, rev, qty, supplier, cost (EIA-649 configuration item list)", bom),
    "pfd": ("Process flow", "Operation sequence with inputs, machine, characteristics and PFMEA rows (AIAG APQP process flow)", pfd),
    "special_chars": ("Special characteristics", "SC/CC from the FMEAs carried to the control plan (AIAG APQP; IATF 16949 §8.3.3.3)", special_chars),
    "test_log": ("Test report log", "Every test run with unit, station, measured values, limits and result (ISO/IEC/IEEE 29119-3)", test_log),
    "reviews": ("Design reviews", "Gate reviews with attendees, decisions and findings (IEEE 15288.2)", reviews),
})


# ---------------------------------------------------------------------------------------------------------------------
# Business case derived from the model (bizcase.py): unit economics, 5-year P&L with DCF, NPV sensitivity

def _usd(x, d=0): return "" if x is None else (f"-${abs(x):,.{d}f}" if round(x, d) < 0 else f"${abs(x) if round(x, d) == 0 else x:,.{d}f}")

def unit_economics(m):
    from . import bizcase as BC
    r = BC.compute(m); u = r["unit"]; I = r["inputs"]; rows = []
    for ch in u["rows"]:
        rows.append([ch["channel"], f"{ch['mix']:.0%}", _usd(ch["msrp"], 2), f"{ch['retailer_margin']:.0%}", _usd(ch["net_price"], 2), _usd(-ch["returns"], 2), _usd(ch["net_revenue"], 2),
                     _usd(-ch["cogs"], 2), _usd(ch["contribution"], 2), f"{ch['cm_pct']:.1%}"])
    rows.append(["Blended", "100%", _usd(I["price"], 2), "", "", "", _usd(u["net_revenue"], 2), _usd(-u["cogs_total"], 2), _usd(u["contribution"], 2), f"{u['cm_pct']:.1%}"])
    rows.append(["", "", "", "", "", "", "", "", "", ""])
    for k, v in u["cogs"].items():
        src = {"BOM (material)": I["src"]["bom"], "Conversion (labour + overhead)": I["src"]["conversion"], "Yield loss (rework)": I["src"]["yield"], "Warranty reserve": I["src"]["warranty"]}.get(k, "assumption (meta.business.case)")
        rows.append([f"COGS: {k}", "", "", "", "", "", "", _usd(-v, 2), "", src])
    headers = ["Channel / line", "Mix", "MSRP", "Retailer margin", "Net price", "Returns", "Net revenue", "COGS", "Contribution / unit", "Contribution % or source"]
    return [("UNIT ECONOMICS (price waterfall, derived from the model)", len(headers))], headers, [26, 6, 9, 9, 9, 8, 10, 10, 11, 46], rows

def business_case(m):
    from . import bizcase as BC
    r = BC.compute(m); I = r["inputs"]; rows = []
    for k, v in r["invest"].items():
        rows.append([f"Investment: {k}", _usd(-v), "", "", "", "", "", {"NRE (engineering and program)": I["src"]["nre"], "Tooling": I["src"]["tooling"]}.get(k, "assumption")])
    rows.append(["Year 0 cash", _usd(-r["investment"]), "", "", "", "", "", ""])
    keys = [("Units", "units", 0), ("Net revenue", "revenue", 0), ("COGS", "cogs", 0), ("Gross margin", "gross_margin", 0), ("Gross margin %", "gm_pct", None), ("Marketing", "marketing", 0),
            ("SG&A", "sga", 0), ("Sustaining engineering", "sustaining", 0), ("EBIT", "ebit", 0), ("Tax", "tax", 0), ("Cash flow", "cash", 0), ("Cumulative cash", "cumulative", 0)]
    for label, key, d in keys:
        vals = [(f"{y[key]:.1%}" if d is None else (f"{y[key]:,.0f}" if key == "units" else _usd(-y[key] if key in ("cogs", "marketing", "sga", "sustaining", "tax") else y[key]))) for y in r["years"]]
        rows.append([label, ""] + vals + [""] * (5 - len(vals)) + [""])
    pb = f"{r['payback_years']:.1f} years after launch" if r["payback_years"] is not None else "not within 5 years"
    rows.append(["NPV", _usd(r["npv"]), "", "", "", "", "", f"at {r['discount_rate']:.0%} discount rate, 5 years"])
    rows.append(["IRR", f"{r['irr']:.1%}" if r["irr"] is not None else "n/a", "", "", "", "", "", ""])
    if r.get("sunk"):
        rows.append([f"Spent to date ({r['status_date']})", _usd(r["sunk"]), "", "", "", "", "", "NRE pro rata from kickoff, plus tools already kicked off: sunk for a go/no-go decision"])
        rows.append(["NPV of remaining decision", _usd(r["npv_forward"]), "", "", "", "", "", "what the gate decides: money still to spend vs cash still to earn"])
        rows.append(["IRR of remaining decision", f"{r['irr_forward']:.0%}" if r["irr_forward"] is not None else "n/a", "", "", "", "", "", ""])
    rows.append(["Payback", pb, "", "", "", "", "", ""])
    rows.append(["Break-even units", f"{r['breakeven_units']:,.0f}" if r["breakeven_units"] else "not reached", "", "", "", "", "", f"of {r['lifetime_units']:,.0f} lifetime units"])
    headers = ["Line", "Year 0", "Year 1", "Year 2", "Year 3", "Year 4", "Year 5", "Source / note"]
    return [("BUSINESS CASE: investment, 5-year P&L and discounted cash flow (stage-gate business case)", len(headers))], headers, [28, 13, 13, 13, 13, 13, 13, 46], rows

def business_sensitivity(m):
    from . import bizcase as BC
    rows = [[s["driver"], _usd(s["low"]), _usd(s["base"]), _usd(s["high"]), _usd(s["swing"])] for s in BC.sensitivity(m)]
    headers = ["Driver", "NPV (unfavourable)", "NPV (base)", "NPV (favourable)", "Swing"]
    return [("NPV SENSITIVITY (tornado, largest swing first)", len(headers))], headers, [26, 16, 16, 16, 14], rows

FORMS.update({
    "unit_economics": ("Unit economics", "Price waterfall per channel: MSRP, retailer margin, net revenue, COGS from the model, contribution", unit_economics),
    "business_case": ("Business case", "Investment from teams and tools, 5-year P&L, NPV, IRR, payback and break-even, derived from the model", business_case),
    "business_sensitivity": ("Business sensitivity", "NPV swing for price, volume, BOM, retailer margin, warranty and conversion cost", business_sensitivity),
})


def sop_capacity(m):
    from . import bizops as BO
    r = BO.sop(m); rows = []
    for y in r["years"]:
        rows.append([f"Year {y['year']}", f"{y['demand']:,.0f}", f"{y['line_capacity']:,.0f}" if y["line_capacity"] else "", f"{y['tool_capacity']:,.0f}" if y["tool_capacity"] else "",
                     f"{y['utilisation']:.0%}" if y["utilisation"] is not None else "", f"{y['short']:,.0f}" if y["short"] else "0", y["constraint"] or "none"])
    rows.append(["", "", "", "", "", "", ""])
    for l in r["line"][:4]: rows.append([f"Line: {l['step']} {l['name']}", "", f"{l['capacity']:,.0f}", "", "", "", f"{l['cycle_s']} s / {l['parallel']} station(s) = {l['takt_s']:.0f} s"])
    for t in r["tools"][:4]: rows.append([f"Tool: {t['tool']} ({t['part']})", "", "", f"{t['capacity']:,.0f}", "", "", t["status"]])
    rows.append(["Basis", "", "", "", "", "", r["basis"]])
    headers = ["Period / resource", "Demand", "Line capacity / yr", "Tool capacity / yr", "Utilisation", "Shortfall", "Constraint / note"]
    return [("S&OP ROUGH-CUT CAPACITY (demand vs line and tool capacity)", len(headers))], headers, [30, 11, 14, 14, 10, 10, 40], rows

def org_design(m):
    from . import bizops as BO
    r = BO.org_design(m); rows = []
    for p in r["pairs"]:
        rows.append([f"{p['teams'][0]} {p['names'][0]}", f"{p['teams'][1]} {p['names'][1]}", len(p["interfaces"]), ", ".join(p["interfaces"]), ", ".join(p["joint_reviews"]) or "none",
                     "many interfaces, no joint review" if p["flag"] else ""])
    for o in r["orphan_parts"]: rows.append(["(no team)", o, "", "", "", "part on an interface with no owning team"])
    headers = ["Team A", "Team B", "Interfaces", "Interface ids", "Joint reviews", "Flag"]
    return [("ORG DESIGN: cross-team interfaces (Conway check)", len(headers))], headers, [26, 26, 10, 40, 20, 30], rows

def business_functions(m):
    from . import bizops as BO
    rows = []
    for f in BO.coverage(m):
        rows.append([f["function"], f["area"], f"{len(f['data_present'])}/{len(f['data'])}: " + ", ".join(f["data_present"]), ", ".join(f["artifacts"]) or "none", "; ".join(f["gaps"])])
    headers = ["Function", "MBA core area", "Model data present", "Launch artifacts", "Open gaps"]
    return [("BUSINESS FUNCTIONS: what the model supplies to each function", len(headers))], headers, [16, 26, 40, 30, 70], rows

FORMS.update({
    "sop_capacity": ("S&OP capacity", "Demand by year vs line bottleneck and tool capacity; names the binding constraint", sop_capacity),
    "org_design": ("Org design (Conway)", "Interfaces that cross team boundaries, joint reviews, parts with no owning team", org_design),
    "business_functions": ("Business functions map", "Every business function: model data it draws on, artifacts that serve it, open gaps", business_functions),
})


# ---------------------------------------------------------------------------------------------------------------------
# Operating model (opmodel.py): org structure with agent seats, decision rights, cadence, decision dynamics, teaming fit

def operating_model(m):
    from . import opmodel as OM
    om = OM.get(m); roles = om["roles"]; rows = []
    reports = {}
    for rid, r in roles.items():
        if r.get("reports_to"): reports.setdefault(r["reports_to"], []).append(rid)
    order = []
    def walk(r, d):
        order.append((r, d)); [walk(k, d + 1) for k in sorted(reports.get(r, []), key=lambda x: roles[x]["title"])]
    walk(next(r for r, v in roles.items() if not v.get("reports_to")), 0)
    for rid, d in order:
        r = roles[rid]
        rows.append(["  " * d + r["title"], r.get("holder") or "vacant", OM.FUNCTION_NAMES.get(r.get("unit"), r.get("unit", "")), roles.get(r.get("reports_to") or "", {}).get("title", ""),
                     r.get("seat", ""), ", ".join(r.get("agents") or []), ", ".join(r.get("teams") or []), len(reports.get(rid, [])), "yes" if r.get("core_team") else ""])
    headers = ["Seat", "Holder", "Function", "Reports to", "Seat type", "Agents in the seat", "Teams", "Direct reports", "Core team"]
    return [(f"OPERATING MODEL: {om.get('template_name', '')} (adopted {om.get('adopted', '')})", len(headers))], headers, [34, 18, 16, 22, 12, 46, 14, 8, 8], rows

def decision_rights(m):
    from . import opmodel as OM
    om = OM.get(m); roles = om["roles"]; rows = []
    t = lambda ref: "all function heads" if ref == "all_heads" else ("each team lead" if ref == "lead" else ("the function head" if ref == "head" else roles.get(ref, {}).get("title", ref or "")))
    for did, d in om["decisions"].items():
        lim = "; ".join(("above" if l is None else f"≤ ${l:,.0f}") + f": {t(w)}" for l, w in d.get("limits") or [])
        rows.append([did, OM.DECISIONS.get(did, {}).get("name", did), t(d.get("R")), t(d.get("A")), ", ".join(t(c) for c in d.get("C") or []), ", ".join(t(i) for i in d.get("I") or []),
                     lim, om["cadence"].get(d.get("forum") or "", {}).get("name", ""), d.get("note", "")])
    headers = ["Id", "Decision", "R (does the work)", "A (decides)", "C (consulted)", "I (informed)", "Delegation of authority (spend)", "Forum", "Note"]
    return [("DECISION RIGHTS: RACI with delegation of authority", len(headers))], headers, [8, 30, 18, 20, 34, 14, 44, 22, 30], rows

def cadence(m):
    from . import opmodel as OM
    om = OM.get(m); roles = om["roles"]; rows = []
    for k, c in om["cadence"].items():
        every = c.get("every_days"); freq = {1: "daily", 7: "weekly", 14: "every 2 weeks", 30: "monthly", 90: "quarterly"}.get(every, "at each gate" if every is None else f"every {every} days")
        owner = c.get("owner"); o = roles.get(owner, {}).get("title", "each team lead" if owner == "lead" else ("each function head" if owner == "head" else owner))
        rows.append([c["name"], freq, o, ", ".join(c.get("inputs") or []), ", ".join(c.get("decides") or []), "agents prepare the inputs and the decision list before the meeting"])
    headers = ["Forum", "Frequency", "Owner", "Inputs (Launch views)", "Decisions taken here", "Agents"]
    return [("OPERATING CADENCE", len(headers))], headers, [26, 14, 24, 40, 30, 40], rows

def decision_dynamics(m):
    from . import opmodel as OM
    d = OM.dynamics(m); rows = []
    for r in d["rows"]:
        rows.append([r["decision"], r.get("name", ""), r.get("title") or "nobody", r.get("holder", ""), r.get("hops", ""), r.get("forum", ""), f"{r['wait_days']:.0f}" if r.get("wait_days") is not None else "",
                     f"{r['est_days']:.0f}" if r.get("est_days") is not None else "", f"{r['measured_days']:.0f} (n={r['measured_n']})" if r.get("measured_days") is not None else "", r.get("volume", "")])
    rows.append(["", "", "", "", "", "", "", "", "", ""])
    for f in d["findings"]: rows.append(["Finding", f, "", "", "", "", "", "", "", ""])
    s = d["structure"]; rows.append(["Structure", f"{s['roles']} seats, {s['people']} people, {s['agents']} agent seats, depth {s['depth']}, widest span {s['max_span']}", "", "", "", "", "", "", "", ""])
    headers = ["Id", "Decision", "Decided by", "Holder", "Hops from R", "Forum", "Wait for forum (days)", "Cycle time by design (days)", "Measured (days)", "Volume this program"]
    return [(f"DECISION DYNAMICS under {d['template']}", len(headers))], headers, [8, 34, 22, 16, 8, 24, 10, 10, 12, 10], rows

def teaming_fit(m):
    from . import opmodel as OM
    cur = OM.get(m).get("template"); rows = []
    for f in OM.fit(m):
        rows.append([f["name"] + (" (current)" if f["template"] == cur else ""), f["score"], f"{f['mean_decision_days']:.1f}" if f["mean_decision_days"] else "", f["findings"], "; ".join(f["reasons"]), f["when"], f["tradeoffs"], f["source"]])
    c = OM.compare(m); rows.append(["", "", "", "", "", "", "", ""])
    rows.append(["Cycle time by design (days)", "", "", "", " | ".join(OM.TEMPLATES[t]["name"].split(" ")[0] for t in c["templates"]), "", "", ""])
    for r in c["rows"]:
        rows.append([f"{r['decision']} {r['name']}", "", "", "", " | ".join(f"{r[t]['est_days']:.0f}" if r[t].get("est_days") is not None else "-" for t in c["templates"]), "", "", ""])
    headers = ["Teaming model", "Fit score", "Mean decision cycle (days)", "Structural findings", "Why (project characteristics)", "When it fits", "Trade-offs", "Source"]
    return [("TEAMING MODEL FIT: templates scored against this project", len(headers))], headers, [34, 8, 10, 8, 60, 50, 50, 36], rows

FORMS.update({
    "operating_model": ("Operating model", "Seats, holders, reporting lines and the agents working in each seat", operating_model),
    "decision_rights": ("Decision rights (RACI)", "Who does, decides, is consulted and informed, with spend limits and the forum", decision_rights),
    "cadence": ("Operating cadence", "Forums, frequency, owners, inputs and the decisions taken in each", cadence),
    "decision_dynamics": ("Decision dynamics", "Decider, hops, forum wait, cycle time by design and measured, load, bottlenecks", decision_dynamics),
    "teaming_fit": ("Teaming model fit", "Every teaming template scored against this project, with decision cycle times", teaming_fit),
})


def tool_classification(m):
    from . import toolqual as TQ
    rows = []
    for r in TQ.classify(m):
        rows.append([r["agent"], r["title"], ", ".join(r["safety_kinds"]) or "none", f"TI{r['TI']}", f"TD{r['TD_auto']}", f"TCL{r['TCL_auto']}", f"TD{r['TD_approval']}", f"TCL{r['TCL_approval']}",
                     r["iec61508"], ", ".join(r["limiting"]), r["not_detected"], r["methods"] if r["TCL_approval"] > 1 else "none required (TCL1)", r["seat"], r["finding"]])
    headers = ["Agent workflow", "Title", "Safety-relevant writes", "TI", "TD (checks only)", "TCL (autonomous)", "TD (with approval)", "TCL (with approval)", "IEC 61508-3 class",
               "Limiting kinds", "Errors the checks do not catch", "Qualification needed", "Seat", "Finding"]
    return [("AI TOOL CLASSIFICATION per agent workflow (ISO 26262-8 clause 11, Table 3; IEC 61508-3 7.4.4)", len(headers))], headers, [20, 30, 34, 5, 8, 9, 8, 9, 7, 22, 50, 50, 22, 40], rows

FORMS.update({"tool_classification": ("AI tool classification", "TI, TD and TCL for every agent workflow, autonomous and with approval, with what the checks do not catch", tool_classification)})


def clear_to_build(m):
    from . import business as B
    r = B.clear_to_build(m); rows = []
    for x in r["rows"]:
        rows.append([x["part"], x["name"], x["supplier"], f"{x['need']:,.0f}", f"{x['ordered']:,.0f}", f"{x['received']:,.0f}", x["status"].upper(), "; ".join(x["blockers"]), "; ".join(x["risks"]), "; ".join(x["evidence"]), x["owner_team"]])
    s = r["summary"]; title = f"CLEAR TO BUILD: {r['build']} × {r['qty']} starting {r['start']} ({r['days_to_start']} days)  ·  clear {s.get('clear', 0)}, at risk {s.get('at risk', 0)}, blocked {s.get('blocked', 0)}"
    headers = ["Part", "Name", "Supplier", "Need", "On order (net)", "Received (net)", "Status", "Blocked by", "At risk because", "Evidence", "Owner"]
    return [(title, len(headers))], headers, [10, 30, 9, 8, 10, 10, 9, 40, 44, 44, 9], rows

FORMS.update({"clear_to_build": ("Clear to build", "Next build: every bought or tooled part with supplier, PPAP, tool, stock, incoming quality, open changes and DFMEA actions", clear_to_build)})


# ---------------------------------------------------------------------------------------------------------------------
# Monte Carlo (montecarlo.py)

def monte_carlo(m):
    from . import montecarlo as MC
    r = MC.requirements(m); rows = []
    for x in r["rows"]:
        meas = x.get("measured")
        rows.append([x["req"], "predicted performance" if x["mode"] == "predict" else "flow-down still covers derived", f"{x['var']} {x['op']} {x['limit']:g}", f"{x['p_met']:.1%}",
                     f"{x['mean']:.4g}", f"{x['sd']:.3g}", f"{x['p5']:.4g} / {x['p50']:.4g} / {x['p95']:.4g}", f"{x['capability']:.2f}" if x["capability"] is not None else "",
                     "; ".join(f"{k} {v:.0%}" for k, v in list(x["shares"].items())[:4]),
                     (f"n={meas['n']}, mean {meas['mean']:.4g} ({meas['min']:.4g} to {meas['max']:.4g}), z = {meas['z']:+.1f}" + ("" if meas["within_p5_p95"] else ": prediction disagrees with test data")) if meas else "", x["expr"]])
    rows.append([""] * 11)
    for k, v in r["inputs"].items():
        sp = v["spec"] or {}
        rows.append(["Input", k, sp.get("dist", "normal" if "tol_pct" in sp else ""), "", f"{v['mean']:.4g}", "", f"{v['p5']:.4g} / / {v['p95']:.4g}", "", "", sp.get("basis", ""), ""])
    for e in r["errors"]: rows.append(["Error", e] + [""] * 9)
    headers = ["Req", "What is sampled", "Requirement", "P(met)", "Mean", "SD", "P5 / P50 / P95", "Capability (Cpk-style)", "Variance drivers", "Measured (test runs)", "Prediction / derivation"]
    return [(f"MONTE CARLO: {r['n']:,} samples per requirement, seed {r['seed']}", len(headers))], headers, [7, 22, 22, 8, 9, 8, 20, 10, 46, 50, 60], rows

def monte_carlo_scenarios(m):
    from . import montecarlo as MC
    r = MC.scenarios(m); keys = sorted({k for s in r["scenarios"] for k in s["reqs"]}); rows = []
    for s in r["scenarios"]:
        rows.append([s["name"], ", ".join(f"{k} = {v}" for k, v in s["set"].items()) or "none"] + [f"{s['reqs'][k]['p_met']:.0%}" if k in s["reqs"] else "" for k in keys] +
                    [f"{s['npv_p_positive']:.0%}" if s["npv_p_positive"] is not None else "", _usd(s["npv_p50"]) if s["npv_p50"] is not None else "", s["note"]])
    headers = ["Scenario", "Changes"] + [f"P({k.split('·')[0]} {'met' if k.endswith('predict') else 'covers'})" for k in keys] + ["P(NPV remaining > 0)", "NPV remaining P50", "Note"]
    return [("SCENARIOS: probability each requirement is met, and of the business case, per scenario", len(headers))], headers, [26, 36] + [12] * len(keys) + [12, 14, 60], rows

def monte_carlo_business(m):
    from . import montecarlo as MC
    b = MC.business(m); rows = []
    for label, k in (("Program NPV (all spend)", "npv"), ("NPV of the remaining decision", "npv_forward")):
        x = b[k]; rows.append([label, f"{x['p_positive']:.0%}", _usd(x["p10"]), _usd(x["p50"]), _usd(x["p90"]), _usd(x["mean"])])
    rows.append(["", "", "", "", "", ""])
    for k, v in b["shares"].items():
        sp = b["uncertainty"].get(k, {}); rows.append([f"Driver: {k}", f"{v:.0%} of variance", sp.get("dist", ""), ", ".join(f"{a}={sp[a]}" for a in sp if a not in ("dist", "basis")), "", sp.get("basis", "default assumption" if b["default_used"] else "")])
    headers = ["Quantity", "P(> 0) / share", "P10", "P50", "P90", "Mean / basis"]
    return [(f"BUSINESS CASE MONTE CARLO: {b['n']:,} samples" + (" (default uncertainty: set meta.business.case.uncertainty)" if b["default_used"] else ""), len(headers))], headers, [32, 16, 16, 16, 16, 50], rows

FORMS.update({
    "monte_carlo": ("Monte Carlo (requirements)", "Probability each requirement is met when parameters vary, variance drivers, and predicted vs measured", monte_carlo),
    "monte_carlo_scenarios": ("Scenarios (Monte Carlo)", "The same Monte Carlo for each named scenario side by side, with the business case", monte_carlo_scenarios),
    "monte_carlo_business": ("Business case Monte Carlo", "NPV distribution and probability of paying back, with the drivers", monte_carlo_business),
})


# ---------------------------------------------------------------------------------------------------------------------
# Calibration (calibrate.py): physics-informed inverse problem on the lumped predictions, with identifiability

def calibration(m):
    from . import calibrate as CB
    rows = []
    for rid, req in m.get("requirements", {}).items():
        if not (req.get("predict") or {}).get("expr"): continue
        try: r = CB.calibrate(m, rid)
        except ValueError as e: rows.append([rid, "", "", "", "", "", "", "", str(e)]); continue
        rows.append([rid, f"{r['var']} {r['op']} {r['limit']:g}", f"{r['n_runs']} runs, {r['conditions']} condition set(s)", f"{r['measured_mean']:.4g}",
                     f"{r['before']['mean']:.4g} (rms {r['before']['rms']:.3g})", f"{r['after']['mean']:.4g} (rms {r['after']['rms']:.3g})", f"{r['identifiable']} of {len(r['free'])}", "", "; ".join(r["verdict"])])
        for p in r["params"]:
            rows.append(["", p["ref"], "", "", f"prior {p['prior']:.4g} ± {p['prior_sd']:.3g}", f"calibrated {p['map']:.4g} ± {p['sd']:.3g}", f"{p['shift_sd']:+.1f} sd", f"{p['learned']:.0%}", p["basis"]])
        for ref in r["free"]:
            o = CB.calibrate(m, rid, free=[ref])
            rows.append(["", f"only {ref} free", "", "", "", f"{o['params'][0]['map']:.4g} ± {o['params'][0]['sd']:.3g} (rms {o['after']['rms']:.3g})", f"{o['params'][0]['shift_sd']:+.1f} sd", "", "single-parameter explanation of the data"])
    headers = ["Req", "Requirement / parameter", "Data", "Measured mean", "Model before (prior)", "Model after (calibrated)", "Identifiable / shift", "Learned from data", "Verdict / basis"]
    return [("CALIBRATION: physics-informed inverse problem (data misfit + prior), with identifiability", len(headers))], headers, [7, 30, 20, 10, 22, 26, 12, 10, 90], rows

FORMS.update({"calibration": ("Model calibration (inverse problem)", "Recover physical parameters from test data through the prediction formulas; says which ones the data can and cannot identify", calibration)})


def evidence_freshness(m):
    from . import evidence as E
    r = E.freshness(m); rows = []
    for x in r["rows"]:
        rows.append([x["req"], x["status"].upper(), ", ".join(x["tests"]), ", ".join(f"{t}: {d or 'never'}" for t, d in x["latest"].items()), x["last_change"] or "none", "; ".join(x["why"]), ", ".join(x["parts"][:8])])
    c = r["counts"]
    title = f"EVIDENCE FRESHNESS: {c['current']} current, {c['stale']} stale, {c['failing']} failing, {c['not run']} not run" + (f"  ·  claimed verified but not current: {', '.join(r['claimed_but_not_current'])}" if r["claimed_but_not_current"] else "")
    headers = ["Req", "Evidence", "Tests", "Latest passing run", "Latest design change", "Why", "Parts that realise it"]
    return [(title, len(headers))], headers, [7, 9, 14, 26, 30, 70, 40], rows

FORMS.update({"evidence_freshness": ("Evidence freshness", "Which verifications were run on the current design, and which predate a released change", evidence_freshness)})


def agent_oversight(m):
    """Needs the store for patch history; form() passes the model only, so the store is found through the project registry when served."""
    from .agents import oversight as OV
    st = _STORE.get("store")
    if st is None: return [("AGENT OVERSIGHT", 4)], ["Item", "Detail", "Agents", "Count"], [30, 80, 30, 8], [["(open from a project)", "", "", ""]]
    r = OV.review(m, st, _STORE.get("root")); rows = []
    rows.append(["Traffic", f"{r['messages']} agent messages from {r['agents']} agents", "", ""])
    for j in r["jargon"]: rows.append(["Emerging jargon", f"'{j['term']}': define it in meta.glossary or stop using it", ", ".join(j["agents"]), j["uses"]])
    for f in r["flagged"][:40]: rows.append(["Flagged message", f"{f['issue']}: {f['text'][:160]}", f["agent"], f.get("patch", "")])
    for p in r["pingpong"]: rows.append(["Ping-pong", f"{' and '.join(p['teams'])} handed {', '.join(p['elements']) or 'the same work'} back and forth", "", p["handoffs"]])
    for c in r["contact"]: rows.append(["Human contact", f"{c['reached_a_person']} of {c['messages']} messages reached a person ({c['share']:.0%})" + ("  · works only with agents" if c["agent"] in r["isolated"] else ""), c["agent"], c["messages"]])
    headers = ["Item", "Detail", "Agents", "Count"]
    return [("AGENT OVERSIGHT: readability, rule provenance, ping-pong and human contact of agent traffic", len(headers))], headers, [18, 110, 34, 10], rows

_STORE: dict = {}
FORMS.update({"agent_oversight": ("Agent oversight", "Agent-to-agent traffic: coined jargon, rules cited without a source, ping-pong, and how much reaches a person", agent_oversight)})
