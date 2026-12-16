import sys, os, pathlib
_H = pathlib.Path(__file__).resolve().parent
for _p in [_H] + list(_H.parents):
    if (_p / "project_paths.py").exists(): sys.path.insert(0, str(_p)); break
from project_paths import find as _find
def find(n): return _find(n, __file__)
os.chdir(_H)
import pandas as pd, numpy as np, os, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
col = {"NoFlex": "#6b7280", "Persistence": "#7c3aed", "ML": "#2563eb", "Perfect": "#059669"}
fig, ax = plt.subplots(1, 2, figsize=(12, 4.2), sharey=False)
for a, pen in zip(ax, (60, 80)):
    R = pd.read_csv(find(f"results_daily_pen{pen}.csv")); R = R[R.case.isin(col)]
    S = R.groupby(["season", "case"]).export_kWh.mean().unstack().reindex(["Spring", "Summer", "Autumn", "Winter"])[list(col)]
    S.plot.bar(ax=a, color=[col[c] for c in S.columns], width=.8, legend=(pen == 60)); a.set_title(f"{pen}% of homes with 4 kWp PV")
    a.set_ylabel("Mean export through transformer (kWh/day)"); a.set_xlabel(""); a.tick_params(axis="x", rotation=0)
fig.tight_layout(); fig.savefig("fig_closedloop_export.png", dpi=170)
st = pd.read_pickle(find("experiment_state_pen60.pkl")); saved = st["saved"]
def day_fig(d, ax_p, ax_f):
    nt, nm, npers, cases = saved[pd.Timestamp(d).date()]
    h = np.arange(48) * 0.5 + 0.25
    ax_f.plot(h, nt, "k", lw=1.6, label="True net demand"); ax_f.plot(h, npers, color=col["Persistence"], lw=1, label="Persistence forecast")
    ax_f.plot(h, nm, color=col["ML"], lw=1.2, label="ML forecast"); ax_f.axhline(0, color="k", lw=.5); ax_f.set_ylabel("Community net demand (kW)")
    ax_f.set_title(f"{d}: forecasts"); ax_f.legend(frameon=False, fontsize=8)
    for k, key in (("NoFlex", "NoFlex"), ("Persistence", "Persistence"), ("ML", "ML"), ("Perfect", "Perfect")):
        ax_p.plot(h, nt + cases[key], color=col[k], lw=1.4, label=k)
    ax_p.axhline(0, color="k", lw=.5); ax_p.set_ylabel("Transformer power (kW)"); ax_p.set_xlabel("Hour of day (UTC)")
    ax_p.set_title(f"{d}: resulting transformer power (negative = export)"); ax_p.legend(frameon=False, fontsize=7, ncol=2)
fig, ax = plt.subplots(2, 2, figsize=(13, 7.5))
day_fig("2024-06-02", ax[1][0], ax[0][0]); day_fig("2024-05-29", ax[1][1], ax[0][1]); fig.tight_layout(); fig.savefig("fig_closedloop_days.png", dpi=170)
H, pvC, flC, y_pv, idx, KWP, tod, dayid = (st[k] for k in ("H", "pvCust", "flexCust", "y_pv", "idx", "KWP", "tod", "dayid"))
days = ["2024-06-02", "2024-07-25", "2024-05-29", "2024-05-20", "2025-01-15"]
TI = pathlib.Path(find("network.mat")).parent / "twin_inputs"; os.makedirs(TI, exist_ok=True); nF = len(flC)
for d in days:
    key = pd.Timestamp(d).date(); assert key in saved, d
    ix = pd.DatetimeIndex(dayid[dayid == key].index); pos = idx.get_indexer(ix)
    nt, nm, npers, cases = saved[key]
    L = H.iloc[pos].values
    PV = np.zeros((48, H.shape[1])); PV[:, pvC] = (KWP * y_pv[ix].values)[:, None]
    assert np.allclose(L.sum(1) - PV.sum(1), nt, atol=1e-6), "net demand mismatch"
    dd = TI / f"day_{d}"; os.makedirs(dd, exist_ok=True)
    np.savetxt(f"{dd}/load_kW.csv", L, delimiter=",", fmt="%.5f"); np.savetxt(f"{dd}/pv_kW.csv", PV, delimiter=",", fmt="%.5f")
    for name in ("NoFlex", "Persistence", "ML", "Perfect"):
        Fh = np.zeros((48, H.shape[1])); Fh[:, flC] = (cases[name] / nF)[:, None]
        np.savetxt(f"{dd}/F_{name}.csv", Fh, delimiter=",", fmt="%.5f")
pd.DataFrame({"flexCust_1based": flC + 1}).to_csv(TI / "flexCust.csv", index=False)
pd.DataFrame({"pvCust_1based": pvC + 1}).to_csv(TI / "pvCust.csv", index=False)
print("exported", days, "nFlex", nF, "nPV", len(pvC))
