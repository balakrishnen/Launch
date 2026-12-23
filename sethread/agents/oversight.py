"""Oversight of agent-to-agent traffic: keep what the agents say to each other readable by the people they answer to.

Fleets of interacting agents drift into their own jargon and bureaucracy ("an agent tells me I'm not allowed to do something
because of a rule another agent invented with no clear purpose"), and their logs become hard for people to audit. Launch's agents
talk through model elements (handoffs, work items, notes, patch rationales), so the traffic is already structured; this module
reads it and flags the drift:

  coined terms      words agents use that are not model ids, not in the glossary (meta.glossary) and not standard engineering
                    terms; a term used by 2+ agents is emerging jargon: define it in the glossary or stop using it
  unsourced rules   a message that forbids or requires something without quoting a seat rule, a requirement, a regulation or a
                    standard; only people make rules in Launch (seat rules, promoted lessons), so an agent "rule" has no standing
  ping-pong         the same elements handed back and forth between two teams three or more times
  human contact     per agent, how much of its traffic reaches a person (decisions, reviews) versus only other agents

traffic(m, store) builds the graph (agents, teams, people as nodes; messages as edges) for the oversight view."""
from __future__ import annotations
import re
from collections import Counter, defaultdict

KNOWN = set("""DFMEA PFMEA FMEA AIAG VDA PPAP APQP DVP DVPR ECO ECN ECR CAPA NCR FRACAS FTA BOM MBOM EBOM NPV IRR DCF COGS SGA EBIT CPK PPK PPM SPC MSA GRR
DRC ERC PCB PCBA MPN SMT THT EMS CM ODM OEM RFQ PO AVL MOQ HTS COO FCA FOB DDP EXW EVT DVT PVT MP NPI SOP LRIP RACI TCL TI TD ASIL SIL IEC ISO UL CSA FCC CE EN
ANSI IEEE INCOSE SYSML MBSE ICD VCRM RTM KPI OKR SOW NRE CAPEX OPEX QA QC QMS ERP MES PLM PDM CAD CAE CFD FEA EOL HIL SIL MIL SLA TBD API MCP UI UX USB UART SPI
I2C GPIO ADC PWM MCU PSU NTC PTC TCO EMC ESD EMI RF BLE WIFI AC DC RMS LED HMI SKU MSRP D2C MDF DOA RMA SLA GPSR CPSC FTC UCPD WEEE ROHS REACH PFAS DFM DFA DFT
DFX TRL MTBF MTTF FIT KPIS SOR CDR PDR SRR TRR FAI CPK""".split())
COINED = re.compile(r"\b(?:[A-Z]{3,}[A-Z0-9]*|[a-z]+(?:_[a-z0-9]+)+|[a-z]+[A-Z][A-Za-z]+|[A-Z][a-z]+[A-Z][A-Za-z]+)\b")
RULE_TALK = re.compile(r"\b(not allowed|forbidden|prohibited|must not|may not|required by|per (?:the )?(?:rule|policy|protocol)|policy says|blocked by (?:a |the )?(?:rule|policy))\b", re.I)

def _agent_messages(m, store):
    """Every message an agent sent through the model: handoffs, work items, notes and patch rationales."""
    from .. import derivation as DV
    out = []
    for p in store.list_patches():
        if not str(p.author).startswith("agent:"): continue
        a = p.author.split(":", 1)[1]
        out.append({"agent": a, "kind": "rationale", "to": None, "text": p.rationale or "", "patch": p.id, "status": p.status, "elements": [o.id for o in p.ops]})
        for o in p.ops:
            v = o.value or {}
            if o.kind == "handoffs": out.append({"agent": a, "kind": "handoff", "to": v.get("to_team"), "from_team": v.get("from_team"), "text": f"{v.get('what', '')} {v.get('note', '')}", "patch": p.id, "status": p.status, "elements": v.get("elements") or []})
            elif o.kind == "work_items": out.append({"agent": a, "kind": "work_item", "to": v.get("owner") or v.get("team"), "text": f"{v.get('title', '')} {v.get('notes', '')}", "patch": p.id, "status": p.status, "elements": v.get("links") or []})
            elif o.kind == "notes": out.append({"agent": a, "kind": "note", "to": v.get("owner_team"), "text": f"{v.get('title', '')} {v.get('body', '')}", "patch": p.id, "status": p.status, "elements": []})
    return out

def _terms(m, text):
    from .. import derivation as DV
    ids = {x.group(1).split(".")[0] for x in DV.REF.finditer(text)}
    gl = {k.upper() for k in ((m.get("meta") or {}).get("glossary") or {})}
    found = []
    for t in COINED.findall(text):
        if t in ids or t.upper() in KNOWN or t.upper() in gl or any(t.startswith(i) for i in ids): continue
        if re.fullmatch(r"[A-Z]{1,5}-[A-Z0-9].*", t): continue
        found.append(t)
    return found

def _sourced(m, text, rules):
    from .. import derivation as DV
    if any(r and r.lower()[:40] in text.lower() for r in rules): return True
    for x in DV.REF.finditer(text):
        k = x.group(1).split(".")[0]
        if k.startswith(("R-", "REG-", "CL-")) or k in m.get("requirements", {}) or k in m.get("regulations", {}): return True
    return bool(re.search(r"\b(ISO|IEC|UL|EN|ANSI|AIAG|ASTM|CFR|FCC)\s?[\d-]", text))

def review(m, store, root: str | None = None) -> dict:
    from .. import opmodel as OM
    from . import factory as F
    msgs = _agent_messages(m, store); om = OM.get(m)
    rules = [r for ro in om["roles"].values() for r in (ro.get("rules") or [])]
    term_agents, term_count, flagged = defaultdict(set), Counter(), []
    for g in msgs:
        ts = _terms(m, g["text"])
        for t in ts: term_agents[t].add(g["agent"]); term_count[t] += 1
        if len(set(ts)) >= 3: flagged.append({**g, "issue": f"hard to read: coined terms {', '.join(sorted(set(ts))[:6])}"})
        if RULE_TALK.search(g["text"]) and not _sourced(m, g["text"], rules):
            flagged.append({**g, "issue": "cites a rule with no source: quote a seat rule, requirement, regulation or standard, or drop it"})
    jargon = [{"term": t, "agents": sorted(a), "uses": term_count[t]} for t, a in term_agents.items() if len(a) >= 2]
    jargon.sort(key=lambda j: (-len(j["agents"]), -j["uses"]))
    pairs = defaultdict(list)
    for g in msgs:
        if g["kind"] == "handoff" and g.get("from_team") and g.get("to"):
            pairs[(frozenset((g["from_team"], g["to"])), tuple(sorted(g["elements"])))].append(g)
    pingpong = [{"teams": sorted(k[0]), "elements": list(k[1]), "handoffs": len(v)} for k, v in pairs.items() if len(v) >= 3]
    human, total = Counter(), Counter()
    for g in msgs: total[g["agent"]] += 1
    for r in (F.load_state(root).get("runs", []) if root else []):
        for x in r.get("results", []):
            if x.get("verdict") == "decision": human[x["agent"]] += 1
    try:
        from . import learning as L
        for f in L._feedback(root) if root else []: human[f["agent"]] += 1
    except Exception: pass
    import json as _json
    try:                                                   # approvals by a named person (not checks, policy or auto) in the change log
        for line in open(getattr(store, "log_path", "") or "/nonexistent"):
            e = _json.loads(line)
            if str(e.get("author", "")).startswith("agent:") and e.get("approver") not in ("factory checks", "policy", "auto", "human", None, ""):
                human[e["author"].split(":", 1)[1]] += 1
    except (FileNotFoundError, ValueError): pass
    contact = [{"agent": a, "messages": n, "reached_a_person": human[a], "share": human[a] / n if n else 0} for a, n in total.most_common()]
    return {"messages": len(msgs), "agents": len(total), "flagged": flagged, "jargon": jargon[:30], "pingpong": pingpong, "contact": contact,
            "isolated": [c["agent"] for c in contact if c["messages"] >= 5 and c["reached_a_person"] == 0]}

STYLE = ("Write every handoff, work item, note and rationale for a person who has not followed your work: plain words, model ids "
         "(R-27, P-TB) instead of nicknames, no new acronyms or coined terms unless the glossary defines them. If you say something "
         "is required or not allowed, quote where that comes from (a seat rule, requirement, regulation or standard); otherwise do not say it.")
