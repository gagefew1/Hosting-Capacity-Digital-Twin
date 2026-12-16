import sys, os, pathlib
_H = pathlib.Path(__file__).resolve().parent
for _p in [_H] + list(_H.parents):
    if (_p / "project_paths.py").exists(): sys.path.insert(0, str(_p)); break
from project_paths import find as _find
def find(n): return _find(n, __file__)
import numpy as np, pandas as pd
from scipy.io import savemat

pen = int(sys.argv[1]) if len(sys.argv) > 1 else 60
st = pd.read_pickle(find(f"experiment_state_pen{pen}.pkl"))
H, pvC, flC, y_pv, idx, KWP, dayid, saved = (st[k] for k in ("H", "pvCust", "flexCust", "y_pv", "idx", "KWP", "dayid", "saved"))
CASES = ["NoFlex", "Uncontrolled", "Persistence", "ML", "Perfect"]
days = sorted(saved); nD, nH = len(days), H.shape[1]
L = np.zeros((48, nH, nD)); PV = np.zeros_like(L); F = {c: np.zeros_like(L) for c in CASES}
for j, d in enumerate(days):
    ix = pd.DatetimeIndex(dayid[dayid == d].index)
    L[:, :, j] = H.iloc[idx.get_indexer(ix)].values
    PV[:, pvC, j] = (KWP * y_pv[ix].values)[:, None]
    for c in CASES:
        F[c][:, flC, j] = (saved[d][3][c] / len(flC))[:, None]
fc = pd.read_csv(find("forecasts_halfhourly.csv"), parse_dates=["t"]).set_index("t")
y_comm, ld_ml = st["y_comm"], st["ld_ml"]
pv_ml = fc["pv_ml_cv"].reindex(idx); pv_pers = y_pv.shift(48)
A = {k: np.zeros((48, nD)) for k in ("act_pv", "fc_pv_ml", "fc_pv_pers", "act_ld", "fc_ld_ml")}
for j, d in enumerate(days):
    ix = pd.DatetimeIndex(dayid[dayid == d].index)
    A["act_pv"][:, j], A["fc_pv_ml"][:, j], A["fc_pv_pers"][:, j] = y_pv[ix].values, pv_ml[ix].values, pv_pers[ix].values
    A["act_ld"][:, j], A["fc_ld_ml"][:, j] = y_comm[ix].values, ld_ml[ix].values
net0 = L.sum(1) - PV.sum(1)
out = {"L": L, "PV": PV, "days": np.array([str(d) for d in days]), "pvCust": np.asarray(pvC) + 1,
       "flexCust": np.asarray(flC) + 1, "export_NoFlex": 0.5 * np.clip(-net0, 0, None).sum(0), "pen": pen}
out.update({f"F_{c}": F[c] for c in CASES}); out.update(A)
out.update({"pv_cap": 0.638, "ld_mean": 0.441, "KWP": KWP, "nPV": len(pvC)})
dest = pathlib.Path(find("network.mat")).parent / "twin_inputs" / f"year_inputs_pen{pen}.mat"
savemat(dest, out, do_compression=True)
print(f"wrote {dest}  ({nD} days, {nH} houses, {dest.stat().st_size/1e6:.1f} MB)")
