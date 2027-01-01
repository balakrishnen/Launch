"""Build sethread/data/modelica_catalog.json from OpenModelica's package registry.

    git clone --depth 1 https://github.com/OpenModelica/OMPackageManager /tmp/ompm
    python scripts/build_modelica_catalog.py /tmp/ompm

repos.json says where each library lives; rawdata.json says, for every tag and branch, the commit, the path of the
library inside the repository, its version and the libraries it uses. Launch installs from those pinned commits, so
an install is reproducible. Descriptions and domains are Launch's own.
"""
import json, os, re, sys

DESC = {
    "ADGenKinetics": "Biochemical reaction kinetics", "ADMSL": "Algorithmic differentiation of MSL models", "AES": "Automation of energy systems (Politecnico di Milano)",
    "AdvancedNoise": "Noise and stochastic signals", "AixLib": "Building energy systems (RWTH Aachen)", "AlgebraTestSuite": "Algebraic solver tests",
    "Annex60": "Building and district energy (IEA Annex 60, predecessor of IBPSA)", "ApproxSpline": "Spline approximation", "ATplus": "Building simulation and control",
    "Arduino": "Arduino boards simulated in Modelica", "BLDC": "Brushless DC motor drives", "BidiDCDC": "Bidirectional DC/DC converters", "BikeTrailer": "Bicycle trailer dynamics example",
    "BioChem": "Biochemical systems", "Bodylight": "Human physiology (Bodylight)", "BondGraph": "Energy-based modeling with bond graphs", "BondLib": "Bond graph modeling",
    "BoundaryInitBlocks": "Boundary condition initialisation blocks", "BuildSysPro": "Building and district energy (EDF)", "BuildingControlLib": "Building automation and control",
    "BuildingSystems": "Building performance", "Buildings": "HVAC and building energy systems (LBNL)", "BusinessSimulation": "Business and economic system dynamics",
    "CRML": "Common Requirement Modeling Language", "ChaoticCircuits": "Chaotic electronic circuits", "Chemical": "Chemical processes and electrochemistry",
    "ClaRa": "Power plant and steam cycle simulation", "ComplexLib": "AC circuit analysis with complex numbers", "Compliance": "Modelica language compliance test suite",
    "ConPNlib": "Continuous Petri nets", "Credibility": "Simulation credibility and model validation", "CryogenicHeatExchange": "Cryogenic heat exchangers",
    "DCDC": "DC/DC converters", "DESLib": "Discrete-event systems", "DataFiles": "Reading data files", "DataReconciliationLibraries": "Data reconciliation test models",
    "DeployStructLib": "Deployable mechanisms", "Design": "Design calculations (Dymola library port)", "DisHeatLib": "District heating networks", "DriveControl": "Electric drive control",
    "DrivingCycles": "Vehicle driving cycles", "DroneLibrary": "Drone (multirotor) simulation", "DymolaCommands": "Dymola scripting commands", "Dynawo": "Power system dynamics (RTE)",
    "EHPTexamples": "Electric and hybrid powertrain examples", "EHPTlib": "Electric and hybrid powertrains", "EMOTH": "Electric mobility", "ESL": "Energy system library",
    "ElectricBraking": "Electric braking", "ElectricalEnergyStorage": "Battery and energy storage systems", "ElectroMechanicalDrives": "Electromechanical drives and actuators",
    "ExtendedPetriNets": "Discrete-event modeling with extended Petri nets", "ExternData": "Read CSV, INI, JSON, MAT, XLSX and XML data files", "ExternalLibrary": "Call C++ and Python from Modelica",
    "ExternalMedia": "External fluid property engines (CoolProp, FluidProp)", "ExternalMemoryLib": "External memory for simulations", "FCSys": "Fuel cell systems",
    "FMITest": "FMU integration testing", "FailureModes": "Failure-mode simulation", "FastBuildings": "Reduced-order building models", "FaultTriggering": "Fault injection into models",
    "FeedDriveLibrary": "Machine tool feed drives", "Flight": "Flight dynamics", "FluxTubesExtension": "Magnetic flux tube extensions", "FosterCauer": "Foster and Cauer thermal networks",
    "FractionalOrder": "Fractional-order systems", "FreeFluidsModelica": "Fluid properties and chemical engineering", "FuelCellLib": "Fuel cells", "FuzzyControl": "Fuzzy logic control",
    "GNU_ScientificLibrary": "GNU Scientific Library functions", "Greenhouses": "Greenhouse climate simulation", "HanserModelica": "Educational models (Hanser book)",
    "HelmholtzMedia": "Thermodynamic fluid properties from Helmholtz equations of state", "IBPSA": "Building and district energy core (IBPSA Project 1)", "IDEAS": "Building thermal and electrical systems (KU Leuven)",
    "Icons": "Component icons", "IdealizedContact": "Mechanical contact", "IndustrialControlSystems": "Industrial automation and control", "KeyWordIO": "Parameter file reading",
    "LibRAS": "Recirculating aquaculture systems", "LinearMPC": "Model predictive control", "MEV": "Electric vehicle models", "MMChvdcLibrary": "Modular multilevel converter HVDC",
    "MVEM": "Mean value combustion engine models", "MagLev": "Magnetic levitation", "ManualTracking": "Manual tracking and human operator models", "MessagePack": "MessagePack serialization",
    "MicroPythonMCU": "MicroPython microcontrollers", "ModPowerSystems": "Electrical power systems", "ModelManagement": "Model management commands",
    "Modelica": "Modelica Standard Library: mechanics, electrical, thermal, fluid, blocks", "ModelicaADS": "TwinCAT ADS communication", "ModelicaAdditions": "Legacy MSL additions",
    "ModelicaByExample": "Models from the Modelica by Example book", "ModelicaDEVS": "Discrete-event system specification", "ModelicaDFR": "Dual fluid molten-salt reactors",
    "ModelicaTableAdditions": "Data interpolation and tables", "ModelicaTutorial": "Modelica tutorials", "Modelica_DeviceDrivers": "Hardware I/O: serial, UDP, CAN, shared memory, joystick, real-time sync",
    "Modelica_LinearSystems2": "Linear systems and control design", "Modelica_Noise": "Noise generation", "Modelica_Requirements": "Requirements as models, checked during simulation",
    "Modelica_StateGraph2": "State machines", "Modelica_Synchronous": "Synchronous (sampled) controls", "MultiPhaseMixtureMedia": "Multiphase fluid mixtures",
    "NcDataReader2": "netCDF data reading", "NeuralNetwork": "Neural networks", "OMLET": "OpenModelica library example tests", "ObjectStab": "Electrical power system stability",
    "OpAmps": "Operational amplifier circuits", "OpenBLDC": "Brushless DC motor control", "OpenFDM": "Flight dynamics", "OpenHPL": "Hydropower systems", "OpenHydraulics": "Hydraulic systems",
    "OpenIMDML": "Integrated multidisciplinary modeling", "OpenIPSL": "Power grid dynamics", "OpenIWPI": "Industrial waste heat and process integration",
    "OpenModelica_Microgrids": "Microgrids", "OpenRESV": "Renewable energy systems", "OpenSCALING": "Scalable test models", "Optimisers": "Optimisation",
    "PDELib": "Partial differential equations", "PLL": "Phase-locked loops", "PNlib": "Petri nets", "PVlib": "Photovoltaic systems", "PWM3Phase": "Three-phase PWM inverters",
    "Parallel_manipulators": "Parallel robots (delta, Stewart)", "Pharmacolibrary": "Pharmacological modeling", "PhotoVoltaics": "Solar photovoltaic systems", "Physiolibrary": "Human physiology",
    "Physiomodel": "Physiological systems", "PlanarMechanics": "2D multibody mechanics", "PowerGrids": "Electrical grids", "PowerSysPro": "Power systems (EDF)", "PowerSystems": "Electrical power networks",
    "PraxisSimulationstechnik": "Simulation examples (textbook)", "PropulsionSystem": "Propulsion systems", "QCalc": "Physical quantities and units", "QSSFluidFlow": "Quasi-steady fluid flow",
    "RealTimeCoordinationLibrary": "Real-time system coordination", "RotorAeroLib": "Rotor aerodynamics", "SDF": "Scientific data format (HDF5) tables", "SMArtInt": "AI and neural networks in physical models",
    "SMPS": "Switched-mode power supplies", "SOFCPoliMi": "Solid oxide fuel cells", "ScalableTestGrids": "Scalable power grid test models", "ScalableTestSuite": "Simulation performance test models",
    "Servomechanisms": "Servo systems", "SiemensPower": "Power plant components (Siemens)", "SolarTherm": "Concentrated solar thermal energy", "Soltermica": "Solar thermal systems",
    "Spot": "Electric power systems", "SystemDynamics": "System dynamics (stocks and flows)", "TAeZoSysPro": "Building thermal zones (EDF)", "TILMedia": "Thermophysical properties (TLK, free edition)",
    "TILMedia_AddOn_Tests": "TILMedia tests", "TRANSFORM": "Thermal-hydraulic multiphysics (ORNL)", "ThermalSeparation": "Thermal separation processes", "ThermoPower": "Thermal power generation",
    "ThermoSysPro": "Thermal and hydraulic power systems (EDF)", "Thermocycle": "Thermodynamic cycles (ORC, heat pumps)", "ThermofluidStream": "Thermofluid systems with stream-based robust solvers (DLR)",
    "TransiEnt": "Integrated energy systems (TU Hamburg)", "Tutorials": "Tutorials", "URDFModelica": "Robots from URDF descriptions", "UserInteraction": "Interactive inputs and outputs during simulation",
    "VVDRlib": "Requirements modeling and V&V", "VehicleInterfaces": "Vehicle system architectures (standard interfaces)", "WasteWater": "Wastewater treatment", "WaterHub": "Household water systems",
    "Wavelet": "Wavelet analysis", "WindPowerPlants": "Wind energy systems", "XogenyTest": "Modelica testing framework", "dhcSim": "District heating and cooling", "iPSL": "Power system dynamics (iTesla)",
}

DOMAINS = [
    ("V&V and testing", r"requirement|credib|fault|failure|verif|test|complian|fmu"),
    ("Data and hardware I/O", r"hardware|i/o|twincat|data|serial|arduino|microcontroller|memory|messagepack|netcdf|parameter file|call c\+\+|external|commands|interactive"),
    ("Buildings and HVAC", r"building|hvac|district|greenhouse|household|thermal zone|annex|aquaculture"),
    ("Thermal and fluid", r"fluid|thermo|thermal|steam|heat|hydraul|cryogen|separation|media|power plant|reactor|fuel cell|solar thermal|hydropower|wastewater|pneum"),
    ("Electrical and power", r"electri|circuit|power|grid|battery|pwm|converter|photovolt|solar|wind|hvdc|pll|amplifier|microgrid|flux|renewable|energy"),
    ("Mechanical and robotics", r"mechan|multibody|robot|manipul|contact|drive|servo|actuator|levitation|trailer|machine tool|rotor"),
    ("Vehicles and aerospace", r"vehicle|flight|drone|powertrain|engine|mobility|propulsion|driving"),
    ("Controls and math", r"control|linear|noise|spline|fuzzy|neural|ai |optimi|differential|wavelet|state machine|synchronous|algorithm|fractional|scientific|predictive|quantities|stochastic"),
    ("Bio, chemistry and medicine", r"bio|physiolog|pharma|chemi|kinetic"),
    ("Business and discrete-event", r"business|economic|petri|discrete|system dynamics|coordination"),
]

def domain(name, desc):
    d = (desc or "").lower()
    if name == "Modelica": return "Standard library"
    for dom, rx in DOMAINS:
        if re.search(rx, d): return dom
    return "Other"

def vkey(v):
    m = re.match(r"v?(\d+)(?:\.(\d+))?(?:\.(\d+))?", v or "")
    return tuple(int(x or 0) for x in m.groups()) if m else (0, 0, 0)

def main(src):
    repos = json.load(open(os.path.join(src, "repos.json")))
    raw = json.load(open(os.path.join(src, "rawdata.json")))
    out = {}
    for key, r in repos.items():
        if key not in raw: continue
        url = f"https://github.com/{r['github']}" if r.get("github") else r.get("git")
        if not url: continue
        branches = set((r.get("branches") or {}).keys())
        for ref, info in raw[key].get("refs", {}).items():
            for lib, L in (info.get("libs") or {}).items():
                if key == "Modelica" and lib not in ("Modelica", "ModelicaServices", "Complex"):
                    continue
                e = out.setdefault(lib, {"name": lib, "repo": url, "description": DESC.get(lib) or DESC.get(key, ""),
                                          "support": r.get("support"), "releases": []})
                e["description"] = e["description"] or DESC.get(key, "")
                e["releases"].append({"ref": ref, "sha": info["sha"], "version": L.get("version", ref), "path": L.get("path", lib),
                                      "uses": L.get("uses") or {}, "branch": ref in branches or ref in ("master", "main", "trunk")})
    for e in out.values():
        e["domain"] = domain(e["name"], e["description"])
        rel = e["releases"]
        rel.sort(key=lambda x: (not x["branch"], vkey(x["version"]), x["version"]), reverse=True)
        # Modelica's own refs: keep the OpenModelica maintenance line (the Modelica Association line is ModelicaServices only)
        if e["name"] in ("Modelica", "ModelicaServices", "Complex"):
            rel[:] = [x for x in rel if "maint.om" in x["version"] and vkey(x["version"]) >= (3, 2, 3)]
        e["latest"] = next((x["version"] for x in rel if not x["branch"] and "beta" not in x["version"] and "-" not in x["version"]), rel[0]["version"] if rel else None)
    dst = os.path.join(os.path.dirname(__file__), "..", "sethread", "data", "modelica_catalog.json")
    json.dump({"source": "github.com/OpenModelica/OMPackageManager (repos.json, rawdata.json)", "libraries": dict(sorted(out.items(), key=lambda kv: kv[0].lower()))},
              open(dst, "w"), indent=1)
    print(len(out), "libraries ->", os.path.normpath(dst))

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/ompm/OMPackageManager")
