import sys, os, pathlib
_H = pathlib.Path(__file__).resolve().parent
for _p in [_H] + list(_H.parents):
    if (_p / "project_paths.py").exists(): sys.path.insert(0, str(_p)); break
from project_paths import find as _find
def find(n): return _find(n, __file__)
os.chdir(_H)
import sys, time, numpy as np, pandas as pd
sys.path.insert(0, ".")
from twin_py import Network, run_steps
pen, V0 = int(sys.argv[1]), float(sys.argv[2])
st = pd.read_pickle(find(f"experiment_state_pen{pen}.pkl")); saved = st["saved"]
H, pvC, flC, y_pv, idx, KWP, dayid = (st[k] for k in ("H", "pvCust", "flexCust", "y_pv", "idx", "KWP", "dayid"))
net = Network(find("network.mat"), V0=V0)
vPh = 416 / np.sqrt(3); vHi, vLo = 253 / vPh, 216.2 / vPh
tanphi = np.tan(np.arccos(0.95)); cases = ["NoFlex", "Uncontrolled", "Persistence", "ML", "Perfect"]
nF = len(flC); days = sorted(saved); rows = []; t0 = time.time()
for s in range(0, len(days), 20):
    blk = days[s:s + 20]; Ps, meta = [], []
    for d in blk:
        ix = pd.DatetimeIndex(dayid[dayid == d].index); pos = idx.get_indexer(ix)
        L = H.iloc[pos].values; PV = np.zeros_like(L); PV[:, pvC] = (KWP * y_pv[ix].values)[:, None]
        cs = saved[d][3]
        for c in cases:
            F = np.zeros_like(L); F[:, flC] = (cs[c] / nF)[:, None]
            Ps.append(np.c_[L + F - PV, tanphi * (L + F)]); meta.append((d, c))
    A = np.vstack(Ps); r = run_steps(net, A[:, :55], A[:, 55:], vLo, vHi)
    for j, (d, c) in enumerate(meta):
        sl = slice(48 * j, 48 * j + 48); Ptr = r["Ptr"][sl]
        rows.append(dict(day=d, case=c, month=d.month, revflow_h=0.5 * (Ptr < -0.5).sum(), export_kWh=0.5 * np.clip(-Ptr, 0, None).sum(),
                         peak_import_kW=Ptr.max(), maxV_pu=r["Vmax"][sl].max(), minV_pu=r["Vmin"][sl].min(),
                         overV_h=0.5 * (r["nHigh"][sl] > 0).sum(), viol_bus_int=int(r["nOver"][sl].sum()),
                         loss_kWh=0.5 * r["loss"][sl].sum(), maxXfmr_pct=r["Xfmr"][sl].max()))
R = pd.DataFrame(rows); R["season"] = R.month.map(lambda m: {12: "Winter", 1: "Winter", 2: "Winter", 3: "Spring", 4: "Spring", 5: "Spring", 6: "Summer", 7: "Summer", 8: "Summer"}.get(m, "Autumn"))
tag = f"pen{pen}_V{int(round(V0*100))}"; R.to_csv(f"twin_year_{tag}.csv", index=False)
S = R.groupby("case")[["overV_h", "viol_bus_int", "maxV_pu", "export_kWh", "revflow_h", "peak_import_kW", "loss_kWh", "maxXfmr_pct"]].mean().reindex(cases)
S["days_overV"] = R.assign(o=R.overV_h > 0).groupby("case").o.mean().reindex(cases) * 100
print(f"PEN {pen}%  V0 {V0}  ({time.time()-t0:.0f}s, {R.day.nunique()} days)"); print(S.round(3).to_string())
