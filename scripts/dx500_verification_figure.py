import json, glob, numpy as np, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
B = "/home/claude/launch/examples/actuator-dyno/.sethread/modelica/"
def csv(mm, key):
    f = [x for x in glob.glob(B + mm + "/*_res.csv") if key in x.split("/")[-1]][0]
    return np.genfromtxt(f, delimiter=",", names=True, deletechars="")
plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False, "axes.titleweight": "bold", "axes.titlesize": 10})
INK, GREY, BLUE, ORANGE, GREEN, RED = "#1f2937", "#9ca3af", "#2f6fdb", "#e8743b", "#1d9a52", "#c0392b"
fig, ax = plt.subplots(2, 3, figsize=(15, 8.4))
# 1 R-05
r3c = json.load(open(B + "MM-03C/result.json")); r3 = json.load(open(B + "MM-03/result.json"))
lab, val, col = [], [], []
for k, lbl in [("catalog values", "as built,\ncatalog"), ("H1: couplings at catalog, gearbox 32.2 kNm/rad", "as built,\nH1"), ("H2: couplings at 60 % (FD-01), gearbox 53.3 kNm/rad", "as built,\nH2")]:
    lab.append(lbl); val.append(r3c["cases"][k]["metrics"]["f_tors_hz"]); col.append(GREY)
for k, lbl in [("H2 calibration (gearbox 53.3 kNm/rad)", "revised,\nH2"), ("H1 calibration (gearbox 32.2 kNm/rad)", "revised,\nH1"), ("H1, bellows 20 % softer than quoted", "H1, bellows\n-20 %"), ("H1, 800 Nm bellows with double hub inertia", "H1, 800 Nm\nbellows"), ("H2, steel adapter kept", "H2, steel\nadapter")]:
    lab.append(lbl); val.append(r3["cases"][k]["metrics"]["f_tors_hz"]); col.append(BLUE)
a = ax[0, 0]; bars = a.bar(range(len(val)), val, color=col, width=0.7)
a.axhline(400, color=RED, lw=1.2, ls="--"); a.text(7.4, 408, "R-05: 400 Hz", color=RED, ha="right", va="bottom", fontsize=8)
a.axhline(352, color=GREY, lw=0.8, ls=":"); a.text(-0.4, 300, "RUN-05 measured 352 Hz", color="#6b7280", fontsize=7, va="top", rotation=90)
for i, v in enumerate(val): a.text(i, v + 6, f"{v:.0f}", ha="center", fontsize=8, color=INK)
a.set_xticks(range(len(val))); a.set_xticklabels(lab, fontsize=6.5, rotation=30, ha="right"); a.set_ylabel("first stand torsional mode, Hz"); a.set_ylim(0, 640)
a.set_title("R-05 shaft-line mode: as built vs revised (MM-03C, MM-03)")
# 2 R-01
d = csv("MM-04", "7581ff"); e = csv("MM-04", "22acbe")
a = ax[0, 1]; a.plot(d["time"], d["tau_ttx"], color=BLUE, lw=1, label="flange torque, revised (660 Nm load machine)")
a2 = a.twinx(); a2.plot(d["time"], d["load_util_pct"], color=GREEN, lw=0.9, label="load torque demand, % of rating (660 Nm)")
a2.plot(e["time"], e["load_util_pct"], color=ORANGE, lw=0.9, label="same test, today's 600 Nm machine")
a2.axhline(100, color=RED, lw=0.9, ls="--"); a2.set_ylim(0, 160); a2.set_ylabel("% of load machine peak"); a2.spines["top"].set_visible(False)
a.set_ylim(-800, 800); a.set_xlim(0.3, 2.7); a.set_xlabel("time, s"); a.set_ylabel("torque flange, Nm")
a.set_title("R-01: 400 Nm continuous, 600 Nm × 100 ms each way (MM-04)")
h1, l1 = a.get_legend_handles_labels(); h2, l2 = a2.get_legend_handles_labels(); a.legend(h1 + h2, l1 + l2, fontsize=6.8, loc="lower left", frameon=True, framealpha=0.9, edgecolor="none")
# 3 R-02
d = csv("MM-04", "d9a4d2"); m = (d["time"] > 0.55) & (d["time"] < 1.0)
a = ax[0, 2]; a.plot(d["time"][m], d["w_dut"][m], color=BLUE, lw=1)
a.axhspan(40 * (1 - 0.0025), 40 * (1 + 0.0025), color=GREEN, alpha=0.12, label="±0.25 % (0.5 % peak-to-peak, R-02)")
a.set_ylim(39.85, 40.15); a.set_xlabel("time, s"); a.set_ylabel("DUT flange speed, rad/s")
a.set_title("R-02: 40 rad/s with RA-L torque ripple: 0.05 % p-p")
a.legend(fontsize=7.5, frameon=False, loc="lower right")
# 4 R-14 / R-15
a = ax[1, 0]
for key, c, lbl in [("4f4fa7", BLUE, "e-stop, DUT drive also brakes: 39 ms"), ("fc41da", ORANGE, "e-stop, DUT switched off: 94 ms (RA-L rotor rings out)")]:
    d = csv("MM-04", key); m = (d["time"] > 0.7) & (d["time"] < 1.0); a.plot((d["time"][m] - 0.8) * 1000, d["w_abs"][m], color=c, lw=1.1, label=lbl)
a.axvline(300, color=RED, lw=1, ls="--"); a.text(295, 3, "R-14: 300 ms", color=RED, ha="right", fontsize=8)
a.set_xlabel("ms after e-stop"); a.set_ylabel("DUT flange speed, rad/s"); a.set_xlim(-50, 320); a.set_ylim(-1, 46)
d = csv("MM-04", "61bfb9"); ins = a.inset_axes([0.42, 0.3, 0.5, 0.38]); m = (d["time"] > 0.78) & (d["time"] < 0.9)
ins.plot((d["time"][m] - 0.8) * 1000, np.abs(d["tau_ttx"][m]), color=INK, lw=0.9); ins.axhline(1000, color=RED, lw=0.8, ls="--")
ins.set_title("R-15 jam: torque flange peaks 518 Nm\n(limit 1000 Nm, clutch slips at 300)", fontsize=7); ins.tick_params(labelsize=6.5); ins.set_ylim(0, 1100); ins.set_xlabel("ms after seizure", fontsize=6.5)
a.set_title("R-14 e-stop (category 1) and R-15 jam (MM-04)"); a.legend(fontsize=7, frameon=False, loc="upper left")
# 5 R-16
a = ax[1, 1]
for key, c, lbl in [("nominal", BLUE, "650 V nominal: 37 s"), ("worst", ORANGE, "750 V, C +20 %, R +5 %: 49 s"), ("option", GREEN, "560 Ω option: 4.4 s")]:
    d = csv("MM-05", key); a.plot(d["time"] - 1, d["v_bus"], color=c, lw=1.2, label=lbl)
a.axhline(60, color=RED, lw=1, ls="--"); a.axvline(60, color=RED, lw=1, ls=":"); a.text(61, 400, "R-16: 60 s", color=RED, fontsize=8)
a.set_xlim(-2, 75); a.set_xlabel("s after isolation"); a.set_ylabel("DC link voltage, V"); a.set_title("R-16 lockout discharge, 4.7 kΩ bleeder (MM-05)"); a.legend(fontsize=7.5, frameon=False)
# 6 R-23
a = ax[1, 2]
for key, c, lbl in [("push_10_kN_7ad499", BLUE, "push 10 kN"), ("pull_10_kN_edf0ab", ORANGE, "pull 10 kN (shown as magnitude)")]:
    d = csv("MM-06", key); a.plot(d["time"], np.abs(d["f_cell"]) / 1000, color=c, lw=1, label=lbl)
d = csv("MM-06", "push_10_kN_7ad499"); a2 = a.twinx(); a2.plot(d["time"], d["v_rod"] * 1000, color=GREY, lw=0.8, ls="--", label="LA-L rod speed"); a2.set_ylabel("rod speed, mm/s", color="#6b7280"); a2.set_ylim(-600, 600); a2.spines["top"].set_visible(False)
a.set_ylim(9.5, 10.5); a.set_xlim(0.2, 1.35); a.set_xlabel("time, s"); a.set_ylabel("load cell force, kN")
a.text(0.6, 9.56, "constant speed: within ±2.3 N\nmotion changes: 220-330 N transients", fontsize=7.5, color=INK, ha="center")
a.set_title("R-23 linear module at 250 mm/s (MM-06)"); a.legend(fontsize=7.5, frameon=False, loc="upper right")
fig.suptitle("DX-500 actuator test stand: Modelica verification (OpenModelica 1.27.2, MSL 4.0.0), revised design", fontsize=12, fontweight="bold", x=0.01, ha="left")
fig.tight_layout(rect=(0, 0, 1, 0.96))
fig.savefig("/tmp/fig/dx500_modelica_verification.png", dpi=150)
print("ok")
