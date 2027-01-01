"""Small dimensional-analysis layer for engineering quantities.

A value is held in SI with a dimension vector over (kg, m, s, A, K, rad). Radians are carried as a
dimension for reporting but ignored when comparing, as in SI.
Only the units that hardware models actually use are listed; an unknown unit raises UnitError
instead of being guessed.
"""
from __future__ import annotations
import math, re

BASE = ("kg", "m", "s", "A", "K", "rad")

class UnitError(ValueError):
    pass

def _d(**k):
    return tuple(k.get(b, 0) for b in BASE)

# symbol -> (factor to SI, dimension)
_UNITS: dict[str, tuple[float, tuple]] = {
    "1": (1.0, _d()), "": (1.0, _d()), "ratio": (1.0, _d()), "%": (0.01, _d()),
    "kg": (1.0, _d(kg=1)), "g": (1e-3, _d(kg=1)),
    "m": (1.0, _d(m=1)), "mm": (1e-3, _d(m=1)), "um": (1e-6, _d(m=1)), "cm": (1e-2, _d(m=1)),
    "s": (1.0, _d(s=1)), "ms": (1e-3, _d(s=1)), "us": (1e-6, _d(s=1)), "min": (60.0, _d(s=1)), "h": (3600.0, _d(s=1)),
    "A": (1.0, _d(A=1)), "K": (1.0, _d(K=1)),
    "rad": (1.0, _d(rad=1)), "deg": (math.pi / 180, _d(rad=1)), "mrad": (1e-3, _d(rad=1)), "rev": (2 * math.pi, _d(rad=1)),
    "N": (1.0, _d(kg=1, m=1, s=-2)), "kN": (1e3, _d(kg=1, m=1, s=-2)),
    "Nm": (1.0, _d(kg=1, m=2, s=-2)), "N*m": (1.0, _d(kg=1, m=2, s=-2)), "kNm": (1e3, _d(kg=1, m=2, s=-2)),
    "J": (1.0, _d(kg=1, m=2, s=-2)), "kJ": (1e3, _d(kg=1, m=2, s=-2)),
    "W": (1.0, _d(kg=1, m=2, s=-3)), "kW": (1e3, _d(kg=1, m=2, s=-3)),
    "V": (1.0, _d(kg=1, m=2, s=-3, A=-1)),
    "Hz": (1.0, _d(s=-1)), "kHz": (1e3, _d(s=-1)),
    "Pa": (1.0, _d(kg=1, m=-1, s=-2)), "MPa": (1e6, _d(kg=1, m=-1, s=-2)), "GPa": (1e9, _d(kg=1, m=-1, s=-2)),
    "rpm": (2 * math.pi / 60, _d(rad=1, s=-1)),
}

def _parse(unit: str) -> tuple[float, tuple]:
    u = unit.strip().replace("·", "*").replace(" ", "")
    if u in _UNITS:
        return _UNITS[u]
    f, dim = 1.0, [0] * len(BASE)
    # split into numerator / denominators: a*b^2/c/d
    parts = u.split("/")
    for i, grp in enumerate(parts):
        sign = 1 if i == 0 else -1
        for tok in grp.split("*"):
            if not tok:
                continue
            mt = re.fullmatch(r"([A-Za-z%]+)(?:\^?(-?\d+))?", tok)
            if not mt or mt.group(1) not in _UNITS:
                raise UnitError(f"unknown unit '{unit}'")
            fac, d = _UNITS[mt.group(1)]
            p = int(mt.group(2) or 1) * sign
            f *= fac ** p
            dim = [a + b * p for a, b in zip(dim, d)]
    return f, tuple(dim)

class Q:
    """A physical value in SI with its dimension."""
    __slots__ = ("v", "d")
    def __init__(self, v: float, d: tuple = _d()):
        self.v, self.d = float(v), tuple(d)
    @classmethod
    def of(cls, value: float, unit: str) -> "Q":
        f, d = _parse(unit or "1")
        return cls(value * f, d)
    def to(self, unit: str) -> float:
        f, d = _parse(unit)
        if not same_dim(d, self.d):
            raise UnitError(f"cannot express {dim_str(self.d)} in {unit}")
        return self.v / f
    def _chk(self, o):
        o = o if isinstance(o, Q) else Q(o)
        if not same_dim(self.d, o.d):
            raise UnitError(f"adding {dim_str(self.d)} to {dim_str(o.d)}")
        return o
    def __add__(self, o): o = self._chk(o); return Q(self.v + o.v, self.d)
    __radd__ = __add__
    def __sub__(self, o): o = self._chk(o); return Q(self.v - o.v, self.d)
    def __rsub__(self, o): o = self._chk(o); return Q(o.v - self.v, self.d)
    def __mul__(self, o):
        o = o if isinstance(o, Q) else Q(o)
        return Q(self.v * o.v, tuple(a + b for a, b in zip(self.d, o.d)))
    __rmul__ = __mul__
    def __truediv__(self, o):
        o = o if isinstance(o, Q) else Q(o)
        return Q(self.v / o.v, tuple(a - b for a, b in zip(self.d, o.d)))
    def __rtruediv__(self, o):
        o = o if isinstance(o, Q) else Q(o)
        return o / self
    def __pow__(self, p):
        p = p.v if isinstance(p, Q) else p
        return Q(self.v ** p, tuple(a * p for a in self.d))
    def __neg__(self): return Q(-self.v, self.d)
    def __lt__(self, o): o = self._chk(o); return self.v < o.v
    def __gt__(self, o): o = self._chk(o); return self.v > o.v
    def __repr__(self): return f"Q({self.v:g} {dim_str(self.d)})"

def same_dim(a: tuple, b: tuple) -> bool:
    # radians are dimensionless in the end: compare without them, then require the rest to match
    return all(abs(x - y) < 1e-9 for x, y in zip(a[:5], b[:5]))

def dim_str(d: tuple) -> str:
    s = "·".join(f"{b}{'' if p == 1 else p:g}" if isinstance(p, float) else (f"{b}" if p == 1 else f"{b}^{p}") for b, p in zip(BASE, d) if p)
    return s or "1"

def sqrt(x):
    return x ** 0.5 if isinstance(x, Q) else math.sqrt(x)

FUNCS = {"sqrt": sqrt, "pi": math.pi, "min": min, "max": max, "abs": abs}
