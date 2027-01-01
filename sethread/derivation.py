"""Derived requirements that are checked against their source, not just linked to it.

A requirement may carry  derive = {"expr": "<arithmetic>", "basis": "<why this formula>"}  where the expression reads the
values it is derived from:  R-02  is the numeric limit of requirement R-02 (from its attr, e.g. "brew_time_s <= 360"),
UC-01.volume_ml  is a parameter of a use case, C-01.t_heat_s  an input or result of a constraint, P-TB.power_W  a part
attribute. The derived value is recomputed every time; the requirement's own stated limit must agree with it in the
direction of its operator (a "<=" child may be stricter than the derived value, never looser). If a source changes and the
child does not, the check fails with the numbers, instead of a trace link that stays green whatever either side says.

Also: requirements without a rationale (INCOSE GtWR / ISO 29148 ask for one on every need and requirement)."""
from __future__ import annotations
import ast, operator, re

ATTR = re.compile(r"^\s*([A-Za-z_][\w.]*)\s*(<=|>=|==|=|<|>)\s*([-+]?\d+(?:\.\d+)?)\s*(%?)\s*$")
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos}
FUN = {"min": min, "max": max, "abs": abs, "round": round}

def limit(req: dict):
    """(variable, operator, value) from a requirement's measurable condition, or None when it is not numeric."""
    m = ATTR.match(str(req.get("attr") or ""))
    if not m: return None
    op = "==" if m.group(2) == "=" else m.group(2)
    return m.group(1), op, float(m.group(3))

def _value(model, ref: str):
    if ref in model.get("requirements", {}):
        l = limit(model["requirements"][ref])
        if not l: raise ValueError(f"{ref} has no numeric limit")
        return l[2]
    head, _, key = ref.partition(".")
    for kind in ("use_cases", "constraints", "parts", "requirements", "tests"):
        el = model.get(kind, {}).get(head)
        if el is None: continue
        for bag in (el.get("params") or {}, el.get("inputs") or {}, el.get("attrs") or {}, el):
            if key in bag and isinstance(bag[key], (int, float)): return float(bag[key])
        if kind == "constraints" and key:
            from . import derive as D
            try:
                r = D.eval_constraint(el) if hasattr(D, "eval_constraint") else None
                if r and key in r: return float(r[key])
            except Exception: pass
        raise ValueError(f"{ref}: {head} has no numeric '{key}'")
    raise ValueError(f"{ref}: unknown source")

REF = re.compile(r"\b([A-Z]{1,5}-[A-Z0-9][A-Za-z0-9]*(?:-[A-Z0-9][A-Za-z0-9]*)*(?:\.[A-Za-z_]\w*)?)")   # R-02, UC-01.volume_ml, P-PSU.standby_W, P-LAL-MOT.kt_nm_a (spaces around minus signs)

def evaluate(model, expr: str):
    """Evaluate a derivation expression; returns (value, {ref: value})."""
    refs = {}
    def sub(mo):
        r = mo.group(1); refs[r] = _value(model, r); return f"__v{list(refs).index(r)}"
    py = REF.sub(sub, expr); vals = {f"__v{i}": v for i, v in enumerate(refs.values())}
    def ev(n):
        if isinstance(n, ast.Expression): return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)): return n.value
        if isinstance(n, ast.Name) and n.id in vals: return vals[n.id]
        if isinstance(n, ast.BinOp) and type(n.op) in OPS: return OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in OPS: return OPS[type(n.op)](ev(n.operand))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in FUN: return FUN[n.func.id](*[ev(a) for a in n.args])
        raise ValueError(f"not allowed in a derivation: {ast.dump(n)[:60]}")
    return float(ev(ast.parse(py, mode="eval"))), refs

def check(model) -> list[dict]:
    """One row per derived requirement: derived value from its sources now, stated limit, and whether they agree."""
    out = []
    for rid, r in model.get("requirements", {}).items():
        d = r.get("derive") or {}
        if not d.get("expr"): continue
        row = {"req": rid, "expr": d["expr"], "basis": d.get("basis", ""), "sources": {}, "derived": None, "stated": None, "op": None, "ok": False, "why": ""}
        try:
            v, refs = evaluate(model, d["expr"]); row.update(derived=round(v, 6), sources=refs)
            l = limit(r)
            if not l: row["why"] = "the requirement has no numeric limit to check"; out.append(row); continue
            var, op, stated = l; row.update(stated=stated, op=op, var=var); tol = abs(v) * 1e-6 + 1e-9
            ok = {"<=": stated <= v + tol, "<": stated <= v + tol, ">=": stated >= v - tol, ">": stated >= v - tol, "==": abs(stated - v) <= tol}[op]
            row["ok"] = ok
            row["why"] = "agrees with its source" + (" (stricter than derived)" if ok and abs(stated - v) > tol else "") if ok else \
                f"stated {var} {op} {stated:g} is looser than derived {v:g}: source changed or derivation not applied"
        except Exception as e:
            row["why"] = f"cannot evaluate: {e}"
        out.append(row)
    return out

def without_rationale(model) -> list[str]:
    return [rid for rid, r in model.get("requirements", {}).items()
            if not ((r.get("attrs") or {}).get("rationale") or (r.get("derive") or {}).get("basis") or r.get("rationale"))]
