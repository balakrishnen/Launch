"""SysML v2 semantics for a workspace of .sysml files: names, types, ports, units and live requirement checks.

What it checks (each finding carries file, line and column, so the editor underlines it):
  * names: every type, specialization, redefinition, connect end, satisfy, verify, allocate, succession and
    transition end resolves (lexical scopes, owned and inherited members, imports, feature chains a.b.c);
  * duplicates: two members with the same name in one namespace;
  * kinds: a part typed by an attribute def, a port by a part def, a def specializing another kind, a transition
    to something that is not a state, a satisfy by something that is not a part;
  * redefinitions: ':>> x' must redefine a feature the owner inherits;
  * ports: both ends of a connect must be ports or parts; two ports typed by the same def whose items flow the
    same way need one end conjugated (~); ports typed by different defs are flagged;
  * units: a value's unit must match its type's dimension (MassValue = 3 [m] is wrong), arithmetic must add like
    with like, and an unknown unit is reported rather than guessed;
  * requirements: every require constraint is evaluated with real values. The subject is bound to the part that
    satisfies it, redefinitions in usages win over defaults in definitions, and calc defs are called. The result
    is met, violated (with the numbers) or unknown (with the missing value).
"""
from __future__ import annotations
import math, re
from dataclasses import dataclass
from .syntax import Node, Ref, Expr, Diag, parse
from .. import units as U

# ------------------------------------------------------------------------------------------------- standard library

_DIM = {   # quantity value types and ISQ features -> an SI unit of that dimension
    "MassValue": "kg", "mass": "kg", "LengthValue": "m", "length": "m", "distance": "m", "DistancePerTimeValue": "m/s",
    "TimeValue": "s", "DurationValue": "s", "duration": "s", "time": "s", "SpeedValue": "m/s", "speed": "m/s", "VelocityValue": "m/s",
    "AccelerationValue": "m/s^2", "acceleration": "m/s^2", "ForceValue": "N", "force": "N", "TorqueValue": "N*m", "torque": "N*m",
    "MomentOfForceValue": "N*m", "PowerValue": "W", "power": "W", "EnergyValue": "J", "energy": "J", "WorkValue": "J",
    "FrequencyValue": "Hz", "frequency": "Hz", "AngularVelocityValue": "rad/s", "angularVelocity": "rad/s", "RotationalFrequencyValue": "Hz",
    "AngularAccelerationValue": "rad/s^2", "MomentOfInertiaValue": "kg*m^2", "momentOfInertia": "kg*m^2", "PressureValue": "Pa", "pressure": "Pa",
    "StressValue": "Pa", "AreaValue": "m^2", "area": "m^2", "VolumeValue": "m^3", "volume": "m^3",
    "ThermodynamicTemperatureValue": "K", "TemperatureValue": "K", "temperature": "K", "thermodynamicTemperature": "K",
    "ElectricCurrentValue": "A", "CurrentValue": "A", "electricCurrent": "A", "ElectricPotentialValue": "V", "VoltageValue": "V", "voltage": "V",
    "PlaneAngleValue": "rad", "AngleValue": "rad", "angle": "rad", "HeatCapacityValue": "J/K", "ThermalConductanceValue": "W/K",
    "TorsionalStiffnessValue": "N*m/rad", "StiffnessValue": "N/m", "DensityValue": "kg/m^3", "density": "kg/m^3",
}
_SCALARS = ["Real", "Integer", "Natural", "Positive", "Rational", "Boolean", "String", "Number", "Complex", "NumericalValue", "ScalarValue"]
_BASE_KINDS = {"Part": "part", "Item": "item", "Port": "port", "Action": "action", "State": "state", "Requirement": "requirement",
               "Constraint": "constraint", "Calculation": "calc", "Connection": "connection", "Interface": "interface",
               "Occurrence": "occurrence", "Anything": "attribute", "AttributeValue": "attribute", "UseCase": "use case", "Analysis": "analysis"}
LIB_PACKAGES = ["ScalarValues", "ISQ", "ISQBase", "ISQMechanics", "ISQSpaceTime", "ISQThermodynamics", "ISQElectromagnetism", "SI", "USCustomaryUnits",
                "Quantities", "MeasurementReferences", "Base", "Parts", "Items", "Ports", "Actions", "States", "Requirements", "Constraints",
                "Calculations", "Connections", "Interfaces", "Occurrences", "UseCases", "Analysis", "Cases", "Links", "Objects", "Performances",
                "Transfers", "ControlPerformances", "TradeStudies", "Metaobjects", "KerML", "SysML", "RiskMetadata", "ModelingMetadata",
                "ParametersOfInterestMetadata", "ImageMetadata", "StandardViewDefinitions", "NumericalFunctions", "BaseFunctions",
                "ScalarFunctions", "RealFunctions", "TrigFunctions", "SequenceFunctions", "CollectionFunctions", "ControlFunctions",
                "StatisticsFunctions", "VectorValues", "VectorFunctions", "Collections", "SampledFunctions", "StringFunctions", "DataFunctions"]

def _lib() -> Node:
    root = Node("file", file="<library>")
    def pkg(name):
        p = Node("package", name=name, file="<library>", parent=root); root.children.append(p); return p
    sv = pkg("ScalarValues")
    for t in _SCALARS:
        sv.children.append(Node("attribute", is_def=True, name=t, file="<library>", parent=sv))
    for pname in ("ISQ", "ISQBase", "ISQMechanics", "ISQSpaceTime", "ISQThermodynamics", "ISQElectromagnetism", "Quantities"):
        p = pkg(pname)
        for t, u in _DIM.items():
            n = Node("attribute", is_def=t[0].isupper(), name=t, file="<library>", parent=p)
            n.text = u
            p.children.append(n)
    for pname, base in (("Parts", "Part"), ("Items", "Item"), ("Ports", "Port"), ("Actions", "Action"), ("States", "State"), ("Requirements", "Requirement"),
                        ("Constraints", "Constraint"), ("Calculations", "Calculation"), ("Connections", "Connection"), ("Interfaces", "Interface"),
                        ("Occurrences", "Occurrence"), ("Base", "Anything"), ("UseCases", "UseCase"), ("Analysis", "Analysis")):
        p = pkg(pname)
        p.children.append(Node(_BASE_KINDS[base], is_def=True, name=base, file="<library>", parent=p))
    for pname in LIB_PACKAGES:
        if not any(c.name == pname for c in root.children):
            pkg(pname)
    return root

import json as _json, os as _os
try:
    _KERNEL_NAMES = {k: set(v) for k, v in _json.load(open(_os.path.join(_os.path.dirname(__file__), "library", "kernel_names.json"))).items()}
except OSError:
    _KERNEL_NAMES = {}
# names every model sees without an import (features of Base::Anything, Occurrences and Performances that usages inherit)
_KERNEL_ANY = _KERNEL_NAMES.get("Occurrences", set()) | _KERNEL_NAMES.get("Performances", set()) | _KERNEL_NAMES.get("Base", set())
_BUILTIN_FEATURES = {"start", "done", "this", "self", "that", "that_", "none"}
_KERNEL = {"ScalarValues", "Base", "KerML", "Links", "Objects", "Performances", "Occurrences", "Transfers", "ControlPerformances",
           "NumericalFunctions", "BaseFunctions", "ScalarFunctions", "RealFunctions", "TrigFunctions", "SequenceFunctions",
           "CollectionFunctions", "ControlFunctions", "StatisticsFunctions", "VectorValues", "VectorFunctions", "Collections",
           "DataFunctions", "StringFunctions", "Metaobjects", "Clocks", "Observation", "Triggers", "SpatialFrames", "Time"}
LIB = _lib()
_LIB_BY_NAME: dict[str, Node] = {}
for _p in LIB.children:
    for _c in _p.children:
        _LIB_BY_NAME.setdefault(_c.name, _c)
_LIB_PKG = {p.name: p for p in LIB.children}

# ------------------------------------------------------------------------------------------------- units and values

def _islib(n) -> bool:
    return n.file == "<library>" or n.file.startswith("lib:")

class UnitProblem(Exception):
    pass

@dataclass
class QV:
    """A value in SI with its dimension; dimensionless numbers have dim None."""
    v: float
    d: tuple | None = None
    def fmt(self, unit: str | None = None) -> str:
        if self.d is None:
            return _num(self.v)
        if unit:
            try:
                f, _ = _unit(unit)
                return f"{_num(self.v / f)} {unit}"
            except UnitProblem:
                pass
        return f"{_num(self.v)} {_si_name(self.d)}"

def _num(x: float) -> str:
    if isinstance(x, bool):
        return str(x).lower()
    if float(x).is_integer() and abs(x) < 1e12:
        return str(int(x))
    return f"{x:.6g}"

_SI_NAMES = {}
def _si_name(d):
    if not _SI_NAMES:
        for u in ("kg", "m", "s", "A", "K", "N", "N*m", "W", "J", "Hz", "Pa", "V", "m/s", "m/s^2", "kg*m^2", "rad/s", "rad", "N*m/rad", "W/K", "J/K", "N/m", "m^2", "m^3"):
            try:
                _SI_NAMES.setdefault(tuple(U.Q.of(1, u).d), u)
            except Exception:
                pass
    d = tuple(d)
    if d in _SI_NAMES:
        return _SI_NAMES[d]
    for k, v in _SI_NAMES.items():        # radians are dimensionless: Hz and rad/s^0.5-flavoured results both read as Hz
        if k[:5] == d[:5] and not any(k[5:]):
            return v
    return "SI" + str(tuple(round(x, 3) for x in d))

_TEMP_OFFSET = {"°C": 273.15, "degC": 273.15, "Cel": 273.15}

def _unit(raw: str) -> tuple[float, tuple]:
    u = re.sub(r"\b(SI|ISQ|USCustomaryUnits)::", "", raw.strip())
    u = u.replace("'", "").replace("²", "^2").replace("³", "^3").replace("·", "*").replace("⋅", "*").replace("**", "^").replace(" ", "").replace("Ω", "Ohm").replace("°", "deg").replace("µ", "u").replace("μ", "u")
    u = {"Nm": "N*m", "kg·m²": "kg*m^2", "rpm": "rpm", "'°C'": "°C", "degC": "degC", "km/h": "kph"}.get(u, u)
    if u in _TEMP_OFFSET or u == "degC":
        return 1.0, tuple(U.Q.of(1, "K").d)
    if u.startswith("1/"):
        f, d = _unit(u[2:])
        return 1 / f, tuple(-x for x in d)
    try:
        q = U.Q.of(1.0, u)
    except Exception:
        raise UnitProblem(f"unknown unit [{raw}]")
    return q.v, tuple(q.d)

def _same_dim(a, b) -> bool:
    # radians are dimensionless in SI
    if a is None or b is None:
        return (a is None or all(x == 0 for x in a[:5])) and (b is None or all(x == 0 for x in b[:5]))
    return tuple(a[:5]) == tuple(b[:5])

# ------------------------------------------------------------------------------------------------- workspace

@dataclass
class ReqResult:
    req: Node
    by: Node | None
    status: str          # met | violated | unknown
    detail: str
    constraint: str

_LIBWS = None
LIB_DIR = __import__("os").path.join(__import__("os").path.dirname(__file__), "library")

def library() -> "Workspace | None":
    """The SysML v2 standard library (Systems and Domain Libraries), parsed and resolved once per process."""
    global _LIBWS
    if _LIBWS is None:
        import glob, os
        files = {}
        for f in sorted(glob.glob(os.path.join(LIB_DIR, "**", "*.sysml"), recursive=True)):
            files["lib:" + os.path.relpath(f, LIB_DIR)] = open(f, encoding="utf-8").read()
        _LIBWS = Workspace(files, is_library=True) if files else False
    return _LIBWS or None

class Workspace:
    def __init__(self, files: dict[str, str], is_library: bool = False):
        self.is_library = is_library
        self.lib = None if is_library else library()
        self.texts = dict(files)
        self.roots: dict[str, Node] = {}
        self.diags: list[Diag] = []
        for name, text in files.items():
            root, d = parse(text, name)
            self.roots[name] = root
            self.diags += d
        self.index: dict[str, Node] = {}
        self.refs: list[tuple[Node, Ref, str]] = []          # (context, ref, role)
        self.seg_targets: dict[int, list] = {}               # id(ref) -> [node per segment]
        self.results: list[ReqResult] = []
        self.values: dict[int, QV | bool | str] = {}       # id(feature node) -> evaluated default value
        self._members_cache: dict[int, dict] = {}
        self._busy: set = set()
        self._stubs: dict = {}
        self._base_cache: dict = {}
        self._build()

    # -- helpers
    def diag(self, sev, msg, node_or_ref, code, file=None):
        f = file or getattr(node_or_ref, "file", "") or ""
        text = self.texts.get(f, "")
        if isinstance(node_or_ref, Ref):
            s, e = node_or_ref.start, node_or_ref.end
        elif isinstance(node_or_ref, Expr):
            s, e = node_or_ref.start, node_or_ref.end
        else:
            n = node_or_ref
            s, e = (n.name_span if n.name_span else (n.start, min(n.end, n.start + 60) if n.end > n.start else n.start + 1))
        l1 = text.count("\n", 0, s) + 1; c1 = s - (text.rfind("\n", 0, s) + 1) + 1
        l2 = text.count("\n", 0, e) + 1; c2 = e - (text.rfind("\n", 0, e) + 1) + 1
        self.diags.append(Diag(severity=sev, message=msg, file=f, line=l1, col=c1, endLine=l2, endCol=c2, code=code))

    def _file_of(self, n: Node) -> str:
        while n is not None and n.kind != "file":
            n = n.parent
        return n.file if n is not None else ""

    def _build(self):
        for root in self.roots.values():
            for n in root.walk():
                if n.kind != "file" and not n.file:
                    n.file = root.file
                q = n.qname()
                if q and n.kind not in ("doc", "comment"):
                        self.index.setdefault(q, n)
        for root in self.roots.values():
            self._check_duplicates(root)
        for root in self.roots.values():
            self._resolve_all(root)
        if self.is_library:
            self.diags = [d for d in self.diags if d["severity"] == "error" and d["code"] == "syntax"]
            return
        for root in self.roots.values():
            for n in root.walk():
                self._check_node(n)
        self._evaluate()

    def _check_duplicates(self, ns: Node):
        seen = {}
        for c in ns.children:
            if c.name and c.kind not in ("doc", "comment", "import", "package") and not c.refs.get("implicit_name"):
                if c.name in seen and seen[c.name].parent is ns and ns.kind != "file":
                    self.diag("error", f"'{c.name}' is declared twice in {ns.name or 'this namespace'}", c, "duplicate")
                seen[c.name] = c
            self._check_duplicates(c)

    # -- membership
    _IMPLICIT = {"part": ("Parts", "Part"), "item": ("Items", "Item"), "port": ("Ports", "Port"), "action": ("Actions", "Action"),
                 "state": ("States", "StateAction"), "requirement": ("Requirements", "RequirementCheck"), "connection": ("Connections", "Connection"),
                 "interface": ("Interfaces", "Interface"), "occurrence": ("Occurrences", "Occurrence"), "use case": ("UseCases", "UseCase"),
                 "calc": ("Calculations", "Calculation"), "constraint": ("Constraints", "ConstraintCheck"), "verification": ("VerificationCases", "VerificationCase"),
                 "analysis": ("AnalysisCases", "AnalysisCase"), "flow": ("Flows", "Message"), "allocation": ("Allocations", "Allocation")}

    def _implicit_base(self, n: Node) -> Node | None:
        spec = self._IMPLICIT.get(n.kind)
        if spec is None or self.lib is None or _islib(n):
            return None
        key = spec
        cache = self._base_cache
        if key not in cache:
            pkg = self.lib._global(spec[0])
            cache[key] = None if pkg is None else next((c for c in pkg.children if c.name == spec[1] and c.is_def), None)
        return cache[key]

    def general_types(self, n: Node, implicit: bool = True) -> list[Node]:
        """Types a node inherits members from: its definitions (:), what it specializes or subsets (:>), what it redefines (:>>),
        and, as in the standard, the Systems Library base of its kind (Parts::Part, Items::Item, ...)."""
        out = []
        for r in n.types + n.specs + n.redefs:
            if r.target is not None and r.target is not n:
                out.append(r.target)
        if implicit:
            b = self._implicit_base(n)
            if b is not None:
                out.append(b)
        return out

    def members(self, ns: Node, _seen=None) -> dict[str, Node]:
        """Named members visible in a namespace: owned first, then inherited, then imported.
        Cycles (mutual imports, circular specialization) are cut by the namespaces being computed."""
        key = id(ns)
        if key in self._members_cache:
            return self._members_cache[key]
        if self.lib is not None and ns.file.startswith("lib:"):
            return self.lib.members(ns)
        if key in self._busy:
            return {c.name: c for c in ns.children if c.name and c.kind not in ("doc", "comment")}
        self._busy.add(key)
        try:
            out: dict[str, Node] = {}
            for c in ns.children:
                if c.kind in ("doc", "comment"):
                    continue
                if c.name and c.name not in out:
                    out[c.name] = c
                if c.short and c.short not in out:
                    out[c.short] = c
            for g in self.general_types(ns):
                for k, v in self.members(g).items():
                    out.setdefault(k, v)
            for c in ns.children:
                if c.kind == "import":
                    for k, v in self._imported(c, ns).items():
                        out.setdefault(k, v)
        finally:
            self._busy.discard(key)
        if not self._busy:
            self._members_cache[key] = out
        return out

    def _imported(self, imp: Node, ns: Node) -> dict:
        r: Ref = imp.refs["target"]
        parts = r.parts
        if parts[-1] in ("*", "**"):
            target = self._resolve_qn(parts[:-1], ns, for_import=True)
            if target is None:
                return {}
            out = {k: v for k, v in self.members(target).items()}
            if parts[-1] == "**":
                for d in target.walk():
                    if d.name and d is not target:
                        out.setdefault(d.name, d)
            return out
        target = self._resolve_qn(parts, ns, for_import=True)
        return {target.name: target} if target is not None and target.name else {}

    def _global(self, name: str) -> Node | None:
        for root in self.roots.values():
            for c in root.children:
                if c.name == name or c.short == name:
                    return c
        if self.lib is not None:
            g = self.lib._global(name)
            if g is not None:
                return g
        if name in _LIB_PKG:
            return _LIB_PKG[name]
        return None

    def _unalias(self, n: Node | None) -> Node | None:
        seen = 0
        while n is not None and n.kind == "alias" and seen < 8:
            r = n.refs.get("target")
            if r is None:
                return n
            if r.target is None:
                self.resolve(r, n.parent or n, "alias")
            n = r.target; seen += 1
        return n

    def _kernel_stub(self, name: str) -> Node:
        st = self._stubs.get(name)
        if st is None:
            st = Node("attribute", is_def=name[:1].isupper(), name=name, file="<library>")
            st.refs["stub"] = True
            self._stubs[name] = st
        return st

    def _imports_kernel(self, scope: Node | None, name: str = "") -> bool:
        """The name is declared in a KerML kernel library that this scope imports (we summarize those by name)."""
        n = scope
        while n is not None:
            for c in n.children:
                if c.kind == "import":
                    pk = c.refs["target"].parts[0]
                    if pk in _KERNEL_NAMES and (not name or name in _KERNEL_NAMES[pk]):
                        return True
            n = n.parent
        return False

    def lookup(self, name: str, scope: Node | None) -> Node | None:
        if name in _BUILTIN_FEATURES:
            return self._kernel_stub(name)
        n = scope
        while n is not None:
            m = self.members(n)
            if name in m:
                return self._unalias(m[name])
            n = n.parent
        g = self._global(name)
        if g is not None:
            return self._unalias(g)
        k = _LIB_BY_NAME.get(name)
        if k is not None and k.parent is not None and k.parent.name in _KERNEL:
            return k
        if self._imports_kernel(scope, name) or name in _KERNEL_ANY:
            return self._kernel_stub(name)      # a name from a KerML kernel library we summarize rather than parse
        return None

    def _resolve_qn(self, parts: list[str], scope: Node, for_import=False) -> Node | None:
        cur = self.lookup(parts[0], scope)
        for p in parts[1:]:
            if cur is None:
                return None
            nxt = self.members(cur).get(p)
            if nxt is None and cur.file == "<library>" and ((cur.kind == "package" and p in _KERNEL_NAMES.get(cur.name, ())) or cur.refs.get("stub")):
                nxt = self._kernel_stub(p)
            cur = self._unalias(nxt)
        return cur

    def resolve(self, r: Ref, scope: Node, role: str = "") -> Node | None:
        segs = []
        cur = None
        for i, p in enumerate(r.parts):
            if p in ("*", "**"):
                break
            if i == 0:
                cur = self.lookup(p, scope)
            else:
                if cur is None:
                    break
                base = cur
                cur = self._unalias(self.members(base).get(p))
                if cur is None and r.chain:
                    # a chain through a usage continues into its type's features
                    for g in self.general_types(base):
                        cur = self.members(g).get(p)
                        if cur is not None:
                            break
                if cur is None and not self._closed(base):
                    cur = self._kernel_stub(p)      # the base inherits from a library type we do not model feature by feature
            segs.append(cur)
        r.target = cur if len(segs) == len([p for p in r.parts if p not in ("*", "**")]) else None
        self.seg_targets[id(r)] = segs
        self.refs.append((scope, r, role))
        return r.target

    def _report_unresolved(self, r: Ref, n: Node):
        segs = self.seg_targets.get(id(r), [])
        ok = [x for x in segs if x is not None]
        if not ok:
            self.diag("error", f"cannot find '{r.parts[0]}'" + (f" (in '{r.text()}')" if len(r.parts) > 1 else ""), r, "unresolved", n.file)
            return
        base = ok[-1]
        missing = r.parts[len(ok)] if len(ok) < len(r.parts) else r.parts[-1]
        structural = all(self.kind_of(x) in ("part", "port", "item", "attribute", "package") for x in ok) and all(self._closed(x) for x in ok)
        self.diag("error" if structural else "info", f"'{base.name}' has no feature '{missing}'" + ("" if structural else " that Launch can see (it may be implicit in the standard library)"), r, "unresolved", n.file)

    def _closed(self, n: Node, _seen=None) -> bool:
        """True when every type n inherits from is declared in the user's files (so a missing feature is a real error)."""
        _seen = _seen or set()
        if id(n) in _seen:
            return True
        _seen.add(id(n))
        if n.file == "<library>" or n.file.startswith("lib:") or n.refs.get("stub"):
            return False
        for r in n.types + n.specs + n.redefs:
            if r.target is None or not self._closed(r.target, _seen):
                return False
        return True   # the implicit Systems Library base is searched during resolution, so a miss here is real

    def _resolve_all(self, root: Node):
        # types first (members depend on them), then everything else
        order = list(root.walk())
        pending = []
        for n in order:
            scope = n.parent if n.parent is not None else n
            for r in n.types:
                if self.resolve(r, scope, "type") is None:
                    pending.append((n, r, "type"))
            for r in n.specs:
                if self.resolve(r, scope, "spec") is None:
                    pending.append((n, r, "spec"))
        self._members_cache.clear()
        self._pending = pending
        for n in order:
            scope = n.parent if n.parent is not None else n
            for r in n.redefs:
                owner = n.parent
                t = None
                if owner is not None:
                    inh = {}
                    for g in self.general_types(owner):
                        inh.update(self.members(g))
                    t = inh.get(r.parts[-1]) if len(r.parts) == 1 else self._resolve_qn(r.parts, scope)
                    self.seg_targets[id(r)] = [t]; r.target = t; self.refs.append((scope, r, "redef"))
                if t is None and owner is not None and self._closed(owner) and (owner.types or owner.specs):
                    self.diag("warning", f"'{r.text()}' redefines nothing: {owner.name if owner is not None and owner.name else 'the owner'} inherits no feature of that name", r, "redefinition", n.file)
        self._members_cache.clear()
        for n, r, role in self._pending:        # names that only became visible through a redefinition or a later type
            scope = n.parent if n.parent is not None else n
            self.refs = [x for x in self.refs if x[1] is not r]
            if self.resolve(r, scope, role) is not None:
                continue
            if role == "type":
                self.diag("error", f"unknown type '{r.text()}'", r, "unresolved", n.file)
            elif len(r.parts) > 1 and any(self.seg_targets.get(id(r), [])):
                self._report_unresolved(r, n)
            else:
                self.diag("error", f"nothing named '{r.text()}' to {'specialize' if n.is_def else 'subset'}", r, "unresolved", n.file)
        self._members_cache.clear()
        for n in order:
            scope = n.parent if n.parent is not None else n
            if n.kind == "import":
                r = n.refs["target"]; parts = [p for p in r.parts if p not in ("*", "**")]
                t = self._resolve_qn(parts, scope)
                r.target = t; self.seg_targets[id(r)] = [t]; self.refs.append((scope, r, "import"))
                if t is None and parts[0] not in _LIB_PKG:
                    self.diag("error", f"cannot import '{r.text()}': no such package or element", r, "unresolved", n.file)
                continue
            for key, r in list(n.refs.items()):
                if not isinstance(r, Ref):
                    continue
                if key in ("trigger", "effect", "via"):
                    if self.resolve(r, n if n.kind != "transition" else scope, key) is None:
                        self.diag("info", f"'{r.text()}' is not declared; add an item or attribute def for it to type the signal", r, "unresolved-signal", n.file)
                    continue
                sc = scope
                if self.resolve(r, sc, key) is None:
                    self._report_unresolved(r, n)
            for key in ("guard",):
                if isinstance(n.refs.get(key), Expr):
                    self._resolve_expr(n.refs[key], scope)
            if n.value is not None:
                self._resolve_expr(n.value, n.parent or n)
            for e in n.exprs:
                self._resolve_expr(e, n)

    def _resolve_expr(self, e: Expr, scope: Node):
        if e.op == "ref":
            r: Ref = e.value
            if self.resolve(r, scope, "expr") is None and r.parts[0] not in _FUNCS:
                # evaluated later in an instance context (a subject bound by satisfy); unresolved names are reported there
                pass
        for a in e.args:
            if isinstance(a, Expr):
                self._resolve_expr(a, scope)

    # -- per-node checks
    def kind_of(self, n: Node | None) -> str | None:
        if n is None:
            return None
        if n.kind != "feature":
            return n.kind
        for g in self.general_types(n):
            k = self.kind_of(g)
            if k:
                return k
        return "attribute"

    _COMPAT = {"part": {"part", "item", "occurrence"}, "item": {"item", "part", "occurrence"}, "attribute": {"attribute", "enum"},
               "port": {"port"}, "action": {"action", "calc", "state"}, "state": {"state", "action"}, "requirement": {"requirement", "concern", "constraint"},
               "constraint": {"constraint", "requirement"}, "calc": {"calc", "action"}, "connection": {"connection", "interface"},
               "interface": {"interface", "connection"}, "use case": {"use case", "case"}, "occurrence": {"occurrence", "part", "item"},
               "enum": {"enum", "attribute"}, "allocation": {"allocation"}, "flow": {"flow", "connection"}, "verification": {"verification", "case"},
               "analysis": {"analysis", "case", "calc"}, "concern": {"concern", "requirement"}, "view": {"view"}, "viewpoint": {"viewpoint", "requirement"}}

    def _check_node(self, n: Node):
        k = n.kind
        if k in ("file", "doc", "comment", "import", "unknown"):
            return
        mykind = self.kind_of(n)
        for r in n.types:
            t = r.target
            if t is None or _islib(t) and t.kind == "attribute" and mykind == "attribute":
                continue
            tk = t.kind
            if not t.is_def and t.kind not in ("package",) and n.kind != "feature":
                self.diag("error", f"'{r.text()}' is a usage ({tk}); a {k} must be typed by a definition", r, "kind", n.file)
                continue
            if t.kind == "package":
                self.diag("error", f"'{r.text()}' is a package, not a type", r, "kind", n.file); continue
            if mykind in self._COMPAT and tk not in self._COMPAT[mykind] and not _islib(t) and not n.direction and n.role not in ("return", "subject", "actor"):
                self.diag("error", f"a {mykind} cannot be typed by {tk} def '{t.name}'", r, "kind", n.file)
            if k == "port" and r.conj and tk != "port":
                self.diag("error", "only a port can be conjugated with ~", r, "kind", n.file)
        if n.is_def:
            for r in n.specs:
                t = r.target
                if t is not None and not _islib(t) and t.kind in self._COMPAT and k in self._COMPAT and t.kind not in self._COMPAT[k]:
                    self.diag("error", f"{k} def '{n.name}' cannot specialize {t.kind} def '{t.name}'", r, "kind", n.file)
        if k in ("connection", "interface") and n.role == "connect":
            self._check_connect(n)
        if k == "transition":
            for key in ("src", "dst"):
                r = n.refs.get(key)
                if isinstance(r, Ref) and r.target is not None and self.kind_of(r.target) not in ("state", "action", "control") and not r.target.refs.get("stub"):
                    self.diag("error", f"transition {'source' if key == 'src' else 'target'} '{r.text()}' is a {self.kind_of(r.target)}, not a state", r, "kind", n.file)
        if k == "succession":
            for key in ("src", "dst"):
                r = n.refs.get(key)
                if isinstance(r, Ref) and r.target is not None and self.kind_of(r.target) not in ("action", "state", "calc", "control", "use case", "case", "analysis", "verification", "occurrence", "part", "item", "port", "feature", "attribute") and r.parts[-1] not in ("start", "done"):
                    self.diag("warning", f"'{r.text()}' is a {self.kind_of(r.target)}; successions order actions and states", r, "kind", n.file)
        if k == "satisfy":
            rq, by = n.refs.get("req"), n.refs.get("by")
            if isinstance(rq, Ref) and rq.target is not None and self.kind_of(rq.target) not in ("requirement", "concern", "constraint"):
                self.diag("error", f"'{rq.text()}' is a {self.kind_of(rq.target)}, not a requirement", rq, "kind", n.file)
            if isinstance(by, Ref) and by.target is not None and self.kind_of(by.target) not in ("part", "item", "action", "occurrence", "port", "state", "attribute"):
                self.diag("warning", f"'{by.text()}' is a {self.kind_of(by.target)}; a requirement is usually satisfied by a part", by, "kind", n.file)
        if k == "verify":
            rq = n.refs.get("req")
            if isinstance(rq, Ref) and rq.target is not None and self.kind_of(rq.target) not in ("requirement", "concern"):
                self.diag("error", f"'{rq.text()}' is a {self.kind_of(rq.target)}, not a requirement", rq, "kind", n.file)
        # values and units
        if n.value is not None:
            want = self._dim_of_type(n)
            try:
                got = self._dim_expr(n.value, n)
            except UnitProblem as e:
                self.diag("error" if "cannot" in str(e) else "warning", str(e), n.value, "units", n.file)
                got = "?"
            if want not in (None, "?") and got not in (None, "?") and not _same_dim(want, got):
                self.diag("error", f"'{n.name}' is a {self._type_name(n)} but its value is in {_si_name(got)}", n.value, "units", n.file)
            if want not in (None, "?") and got is None and not (n.value.op in ("ref", "call", "bool", "str", "null")) and not self._is_zero(n.value):
                self.diag("warning", f"'{n.name}' is a {self._type_name(n)} but its value has no unit", n.value, "units", n.file)

    def _is_zero(self, e: Expr) -> bool:
        return e.op == "num" and e.value == 0

    def _check_connect(self, n: Node):
        ends = [n.refs.get("src"), n.refs.get("dst")]
        nodes = [r.target if isinstance(r, Ref) else None for r in ends]
        for r, t in zip(ends, nodes):
            if t is not None and self.kind_of(t) not in ("port", "part", "item", "occurrence", "attribute", "action", "state"):
                self.diag("error", f"connect end '{r.text()}' is a {self.kind_of(t)}; connect ports or parts", r, "kind", n.file)
        if all(t is not None and self.kind_of(t) == "port" for t in nodes):
            (ra, rb), (a, b) = ends, nodes
            ta = next((r for r in a.types), None); tb = next((r for r in b.types), None)
            if ta is not None and tb is not None and ta.target is not None and tb.target is not None:
                if ta.target is not tb.target:
                    self.diag("warning", f"ports '{ra.text()}' ({'~' if ta.conj else ''}{ta.target.name}) and '{rb.text()}' ({'~' if tb.conj else ''}{tb.target.name}) have different port defs", n, "ports", n.file)
                else:
                    da, db = self._port_dirs(ta.target, ta.conj), self._port_dirs(tb.target, tb.conj)
                    # ports at the same level (siblings) must be conjugate; a delegation to a nested part's port keeps the direction
                    delegation = len(ra.parts) != len(rb.parts)
                    if da and db and not delegation and da == db and any(d in ("in", "out") for d in da.values()):
                        self.diag("warning", f"both ends of this connect {'send' if 'out' in da.values() else 'receive'} {', '.join(da)}: conjugate one port with ~{ta.target.name}", n, "ports", n.file)

    def _port_dirs(self, pdef: Node, conj: bool) -> dict:
        out = {}
        for c in pdef.children:
            if c.name and c.direction:
                d = c.direction
                if conj and d in ("in", "out"):
                    d = "out" if d == "in" else "in"
                out[c.name] = d
        return out

    def _type_name(self, n: Node) -> str:
        for r in n.types + n.specs:
            if r.target is not None:
                return r.target.name
        return "value"

    def _dim_of_type(self, n: Node, _seen=None):
        _seen = _seen or set()
        if id(n) in _seen:
            return None
        _seen.add(id(n))
        for r in n.types + n.specs + n.redefs:
            t = r.target
            if t is None:
                continue
            if t.file == "<library>" and t.text:
                return _unit(t.text)[1]
            if t.file.startswith("lib:") and t.name in _DIM:
                return _unit(_DIM[t.name])[1]
            if t.file == "<library>":
                continue
            d = self._dim_of_type(t, _seen)
            if d is not None:
                return d
        return None

    def _dim_expr(self, e: Expr, scope: Node):
        """Dimension of an expression, or None for a plain number, '?' when it depends on names not known yet."""
        if e.op == "num":
            return None
        if e.op == "unit":
            inner = self._dim_expr(e.args[0], scope)
            if re.fullmatch(r"[a-z_][A-Za-z0-9_.]*", e.unit.strip()) and e.unit.strip() not in ("kg", "m", "mm", "s", "ms", "km", "g", "h", "min", "rad", "deg", "rpm", "mrad", "us", "um", "ns", "mA", "mV", "mN", "kN", "kW", "kJ", "kHz", "kPa", "bar", "mph", "hp", "in", "ft", "mi", "lb", "t", "d", "l", "mL", "gal", "lbf", "psi", "mpg", "kph", "mg", "kOhm", "ohm", "kV", "kA", "mAh", "mW", "cm"):
                return "?"      # [source]: a coordinate frame or measurement reference, not a unit
            f, d = _unit(e.unit)
            if inner not in (None, "?"):
                return tuple(a + b for a, b in zip(inner, d))
            return d
        if e.op in ("str", "bool", "null", "seq", "if", "index"):
            return "?"
        if e.op == "ref":
            r: Ref = e.value
            t = r.target
            if t is None:
                return "?"
            return self._dim_of_type(t) or "?"
        if e.op == "un":
            return self._dim_expr(e.args[0], scope) if e.value in ("-", "+") else "?"
        if e.op == "bin":
            a, b = (self._dim_expr(x, scope) for x in e.args)
            op = e.value
            if a == "?" or b == "?":
                return "?"
            if op in ("+", "-", "<", "<=", ">", ">=", "==", "!="):
                if not _same_dim(a, b) and not (self._is_zero(e.args[0]) or self._is_zero(e.args[1])):
                    raise UnitProblem(f"cannot {'add' if op == '+' else 'subtract' if op == '-' else 'compare'} {_si_name(a) if a else 'a plain number'} and {_si_name(b) if b else 'a plain number'}")
                return a if op in ("+", "-") else "?"
            if op == "*":
                if a is None: return b
                if b is None: return a
                return tuple(x + y for x, y in zip(a, b))
            if op == "/":
                if b is None: return a
                if a is None: return tuple(-y for y in b)
                return tuple(x - y for x, y in zip(a, b))
            if op == "^":
                if a is None: return None
                p = e.args[1]
                if p.op == "num":
                    return tuple(x * p.value for x in a)
                return "?"
            return "?"
        return "?"

    # -- evaluation ------------------------------------------------------------------------------------------------

    def _evaluate(self):
        # satisfy bindings: requirement -> parts
        sat: dict[int, list[tuple[Node, Node]]] = {}
        for root in self.roots.values():
            for n in root.walk():
                if n.kind == "satisfy":
                    rq, by = n.refs.get("req"), n.refs.get("by")
                    req = rq.target if isinstance(rq, Ref) else None
                    part = by.target if isinstance(by, Ref) else None
                    if req is None:
                        continue
                    if part is None and n.parent is not None and n.parent.kind in ("part", "item", "occurrence"):
                        part = n.parent          # 'satisfy R;' inside a part satisfies it by that part
                    sat.setdefault(id(req), []).append((n, part))
        for root in self.roots.values():
            for n in root.walk():
                if n.kind == "requirement" and not n.is_def:
                    binds = sat.get(id(n), [])
                    for s, part in (binds or [(None, None)]):
                        self._eval_requirement(n, part, s)
                elif n.kind == "requirement" and n.is_def and id(n) in sat:
                    for s, part in sat[id(n)]:
                        self._eval_requirement(n, part, s)
        for root in self.roots.values():
            for n in root.walk():
                if n.value is not None and n.kind in ("attribute", "feature"):
                    try:
                        self.values[id(n)] = self.eval(n.value, _Ctx(self, inst=n.parent, scope=n.parent))
                    except (_Unknown, UnitProblem, RecursionError, TypeError, ValueError, ZeroDivisionError, OverflowError, AttributeError):
                        pass

    def _constraints(self, req: Node, _seen=None) -> list[Node]:
        _seen = _seen or set()
        if id(req) in _seen:
            return []
        _seen.add(id(req))
        out = [c for c in req.children if c.kind == "constraint" and c.role in ("require", None) and (c.exprs or c.types)]
        for g in self.general_types(req):
            if g.kind in ("requirement", "concern"):
                out += self._constraints(g, _seen)
        return out

    def _subject(self, req: Node, _seen=None) -> Node | None:
        _seen = _seen or set()
        if id(req) in _seen:
            return None
        _seen.add(id(req))
        for c in req.children:
            if c.role == "subject":
                return c
        for g in self.general_types(req):
            s = self._subject(g, _seen)
            if s is not None:
                return s
        return None

    def _eval_requirement(self, req: Node, part: Node | None, sat: Node | None):
        cons = self._constraints(req)
        if not cons:
            return
        subj = self._subject(req)
        ctx = _Ctx(self, inst=req, scope=req, bind={id(subj): part} if subj is not None and part is not None else {})
        details, status = [], "met"
        for c in cons:
            exprs = c.exprs
            if not exprs and c.types and c.types[0].target is not None:
                exprs = c.types[0].target.exprs
            for e in exprs:
                try:
                    v, shown = self.eval_shown(e, ctx)
                    if v is True:
                        details.append(shown)
                    elif v is False:
                        status = "violated"; details.append(shown)
                    else:
                        status = "unknown" if status == "met" else status
                        details.append(f"{self._src(e)} is not a true/false condition")
                except _Unknown as u:
                    if status == "met":
                        status = "unknown"
                    details.append(f"{self._src(e)}: {u}")
                except UnitProblem as up:
                    status = "violated" if status != "violated" else status
                    details.append(f"{self._src(e)}: {up}")
                except (RecursionError, TypeError, ValueError, ZeroDivisionError, OverflowError, AttributeError) as ex:
                    if status == "met":
                        status = "unknown"
                    details.append(f"{self._src(e)}: cannot be evaluated ({type(ex).__name__})")
        text = "; ".join(details)
        self.results.append(ReqResult(req, part, status, text, "; ".join(self._src(e) for c in cons for e in c.exprs)))
        target = sat if sat is not None else req
        label = f"{req.short + ' ' if req.short else ''}{req.name or ''}".strip()
        if status == "violated":
            self.diag("warning", f"requirement {label} is not met" + (f" by {part.name}" if part is not None else "") + f": {text}", target, "requirement", target.file)
        elif status == "unknown" and part is not None:
            self.diag("info", f"requirement {label} cannot be checked yet: {text}", target, "requirement", target.file)

    def _src(self, e: Expr) -> str:
        for f, t in self.texts.items():
            pass
        return self._expr_text(e)

    def _expr_text(self, e: Expr) -> str:
        if e.op == "num": return _num(e.value)
        if e.op == "str": return f'"{e.value}"'
        if e.op == "bool": return str(e.value).lower()
        if e.op == "ref": return e.value.text()
        if e.op == "unit": return f"{self._expr_text(e.args[0])} [{e.unit}]"
        if e.op == "un": return f"{e.value} {self._expr_text(e.args[0])}" if e.value == "not" else f"{e.value}{self._expr_text(e.args[0])}"
        if e.op == "bin": return f"{self._expr_text(e.args[0])} {e.value} {self._expr_text(e.args[1])}"
        if e.op == "call": return f"{self._expr_text(e.args[0])}({', '.join(self._expr_text(a) for a in e.args[1:])})"
        if e.op == "dot": return f"{self._expr_text(e.args[0])}.{e.value}"
        if e.op == "seq": return "(" + ", ".join(self._expr_text(a) for a in e.args) + ")"
        if e.op == "if": return f"if {self._expr_text(e.args[0])} ? {self._expr_text(e.args[1])} else {self._expr_text(e.args[2])}"
        return "..."

    def eval_shown(self, e: Expr, ctx: "_Ctx"):
        """Evaluate a condition and show its operands with their values: 'v.mass = 1400 kg <= massLimit = 1500 kg'."""
        if e.op == "bin" and e.value in ("<", "<=", ">", ">=", "==", "!="):
            a = self.eval(e.args[0], ctx); b = self.eval(e.args[1], ctx)
            v = _cmp(e.value, a, b)
            unit = _disp_unit(e.args[0]) or _disp_unit(e.args[1])
            def show(x, ex):
                s = self._expr_text(ex)
                val = x.fmt(unit) if isinstance(x, QV) else _num(x) if isinstance(x, (int, float)) else str(x)
                return s if s == val or ex.op in ("num", "unit") else f"{s} = {val}"
            return v, f"{show(a, e.args[0])} {e.value} {show(b, e.args[1])}"
        if e.op == "bin" and e.value in ("and", "or", "implies"):
            a, sa = self.eval_shown(e.args[0], ctx)
            b, sb = self.eval_shown(e.args[1], ctx)
            v = (a and b) if e.value == "and" else (a or b) if e.value == "or" else ((not a) or b)
            return v, f"({sa}) {e.value} ({sb})"
        return self.eval(e, ctx), self._expr_text(e)

    def feature_value(self, inst: Node, name: str, ctx: "_Ctx", _seen=None):
        """The value of feature `name` on `inst`: the nearest redefinition with a value wins."""
        _seen = _seen or set()
        if id(inst) in _seen:
            raise _Unknown(f"'{name}' has no value")
        _seen.add(id(inst))
        for c in inst.children:
            if c.name == name and c.kind not in ("doc", "comment"):
                if id(c) in ctx.bind:
                    return ("inst", ctx.bind[id(c)])
                if c.value is not None:
                    return ("val", self.eval(c.value, ctx.at(inst)))
                if c.kind in ("part", "item", "port", "occurrence", "action", "state", "requirement") or (c.kind == "feature" and self.kind_of(c) != "attribute"):
                    return ("inst", c)
                if c.kind == "attribute" and not c.value:
                    # no value here: look further up before giving up
                    break
        for g in self.general_types(inst):
            try:
                return self.feature_value(g, name, ctx, _seen)
            except _Unknown:
                continue
        raise _Unknown(f"{inst.name or 'the subject'} has no value for '{name}'")

    def eval(self, e: Expr, ctx: "_Ctx"):
        op = e.op
        if op == "num":
            return e.value
        if op == "str" or op == "bool":
            return e.value
        if op == "null":
            raise _Unknown("no value")
        if op == "unit":
            inner = self.eval(e.args[0], ctx)
            f, d = _unit(e.unit)
            u = re.sub(r"\b(SI|ISQ)::", "", e.unit.strip())
            off = _TEMP_OFFSET.get(u, 0.0)
            if isinstance(inner, QV):
                return QV(inner.v * f, tuple(a + b for a, b in zip(inner.d or (0,) * 6, d)))
            return QV(float(inner) * f + off, d)
        if op == "un":
            a = self.eval(e.args[0], ctx)
            if e.value == "not":
                return not a
            if e.value == "-":
                return QV(-a.v, a.d) if isinstance(a, QV) else -a
            return a
        if op == "bin":
            if e.value in ("and", "or", "implies", "xor"):
                a = self.eval(e.args[0], ctx)
                if e.value == "and" and a is False: return False
                if e.value == "or" and a is True: return True
                if e.value == "implies" and a is False: return True
                b = self.eval(e.args[1], ctx)
                return {"and": a and b, "or": a or b, "implies": (not a) or b, "xor": bool(a) != bool(b)}[e.value]
            a = self.eval(e.args[0], ctx); b = self.eval(e.args[1], ctx)
            if e.value in ("<", "<=", ">", ">=", "==", "!="):
                return _cmp(e.value, a, b)
            return _arith(e.value, a, b)
        if op == "if":
            return self.eval(e.args[1], ctx) if self.eval(e.args[0], ctx) else self.eval(e.args[2], ctx)
        if op == "seq":
            return [self.eval(a, ctx) for a in e.args]
        if op == "ref":
            return self._eval_ref(e.value, ctx)
        if op == "dot":
            base = self.eval(e.args[0], ctx)
            if isinstance(base, _Inst):
                k, v = self.feature_value(base.node, e.value, ctx)
                return _Inst(v) if k == "inst" else v
            raise _Unknown(f"'.{e.value}' on a value")
        if op == "call":
            fn = e.args[0]
            args = [self.eval(a, ctx) for a in e.args[1:]]
            name = fn.value.parts[-1] if fn.op == "ref" else None
            if name in _FUNCS:
                try:
                    return _FUNCS[name](*args)
                except (TypeError, ValueError, IndexError, AttributeError) as ex:
                    raise _Unknown(f"cannot evaluate {name}(): {ex}")
            t = fn.value.target if fn.op == "ref" else None
            if t is not None and t.kind == "calc":
                return self._call_calc(t, args, ctx)
            raise _Unknown(f"cannot evaluate {name or 'this call'}()")
        raise _Unknown("cannot evaluate this expression")

    def _call_calc(self, calc: Node, args, ctx):
        params = [c for c in calc.children if c.direction == "in"]
        ret = next((c for c in calc.children if c.role == "return"), None)
        bind = dict(ctx.bind)
        local = {}
        for p, a in zip(params, args):
            local[p.name] = a
        sub = _Ctx(self, inst=calc, scope=calc, bind=bind, local=local)
        if ret is not None and ret.value is not None:
            return self.eval(ret.value, sub)
        if calc.exprs:
            return self.eval(calc.exprs[-1], sub)
        raise _Unknown(f"calc {calc.name} has no result expression")

    def _eval_ref(self, r: Ref, ctx: "_Ctx"):
        parts = r.parts
        first = parts[0]
        cur = None
        if first == "pi" and len(parts) == 1 and (r.target is None or r.target.refs.get("stub") or _islib(r.target)):
            return math.pi
        if first in ctx.local:
            cur = ctx.local[first]
        else:
            # the instance in context (a requirement, a part), then the lexical scope
            try:
                k, v = self.feature_value(ctx.inst, first, ctx) if ctx.inst is not None else (None, None)
                if k is None:
                    raise _Unknown("")
                cur = _Inst(v) if k == "inst" else v
            except _Unknown:
                t = r.target if len(parts) == 1 else self.seg_targets.get(id(r), [None])[0]
                if t is None:
                    t = self.lookup(first, ctx.scope)
                if t is None:
                    raise _Unknown(f"'{first}' is not declared")
                if id(t) in ctx.bind:
                    cur = _Inst(ctx.bind[id(t)])
                elif t.value is not None:
                    cur = self.eval(t.value, ctx.at(t.parent))
                elif t.role == "subject":
                    raise _Unknown(f"the subject '{first}' is not bound: add 'satisfy {ctx.inst.name} by <part>;'")
                else:
                    cur = _Inst(t)
        for p in parts[1:]:
            if not isinstance(cur, _Inst):
                raise _Unknown(f"'{p}' on a value")
            k, v = self.feature_value(cur.node, p, ctx)
            cur = _Inst(v) if k == "inst" else v
        if isinstance(cur, _Inst):
            n = cur.node
            if n.value is not None:
                return self.eval(n.value, ctx.at(n.parent))
        return cur

    # -- outputs ----------------------------------------------------------------------------------------------------

    def value_text(self, n: Node, unit: str | None = None) -> str | None:
        v = self.values.get(id(n))
        if v is None:
            return None
        if isinstance(v, QV):
            return v.fmt(unit or (n.value.unit if n.value is not None and n.value.op == "unit" else None))
        return _num(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v).lower() if isinstance(v, bool) else str(v)

    def summary(self) -> dict:
        c = {"error": 0, "warning": 0, "info": 0}
        for d in self.diags:
            c[d["severity"]] = c.get(d["severity"], 0) + 1
        st = {"met": 0, "violated": 0, "unknown": 0}
        for r in self.results:
            st[r.status] += 1
        return {"diagnostics": c, "requirements": st, "elements": sum(1 for r in self.roots.values() for n in r.walk() if n.name)}

class _Unknown(Exception):
    pass

class _Inst:
    __slots__ = ("node",)
    def __init__(self, node):
        self.node = node
    def __repr__(self):
        return f"<inst {self.node.name}>"

class _Ctx:
    def __init__(self, ws, inst=None, scope=None, bind=None, local=None):
        self.ws, self.inst, self.scope = ws, inst, scope
        self.bind = bind or {}
        self.local = local or {}
    def at(self, node):
        return _Ctx(self.ws, inst=node, scope=node, bind=self.bind, local=self.local)

def _disp_unit(e: Expr):
    if e.op == "unit":
        return re.sub(r"\b(SI|ISQ)::", "", e.unit.strip())
    for a in e.args:
        if isinstance(a, Expr):
            u = _disp_unit(a)
            if u:
                return u
    return None

def _as_qv(x):
    if isinstance(x, QV):
        return x
    if isinstance(x, bool):
        raise _Unknown("a true/false value in arithmetic")
    if isinstance(x, (int, float)):
        return QV(float(x), None)
    if isinstance(x, _Inst):
        raise _Unknown(f"'{x.node.name}' has no value")
    raise _Unknown(f"{x!r} is not a number")

def _cmp(op, a, b):
    if isinstance(a, (str, bool)) or isinstance(b, (str, bool)):
        return {"==": a == b, "!=": a != b}.get(op, None)
    a, b = _as_qv(a), _as_qv(b)
    if not _same_dim(a.d, b.d) and not (a.v == 0 or b.v == 0):
        raise UnitProblem(f"cannot compare {_si_name(a.d) if a.d else 'a plain number'} with {_si_name(b.d) if b.d else 'a plain number'}")
    x, y = a.v, b.v
    eps = 1e-9 * max(abs(x), abs(y), 1e-30)
    return {"<": x < y - eps, "<=": x <= y + eps, ">": x > y + eps, ">=": x >= y - eps, "==": abs(x - y) <= eps, "!=": abs(x - y) > eps}[op]

def _arith(op, a, b):
    a, b = _as_qv(a), _as_qv(b)
    da, db = a.d, b.d
    if op in ("+", "-"):
        if not _same_dim(da, db) and not (a.v == 0 or b.v == 0):
            raise UnitProblem(f"cannot {'add' if op == '+' else 'subtract'} {_si_name(da) if da else 'a plain number'} and {_si_name(db) if db else 'a plain number'}")
        return QV(a.v + b.v if op == "+" else a.v - b.v, da or db)
    if op == "*":
        d = None if da is None and db is None else tuple(x + y for x, y in zip(da or (0,) * 6, db or (0,) * 6))
        return QV(a.v * b.v, d)
    if op == "/":
        if b.v == 0:
            raise _Unknown("division by zero")
        d = None if da is None and db is None else tuple(x - y for x, y in zip(da or (0,) * 6, db or (0,) * 6))
        return QV(a.v / b.v, d)
    if op == "%":
        return QV(a.v % b.v, da)
    if op == "^":
        if db is not None and any(db[:5]):
            raise UnitProblem("an exponent must be a plain number")
        return QV(a.v ** b.v, None if da is None else tuple(x * b.v for x in da))
    raise _Unknown(f"operator {op}")

def _fn1(f, keep_dim=True):
    def g(x):
        q = _as_qv(x)
        return QV(f(q.v), q.d if keep_dim else None)
    return g

def _sqrt(x):
    q = _as_qv(x)
    return QV(math.sqrt(q.v), None if q.d is None else tuple(d / 2 for d in q.d))

def _minmax(f):
    def g(*xs):
        if len(xs) == 1 and isinstance(xs[0], list):
            xs = xs[0]
        qs = [_as_qv(x) for x in xs]
        best = f(qs, key=lambda q: q.v)
        return best
    return g

_FUNCS = {"sqrt": _sqrt, "abs": _fn1(abs), "min": _minmax(min), "max": _minmax(max), "sin": _fn1(math.sin, False), "cos": _fn1(math.cos, False),
          "tan": _fn1(math.tan, False), "exp": _fn1(math.exp, False), "ln": _fn1(math.log, False), "log": _fn1(math.log10, False),
          "floor": _fn1(math.floor), "ceil": _fn1(math.ceil), "round": _fn1(round), "pi": lambda: math.pi,
          "sum": lambda xs: QV(sum(_as_qv(x).v for x in xs), _as_qv(xs[0]).d if xs else None), "size": lambda xs: len(xs)}

def analyse(files: dict[str, str]) -> Workspace:
    return Workspace(files)
