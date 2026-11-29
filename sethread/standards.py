"""The standard each artifact follows: the latest edition that is widely used in industry, so an engineer, auditor or
customer recognises the layout without explanation. Shown on every artifact page and checked by a test (every form must
have an entry). Level: full = the form carries every column/section the standard requires; partial = known gaps listed;
practice = no published standard exists, the layout follows common company practice."""

S = {
    "reqspec": ("ISO/IEC/IEEE 29148:2018 + INCOSE Guide to Writing Requirements v4 (2023)", "full", [], "International standard for requirements; INCOSE GtWR is the quality rule set most SE teams use"),
    "vcrm": ("ISO/IEC/IEEE 29148:2018 §6.3 verification; INCOSE SE Handbook 5th ed. (2023)", "full", [], "The requirements traceability / verification matrix used by DoD, NASA and commercial programs"),
    "dfmea": ("AIAG & VDA FMEA Handbook, 1st ed. (2019): DFMEA form sheet, steps 1 to 6, Action Priority", "full", [], "Required by IATF 16949 suppliers and used across appliance, industrial and medical companies"),
    "pfmea": ("AIAG & VDA FMEA Handbook, 1st ed. (2019): PFMEA form sheet", "full", [], "Same handbook as the DFMEA; linked to the process flow and control plan"),
    "hazards": ("ISO 12100:2010 risk assessment + ISO/IEC Guide 51:2014; IEC 60335-1 for household appliances", "full", [], "Hazard, hazardous situation, harm, risk estimate and the three-step risk reduction method"),
    "fta": ("IEC 61025:2006 Fault tree analysis: symbols and event table", "full", [], "The international FTA standard; symbols match NUREG-0492 used in US industry"),
    "fta_cutsets": ("IEC 61025:2006 §7 qualitative and quantitative evaluation", "full", [], ""),
    "drbfm": ("SAE J2886 Design Review Based on Failure Modes (Toyota GD³)", "full", [], "Change-point review used by Toyota and its suppliers, now common in appliances"),
    "n2": ("NASA Systems Engineering Handbook SP-2016-6105 Rev 2 §4.3 / §6.3 N² diagram", "full", [], ""),
    "n2l": ("NASA Systems Engineering Handbook SP-2016-6105 Rev 2 §4.3 N² diagram (logical)", "full", [], ""),
    "icd": ("NASA SE Handbook SP-2016-6105 Rev 2 Appendix L (interface requirements / ICD outline)", "full", [], "Interface definition with characteristics, pin-out per connector and approval of both owners"),
    "icd_pins": ("NASA SE Handbook SP-2016-6105 Rev 2 Appendix L: connector pin-out per interface", "full", [], ""),
    "pugh": ("Pugh concept selection (1981) + weighted decision matrix, INCOSE SE Handbook 5th ed. (2023) §2.3.4", "full", [], ""),
    "risks": ("ISO 31000:2018 risk management; 5×5 matrix per PMI PMBOK 7th ed. (2021)", "full", [], ""),
    "dvpr": ("AIAG APQP 3rd ed. (2024): Design Verification Plan & Report", "full", [], "DVP&R as used by automotive and appliance OEMs"),
    "test_log": ("ISO/IEC/IEEE 29119-3:2021 test documentation: test execution log", "full", [], ""),
    "reviews": ("IEEE 15288.2-2014 technical reviews and audits", "full", [], ""),
    "findings": ("IEEE 15288.2-2014 review action items", "full", [], ""),
    "pfd": ("AIAG APQP 3rd ed. (2024): process flow diagram, ASME Y15.3 / ASME-style flow symbols", "full", [], "Operation, inspection, transport, storage and delay symbols with the step sequence"),
    "control_plan": ("AIAG Control Plan Reference Manual, 1st ed. (2024)", "full", [], "Replaced the APQP 2nd ed. control plan in March 2024; required by GM, Stellantis and Ford"),
    "special_chars": ("AIAG Control Plan 1st ed. (2024) + IATF 16949:2016 §8.3.3.3", "full", [], ""),
    "tooling": ("Company practice: tool tracking (kick-off, T0/T1/T2, FAI) against builds; PPAP per part is the PPAP status artifact", "practice", [], ""),
    "ppap": ("AIAG PPAP 4th ed. (2006): 18 elements, submission level and Part Submission Warrant", "full", [], ""),
    "capa": ("VDA 8D / Ford Global 8D; ISO 9001:2015 §10.2", "full", [], ""),
    "fracas": ("MIL-HDBK-2155 FRACAS + IEC 60300-3-2:2004 field dependability data", "full", [], "Still the reference FRACAS structure in industry"),
    "eco": ("SAE EIA-649C (2019) configuration change management; ISO 9001:2015 §8.5.6", "full", [], ""),
    "bom": ("SAE EIA-649C (2019) configuration identification (indented BOM)", "full", [], ""),
    "trl": ("ISO 16290:2013 / NASA NPR 7123.1D (2020) technology readiness levels; GAO-20-48G", "full", [], ""),
    "cda": ("GAO-20-48G technology readiness assessment practice: critical design attributes", "practice", [], ""),
    "ppm": ("IATF 16949:2016 §8.4.2.4 supplier performance monitoring", "practice", [], ""),
    "avl": ("IATF 16949:2016 §8.4 / AIAG APQP 3rd ed. supplier selection", "practice", [], ""),
    "claims": ("FTC Policy Statement on Advertising Substantiation; EU UCPD 2005/29/EC", "practice", [], ""),
    "work_items": ("PMI PMBOK 7th ed. (2021) work packages", "practice", [], ""),
    "handoffs": ("Company practice (cross-functional deliverable acceptance)", "practice", [], ""),
    "unit_economics": ("Price waterfall / contribution margin (common corporate finance practice)", "practice", [], ""),
    "business_case": ("Stage-gate business case (Cooper) with discounted cash flow: NPV, IRR, payback", "practice", [], "No ISO standard exists; this is the layout finance and gate boards expect"),
    "business_sensitivity": ("Tornado sensitivity on NPV (common corporate finance practice)", "practice", [], ""),
    "sop_capacity": ("APICS/ASCM S&OP with rough-cut capacity planning (RCCP)", "practice", ["monthly buckets", "inventory targets"], "ASCM is the reference body for S&OP and RCCP"),
    "org_design": ("Conway's law / design structure matrix (DSM) team-interface view", "practice", [], ""),
    "business_functions": ("MBA core curriculum taxonomy (functions, management, environment)", "practice", [], ""),
    "cost": ("Company practice (should-cost BOM roll-up)", "practice", [], ""),
    "markets": ("Company practice (regulatory market-access matrix)", "practice", [], ""),
    "staffing": ("Company practice (resource plan)", "practice", [], ""),
    "procurement": ("ISO 9001:2015 §8.4 purchasing; company practice", "practice", [], ""),
    "purchase_orders": ("Company practice", "practice", [], ""),
    "work_orders": ("IEC 62264 (ISA-95) production orders; company practice", "practice", [], ""),
}

def of(name: str) -> dict:
    std, level, gaps, why = S.get(name, ("", "practice", [], ""))
    return {"standard": std, "level": level, "gaps": gaps, "why": why}
