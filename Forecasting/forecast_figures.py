import sys, os, pathlib
_H = pathlib.Path(__file__).resolve().parent
for _p in [_H] + list(_H.parents):
    if (_p / "project_paths.py").exists(): sys.path.insert(0, str(_p)); break
from project_paths import find as _find
def find(n): return _find(n, __file__)
os.chdir(_H)
import pandas as pd, numpy as np, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
o = pd.read_csv(find("forecasts_halfhourly.csv"), parse_dates=["t"]).set_index("t")
m = pd.read_csv(find("forecast_metrics.csv"))
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
fig, ax = plt.subplots(2, 2, figsize=(13, 7.5))
for a, (s, e, ttl) in zip(ax[0], [("2024-12-09", "2024-12-12", "Winter days (test period)"), ("2025-02-17", "2025-02-20", "Late-winter days (test period)")]):
    d = o[s:e]; a.plot(d.index, d.pv_true, "k", lw=1.6, label="Observed"); a.plot(d.index, d.pv_persist, color="tab:orange", lw=1, label="Persistence (24 h)")
    a.plot(d.index, d.pv_ml, color="tab:blue", lw=1.4, label="GBM + weather"); a.set_title("PV yield: " + ttl); a.set_ylabel("kW per kWp"); a.legend(frameon=False, fontsize=8, loc="upper center", ncol=3, bbox_to_anchor=(0.5, -0.18))
for a, (s, e) in zip(ax[1], [("2024-12-02", "2024-12-08"), ("2025-01-13", "2025-01-19")]):
    d = o[s:e]; a.plot(d.index, d.ld_true, "k", lw=1.4, label="Observed"); a.plot(d.index, d.ld_persist24, color="tab:orange", lw=1, label="Persistence (24 h)")
    a.plot(d.index, d.ld_ml, color="tab:blue", lw=1.3, label="GBM level-normalised"); a.set_title("Average household demand, one test week"); a.set_ylabel("kW per home"); a.legend(frameon=False, fontsize=8, loc="upper center", ncol=3, bbox_to_anchor=(0.5, -0.18))
for a in ax.ravel(): a.tick_params(axis="x", rotation=20)
fig.tight_layout(); fig.savefig("fig_forecast_examples.png", dpi=170)
t = m[m.set == "test"]
fig, ax = plt.subplots(1, 2, figsize=(11, 4))
for a, tg in zip(ax, ["PV kW/kWp", "Demand kW/home"]):
    d = t[t.target == tg]; a.barh(d.model, d.nRMSE * 100, color="tab:blue"); a.set_xlabel("nRMSE (%)"); a.set_title(tg + " - test Nov 2024 - Feb 2025"); a.invert_yaxis()
    for i, v in enumerate(d.nRMSE * 100): a.text(v + .2, i, f"{v:.1f}", va="center", fontsize=8)
fig.tight_layout(); fig.savefig("fig_forecast_metrics.png", dpi=170)
