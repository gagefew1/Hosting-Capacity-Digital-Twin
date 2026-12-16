import sys, os, pathlib
_H = pathlib.Path(__file__).resolve().parent
for _p in [_H] + list(_H.parents):
    if (_p / "project_paths.py").exists(): sys.path.insert(0, str(_p)); break
from project_paths import find as _find
def find(n): return _find(n, __file__)
os.chdir(_H)
import pandas as pd, numpy as np, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
cases = ["NoFlex", "Persistence", "ML", "Perfect"]; col = ["#6b7280", "#7c3aed", "#2563eb", "#059669"]
fig, ax = plt.subplots(1, 2, figsize=(12, 4.2), sharey=True)
for a, pen in zip(ax, (60, 80)):
    w = 0.2
    VS = [v for v in (105, 104, 103) if os.path.exists(f"twin_year_pen{pen}_V{v}.csv")]
    for j, v in enumerate(VS):
        R = pd.read_csv(f"twin_year_pen{pen}_V{v}.csv"); y = R.assign(o=R.overV_h > 0).groupby("case").o.mean().reindex(cases) * 100
        for i, c in enumerate(cases): a.bar(j + (i - 1.5) * w, y[c], w * 0.95, color=col[i], label=c if j == 0 else None)
    lab = {105: "Source 1.05 pu\n(benchmark setting)", 104: "Source 1.04 pu\n(UK 433 V setting)", 103: "Source 1.03 pu"}
    a.set_xticks(range(len(VS))); a.set_xticklabels([lab[v] for v in VS]); a.set_title(f"{pen}% of homes with 4 kWp PV")
    a.set_ylabel("Days with any bus above 253 V (%)")
ax[0].legend(frameon=False, fontsize=8); fig.tight_layout(); fig.savefig("fig_twin_overvoltage_days.png", dpi=170)
if os.path.exists("twin_year_pen60_V105.csv"):
  R = pd.read_csv("twin_year_pen60_V105.csv"); days = ["2024-06-02", "2024-07-25", "2024-05-29", "2024-05-20", "2025-01-15"]
  R[R.day.isin(days)][["day", "case", "revflow_h", "export_kWh", "peak_import_kW", "maxV_pu", "overV_h", "viol_bus_int", "loss_kWh", "maxXfmr_pct"]
  ].to_csv("twin_python_reference_for_matlab.csv", index=False)
  R[R.day.isin(days)][["day", "case", "revflow_h", "export_kWh", "peak_import_kW"]].rename(columns={"case": "scenario"}).to_csv(
      pathlib.Path(find("network.mat")).parent / "twin_inputs" / "python_reference.csv", index=False)
