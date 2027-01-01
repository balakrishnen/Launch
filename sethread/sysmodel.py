"""Executable system models built from the architecture.

A system model is declared once in the model and assembled from what is already there: the chain of
parts along a load path, and the shared quantities that belong to each part. Nothing is typed twice, so
the same inertia feeds the FMEA energy budget, the correctness checks, this model and the Modelica export.

    system_models:
      SM-01:
        name: Shaft-line torsional model
        domain: rotational
        chain: [P-LOAD, P-CPL, P-SHAFT, P-CPL, P-TTX, P-SLIP, P-ADPT, P-DUT]
        sensor: P-TTX                # where the measurement sees torque
        input: P-DUT                 # where the excitation (the DUT motor) acts
        damping: 0.02                # modal damping ratio
        checks: [{req: R-05, metric: lowest_stand_mode_hz}]

Each part contributes through quantity roles (quantity.of = the part):
  inertia          lumped inertia; split half to each end when the part also has a stiffness
  stiffness        torsional stiffness in series along the chain
  gear_stiffness   compliance inside a geared part (the DUT gearbox), in front of its rotor
  rotor_inertia    the geared part's motor rotor, reflected through ratio^2
  ratio            the geared part's reduction
A part with no stiffness is rigid and adds its inertia to the node it sits on.

Results: every natural frequency with the share of kinetic energy in each node, so a mode is labelled by
what moves (the stand, or the inside of the DUT); the lowest mode; the lowest stand mode (less than half
its energy inside the DUT); and the torque frequency response at the sensor with its peaks.
"""
from __future__ import annotations
import math
import numpy as np
from . import correctness as C

ROLES = ("inertia", "stiffness", "gear_stiffness", "rotor_inertia", "ratio", "damping")
METRICS = ("lowest_mode_hz", "lowest_stand_mode_hz")

def _si(r):
    return r["q"].v

def _by_part(R):
    out = {}
    for qid, r in R.items():
        el = r["el"]
        if el.get("role") in ROLES and el.get("of"):
            out.setdefault(el["of"], {}).setdefault(el["role"], []).append((qid, r))
    return out

def build(model: dict, sm: dict, R: dict | None = None) -> dict:
    """Assemble nodes (inertias) and springs from the chain. Returns a dict with the lumped network and provenance."""
    if R is None:
        R, _ = C.resolve(model)
    parts = _by_part(R)
    chain = sm.get("chain") or []
    if not chain:
        raise ValueError("system model has no chain")
    nodes = [{"name": chain[0], "J": 0.0, "part": chain[0], "internal": False, "q": []}]
    springs, used, gaps = [], set(), []
    for i, pid in enumerate(chain):
        roles = parts.get(pid, {})
        J = sum(_si(r) for _, r in roles.get("inertia", []))
        ks = roles.get("stiffness", [])
        for qid, _ in roles.get("inertia", []) + ks:
            used.add(qid)
        if ks:
            k = 1.0 / sum(1.0 / _si(r) for _, r in ks)
            nodes[-1]["J"] += J / 2
            nodes.append({"name": f"{pid}#{i}", "J": J / 2, "part": pid, "internal": False, "q": []})
            springs.append({"a": len(nodes) - 2, "b": len(nodes) - 1, "k": k, "part": pid, "q": [q for q, _ in ks]})
        else:
            nodes[-1]["J"] += J
            if not roles.get("inertia") and not roles.get("rotor_inertia"):
                gaps.append(pid)
        if roles.get("rotor_inertia"):
            n = _si(roles["ratio"][0][1]) if roles.get("ratio") else 1.0
            jr = sum(_si(r) for _, r in roles["rotor_inertia"]) * n * n
            for qid, _ in roles["rotor_inertia"] + roles.get("ratio", []) + roles.get("gear_stiffness", []):
                used.add(qid)
            if roles.get("gear_stiffness"):
                kg = _si(roles["gear_stiffness"][0][1])
                nodes.append({"name": f"{pid} rotor", "J": jr, "part": pid, "internal": True, "q": [q for q, _ in roles["rotor_inertia"]]})
                springs.append({"a": len(nodes) - 2, "b": len(nodes) - 1, "k": kg, "part": pid, "q": [roles["gear_stiffness"][0][0]], "internal": True})
            else:
                nodes[-1]["J"] += jr
    zero = [n["name"] for n in nodes if n["J"] <= 0]
    if zero:
        raise ValueError(f"nodes with no inertia: {zero}; give the parts an inertia quantity")
    return {"nodes": nodes, "springs": springs, "used": sorted(used), "no_data": gaps, "sensor": sm.get("sensor"), "input": sm.get("input"), "damping": float(sm.get("damping", 0.02))}

def _matrices(net):
    n = len(net["nodes"])
    M = np.diag([nd["J"] for nd in net["nodes"]])
    K = np.zeros((n, n))
    for s in net["springs"]:
        a, b, k = s["a"], s["b"], s["k"]
        K[a, a] += k; K[b, b] += k; K[a, b] -= k; K[b, a] -= k
    return M, K

def modes(net):
    M, K = _matrices(net)
    m = np.sqrt(np.diag(M))
    A = K / np.outer(m, m)
    w2, v = np.linalg.eigh(A)
    out = []
    for i in range(len(w2)):
        if w2[i] < (2 * math.pi * 0.1) ** 2:
            continue  # rigid-body mode of the free chain (below 0.1 Hz)
        phi = v[:, i] / m
        ke = np.diag(M) * phi ** 2
        share = ke / ke.sum()
        internal = float(sum(share[j] for j, nd in enumerate(net["nodes"]) if nd["internal"]))
        dom = int(np.argmax(share))
        out.append({"f_hz": math.sqrt(w2[i]) / (2 * math.pi), "dominant": net["nodes"][dom]["part"], "dut_internal_share": internal,
                    "shares": {net["nodes"][j]["name"]: float(share[j]) for j in range(len(share))}, "shape": phi.tolist()})
    return out

def frf(net, f_hz):
    """Torque in the sensor spring per unit torque at the input node, |H(f)|, with stiffness-proportional damping."""
    M, K = _matrices(net)
    ms = modes(net)
    if not ms:
        return np.zeros_like(f_hz)
    beta = 2 * net["damping"] / (2 * math.pi * ms[0]["f_hz"])
    Cm = beta * K
    nodes = net["nodes"]
    inp = max((i for i, nd in enumerate(nodes) if nd["part"] == net["input"]), default=len(nodes) - 1)
    sens = [s for s in net["springs"] if s["part"] == net["sensor"]] or net["springs"][-1:]
    s = sens[0]
    F = np.zeros(len(nodes)); F[inp] = 1.0
    H = []
    for f in f_hz:
        w = 2 * math.pi * f
        Z = K - w * w * M + 1j * w * Cm
        X = np.linalg.solve(Z + 1e-12 * np.eye(len(nodes)), F)
        H.append(abs(s["k"] * (X[s["b"]] - X[s["a"]])))
    return np.array(H)

def evaluate(model: dict, smid: str, R: dict | None = None, f_max: float = 2000.0) -> dict:
    sm = model["system_models"][smid]
    net = build(model, sm, R)
    ms = modes(net)
    stand = [m for m in ms if m["dut_internal_share"] < 0.5]
    res = {"id": smid, "name": sm.get("name", smid), "net": net, "modes": ms,
           "lowest_mode_hz": ms[0]["f_hz"] if ms else float("inf"),
           "lowest_stand_mode_hz": stand[0]["f_hz"] if stand else float("inf")}
    f = np.geomspace(1.0, f_max, 800)
    H = frf(net, f)
    peaks = [float(f[i]) for i in range(1, len(f) - 1) if H[i] > H[i - 1] and H[i] > H[i + 1] and H[i] > 1.2 * min(H[max(0, i - 40):i + 40])]
    res["frf"] = {"f_hz": f.tolist(), "gain": H.tolist(), "peaks_hz": peaks}
    res["checks"] = []
    for chk in sm.get("checks", []) or []:
        rid, metric = chk["req"], chk["metric"]
        lims = C._req_limits(model, [rid])
        for _, key, op, lim in lims:
            v = res[metric]
            res["checks"].append({"req": rid, "metric": metric, "value": v, "op": op, "limit": lim, "met": C._meets(v, op, lim)})
    return res

def table(res):
    rows = []
    for i, m in enumerate(res["modes"], 1):
        top = sorted(m["shares"].items(), key=lambda kv: -kv[1])[:2]
        rows.append([i, f"{m['f_hz']:.0f}", "inside the DUT" if m["dut_internal_share"] >= 0.5 else "stand", m["dominant"],
                     ", ".join(f"{k} {v:.0%}" for k, v in top), "yes" if any(abs(p - m["f_hz"]) / m["f_hz"] < 0.08 for p in res["frf"]["peaks_hz"]) else "no"])
    return rows

def form(model):
    rows = []
    for smid in (model.get("system_models") or {}):
        try:
            res = evaluate(model, smid)
        except (ValueError, KeyError) as e:
            rows.append([smid, "", "", "cannot build", "", str(e), ""]); continue
        for r in table(res):
            rows.append([smid] + r)
        for c in res["checks"]:
            rows.append([smid, "check", f"{c['value']:.0f}", c["metric"], c["req"], f"{c['op']} {c['limit']:g}", "met" if c["met"] else "NOT MET"])
    headers = ["Model", "Mode", "Natural frequency (Hz)", "What moves", "Dominant part", "Largest energy share", "Seen at the sensor"]
    return [("SYSTEM MODEL: NATURAL MODES", len(headers))], headers, [8, 6, 12, 14, 12, 34, 12], rows
