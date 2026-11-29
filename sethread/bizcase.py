"""Business case derived from the engineering model.

The same idea as derived requirements, applied to money: every line of the case is computed from model elements and
points back to them, so an engineering change (a part cost, a cycle time, a tool, a failure rate, a team's size) moves
the margin, NPV and payback the moment it is made.

  unit economics (per channel and blended): MSRP → retailer margin → net price → returns → COGS (BOM roll-up,
      conversion from process-step cycle times, yield loss from built units' first-pass yield, packaging, freight and duty,
      warranty reserve from the field failure rate) → contribution margin
  investment: NRE from teams' FTE × loaded cost × program months, tooling from tools, test equipment, certification
  5-year P&L from launch with volume ramp, price erosion and cost-down; tax; cash flow; NPV, IRR, payback, break-even
  sensitivity: NPV swing for price, volume, BOM, retailer margin, warranty rate, conversion cost

Assumptions live in meta.business.case with their basis; anything the model can supply is taken from the model instead.
Layout follows the stage-gate business case (Cooper) with a discounted cash flow; there is no ISO standard for it."""
from __future__ import annotations
from copy import deepcopy

DEFAULTS = {"channels": {"Retail": {"mix": 1.0, "margin": 0.35}}, "ramp": [], "price_erosion_pct": 0.03, "cost_down_pct": 0.02, "returns_pct": 0.04,
            "labor_rate_usd_h": 5.0, "overhead_pct": 1.0, "packaging_usd": 0.0, "logistics_usd": 0.0, "warranty_rate": 0.02, "warranty_cost_usd": 40.0,
            "marketing_pct": 0.08, "launch_marketing_usd": 0.0, "sustaining_usd": 0.0, "sga_pct": 0.05, "tax_pct": 0.21, "discount_rate": 0.12,
            "loaded_cost_usd": 180000.0, "program_months": 18, "cert_fees_usd": 0.0, "test_equipment_usd": 0.0, "rework_cost_frac": 0.3}

def _case(m):
    b = (m.get("meta") or {}).get("business") or {}; c = deepcopy(DEFAULTS); c.update(b.get("case") or {})
    c["price"] = float(b.get("price") or 0); c["target_cost"] = b.get("target_cost"); c["annual_volume"] = b.get("annual_volume") or 0
    if not c["ramp"] and c["annual_volume"]: c["ramp"] = [c["annual_volume"]] * 5
    return c

def inputs(m, over: dict | None = None) -> dict:
    """Everything the case needs, from the model first, then assumptions. `over` scales inputs for sensitivity runs."""
    from . import business as B
    c = _case(m); o = over or {}; src = {}
    bom = float(B.cost(m).get("total_usd") or 0); src["bom"] = f"cost roll-up of {len([p for p in m['parts'].values() if (p.get('attrs') or {}).get('cost_usd') is not None])} costed parts"
    steps = m.get("process_steps", {}); in_house = [s for s in steps.values() if s.get("team") and s.get("cycle_s") and s.get("station", "").lower() not in ("molding", "ems", "ems test")]
    cyc = sum(float(s["cycle_s"]) for s in in_house); src["conversion"] = f"{len(in_house)} line steps, {cyc:.0f} s labour content × ${c['labor_rate_usd_h']}/h × (1 + {c['overhead_pct']:.0%} overhead)"
    conv = cyc / 3600 * c["labor_rate_usd_h"] * (1 + c["overhead_pct"])
    units = m.get("units", {}); built = [u for u in units.values() if u.get("status") in ("complete", "failed")]
    last_wo = max((u.get("work_order", "") for u in built), default="")
    lot = [u for u in built if u.get("work_order") == last_wo]; fpy = (sum(1 for u in lot if u.get("status") == "complete") / len(lot)) if lot else 1.0
    src["yield"] = f"first-pass yield {fpy:.1%} on {last_wo} ({len(lot)} units); rework at {c['rework_cost_frac']:.0%} of BOM" if lot else "no built units yet: 100 % assumed"
    fe = m.get("field_events", {}); shipped = sum(1 for u in units.values() if u.get("shipped"))
    wr = c["warranty_rate"]; src["warranty"] = f"{wr:.1%} claims × ${c['warranty_cost_usd']} per claim (assumption" + (f"; beta: {sum(int(v.get('count') or 1) for v in fe.values())} events on {shipped} units" if shipped else "") + ")"
    tools = m.get("tooling", {}); tooling = sum(float(t.get("cost_usd") or 0) for t in tools.values()); src["tooling"] = f"{len(tools)} tools ({', '.join(tools)})"
    teams = m.get("teams", {}); fte = sum(float(t.get("fte") if t.get("fte") is not None else 0.5 * len(t.get("members") or [])) for t in teams.values())
    nre = fte * c["loaded_cost_usd"] * c["program_months"] / 12; src["nre"] = f"{fte:.1f} FTE across {len(teams)} teams × ${c['loaded_cost_usd']:,.0f} × {c['program_months']} months"
    k = lambda key: float(o.get(key, 1.0))
    return dict(c=c, src=src, price=c["price"] * k("price"), bom=bom * k("bom"), conversion=conv * k("conversion"), fpy=fpy, warranty_rate=wr * k("warranty"),
                tooling=tooling, nre=nre, fte=fte, ramp=[v * k("volume") for v in c["ramp"]], margin_shift=float(o.get("margin_shift", 0.0)))

def unit_economics(m, I=None) -> dict:
    I = I or inputs(m); c = I["c"]; price = I["price"]; rows = []
    cogs = {"BOM (material)": I["bom"], "Conversion (labour + overhead)": I["conversion"], "Yield loss (rework)": I["bom"] * (1 - I["fpy"]) * c["rework_cost_frac"] / max(I["fpy"], 1e-6),
            "Packaging": c["packaging_usd"], "Freight and duty": c["logistics_usd"], "Warranty reserve": I["warranty_rate"] * c["warranty_cost_usd"]}
    cogs_total = sum(cogs.values()); blended = {"net": 0.0, "cm": 0.0}
    for ch, v in c["channels"].items():
        mg = min(0.95, max(0.0, float(v.get("margin", 0)) + I["margin_shift"]))
        net = price * (1 - mg) - float(v.get("fulfillment_usd", 0)) - price * float(v.get("payment_pct", 0))
        net_after = net * (1 - c["returns_pct"]); cm = net_after - cogs_total
        rows.append({"channel": ch, "mix": float(v.get("mix", 0)), "msrp": price, "retailer_margin": mg, "net_price": net, "returns": net - net_after, "net_revenue": net_after, "cogs": cogs_total, "contribution": cm, "cm_pct": cm / net_after if net_after else 0})
        blended["net"] += float(v.get("mix", 0)) * net_after; blended["cm"] += float(v.get("mix", 0)) * cm
    return {"rows": rows, "cogs": cogs, "cogs_total": cogs_total, "net_revenue": blended["net"], "contribution": blended["cm"], "cm_pct": blended["cm"] / blended["net"] if blended["net"] else 0}

def _irr(cf):
    lo, hi = -0.99, 10.0
    f = lambda r: sum(v / (1 + r) ** i for i, v in enumerate(cf))
    if f(lo) * f(hi) > 0: return None
    for _ in range(200):
        mid = (lo + hi) / 2
        if f(lo) * f(mid) <= 0: hi = mid
        else: lo = mid
    return (lo + hi) / 2

def compute(m, over: dict | None = None) -> dict:
    I = inputs(m, over); c = I["c"]; ue = unit_economics(m, I)
    invest = {"NRE (engineering and program)": I["nre"], "Tooling": I["tooling"], "Test equipment and fixtures": c["test_equipment_usd"], "Certification and compliance": c["cert_fees_usd"]}
    inv = sum(invest.values()); years = []; cf = [-inv]; cum = -inv; payback = None; cum_units = 0; be_units = None
    for y, vol in enumerate(I["ramp"], 1):
        pe = (1 - c["price_erosion_pct"]) ** (y - 1); cd = (1 - c["cost_down_pct"]) ** (y - 1)
        rev = vol * ue["net_revenue"] * pe
        cogs = vol * (I["bom"] * cd + (ue["cogs_total"] - I["bom"]))
        gm = rev - cogs; mkt = rev * c["marketing_pct"] + (c["launch_marketing_usd"] if y == 1 else 0); sga = rev * c["sga_pct"]; sus = c["sustaining_usd"]
        ebit = gm - mkt - sga - sus; tax = max(0.0, ebit) * c["tax_pct"]; cash = ebit - tax
        prev = cum; cum += cash; cf.append(cash)
        if payback is None and cum >= 0 and cash > 0: payback = (y - 1) + (-prev / cash)
        per_unit = cash / vol if vol else 0
        if be_units is None and cum >= 0 and per_unit > 0: be_units = cum_units + (-prev / per_unit)
        cum_units += vol
        years.append({"year": y, "units": vol, "revenue": rev, "cogs": cogs, "gross_margin": gm, "gm_pct": gm / rev if rev else 0, "marketing": mkt, "sga": sga, "sustaining": sus, "ebit": ebit, "tax": tax, "cash": cash, "cumulative": cum})
    r = c["discount_rate"]; npv = sum(v / (1 + r) ** i for i, v in enumerate(cf))
    # decision view: NRE already spent is sunk; a gate decision weighs only the money still to spend
    import datetime as _d
    sunk = 0.0; status = ((m.get("program") or {}).get("status_date") or _d.date.today().isoformat())
    if c.get("kickoff"):
        k0 = _d.date.fromisoformat(c["kickoff"]); now = _d.date.fromisoformat(status[:10])
        frac = min(1.0, max(0.0, ((now - k0).days / 30.44) / c["program_months"])); sunk = I["nre"] * frac
        sunk += sum(float(t.get("cost_usd") or 0) for t in m.get("tooling", {}).values() if (t.get("kickoff") or "9999") <= status)
    return {"inputs": I, "unit": ue, "invest": invest, "investment": inv, "years": years, "npv": npv, "irr": _irr(cf), "payback_years": payback, "breakeven_units": be_units,
            "lifetime_units": sum(I["ramp"]), "discount_rate": r,
            "sunk": sunk, "npv_forward": npv + sunk, "irr_forward": _irr([cf[0] + sunk] + cf[1:]), "status_date": status[:10]}

SENS = [("Price ±10 %", {"price": 0.9}, {"price": 1.1}), ("Volume ±20 %", {"volume": 0.8}, {"volume": 1.2}), ("BOM cost ±10 %", {"bom": 1.1}, {"bom": 0.9}),
        ("Retailer margin ±5 pts", {"margin_shift": 0.05}, {"margin_shift": -0.05}), ("Warranty rate ×2 / ×0.5", {"warranty": 2.0}, {"warranty": 0.5}),
        ("Conversion cost ±25 %", {"conversion": 1.25}, {"conversion": 0.75})]

def sensitivity(m) -> list[dict]:
    base = compute(m)["npv"]; out = []
    for name, lo, hi in SENS:
        a, b = compute(m, lo)["npv"], compute(m, hi)["npv"]
        out.append({"driver": name, "low": a, "high": b, "swing": abs(b - a), "base": base})
    return sorted(out, key=lambda x: -x["swing"])
