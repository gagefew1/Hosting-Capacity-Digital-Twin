import sys, os, pathlib
_H = pathlib.Path(__file__).resolve().parent
for _p in [_H] + list(_H.parents):
    if (_p / "project_paths.py").exists(): sys.path.insert(0, str(_p)); break
from project_paths import find as _find
def find(n): return _find(n, __file__)
sys.path.insert(0, str(pathlib.Path(find("twin_py.py")).parent))
os.chdir(_H)
import time, numpy as np, pandas as pd
from twin_py import Network, run_steps
HET, FAR = "--het" in sys.argv, "--far" in sys.argv
sys.argv = [x for x in sys.argv if not x.startswith("--")]
pen = int(sys.argv[1]) if len(sys.argv) > 1 else 60
V0 = float(sys.argv[2]) if len(sys.argv) > 2 else 1.05
NDAYS = int(sys.argv[3]) if len(sys.argv) > 3 else 12
NDRAW = int(sys.argv[4]) if len(sys.argv) > 4 else 30
if FAR: NDRAW = 1
SUF = ("_het" if HET else "") + ("_far" if FAR else "")
COV = [1.0, 0.75, 0.5, 0.25, 0.1]; LOSS = 0.02; THR = 0.5
rng = np.random.default_rng(1)
st = pd.read_pickle(find(f"experiment_state_pen{pen}.pkl")); saved = st["saved"]
H, pvC, y_pv, idx, KWP, dayid = (st[k] for k in ("H", "pvCust", "y_pv", "idx", "KWP", "dayid"))
net = Network(find("network.mat"), V0=V0)
vPh = 416 / np.sqrt(3); vHi, vLo = 253 / vPh, 216.2 / vPh
tanphi = np.tan(np.arccos(0.95)); N = H.shape[1]
rng_h = np.random.default_rng(5)
pv_fac = rng_h.uniform(2.0, 6.0, N) / KWP * rng_h.uniform(0.75, 1.0, N) if HET else np.ones(N)
R_path = np.zeros(net.n)
for i in range(1, net.n): R_path[i] = R_path[net.par[i]] + net.z[i].real
far_order = np.argsort(-R_path[net.loadIdx])
days = sorted(saved)
def day_arrays(d):
    ix = pd.DatetimeIndex(dayid[dayid == d].index); pos = idx.get_indexer(ix)
    L = H.iloc[pos].values; PV = np.zeros_like(L); PV[:, pvC] = (KWP * y_pv[ix].values)[:, None] * pv_fac[pvC]
    return L - PV, tanphi * L
yield_ = {d: float(sum(y_pv[pd.DatetimeIndex(dayid[dayid == d].index)].values)) for d in days}
top = sorted(days, key=lambda d: -yield_[d])[:NDAYS // 2]
rest = [d for d in days if d not in top]
other = list(rng.choice(len(rest), NDAYS - len(top), replace=False)); other = [rest[i] for i in sorted(other)]
chosen = [(d, "high-PV") for d in top] + [(d, "other") for d in other]
rows = []; t0 = time.time()
for d, kind in chosen:
    Pn, Q = day_arrays(d)
    tr = run_steps(net, Pn, Q, vLo, vHi); tFlag = tr["Ptr"] < -THR; tOver = tr["nHigh"] > 0
    for cov in COV:
        M = max(1, round(cov * N))
        Ps, Qs, mons = [], [], []
        for k in range(NDRAW):
            mon = np.sort(far_order[:M]) if FAR else rng.choice(N, M, replace=False); un = np.setdiff1d(np.arange(N), mon)
            Pe, Qe = Pn.copy(), Q.copy()
            if len(un): Pe[:, un] = Pn[:, mon].mean(1)[:, None]; Qe[:, un] = Q[:, mon].mean(1)[:, None]
            Ps.append(Pe); Qs.append(Qe); mons.append(mon)
        r = run_steps(net, np.vstack(Ps), np.vstack(Qs), vLo, vHi)
        for k, mon in enumerate(mons):
            sl = slice(48 * k, 48 * k + 48); s1 = Pn[:, mon].sum(1); s2 = (N / M) * s1; s2 = s2 + LOSS * np.abs(s2)
            e3 = r["Ptr"][sl]; v3 = r["nHigh"][sl] > 0
            def cnt(est, tru): return [int((est & tru).sum()), int((est & ~tru).sum()), int((~est & tru).sum())]
            rows.append(dict(day=d, kind=kind, coverage=cov, draw=k,
                rmse_P_L1=np.sqrt(np.mean((s1 - tr["Ptr"]) ** 2)), rmse_P_L2=np.sqrt(np.mean((s2 - tr["Ptr"]) ** 2)),
                rmse_P_L3=np.sqrt(np.mean((e3 - tr["Ptr"]) ** 2)), rmse_Vmax_L3=np.sqrt(np.mean((r["Vmax"][sl] - tr["Vmax"]) ** 2)),
                rmse_Xfmr_L3=np.sqrt(np.mean((r["Xfmr"][sl] - tr["Xfmr"]) ** 2)),
                rf_L1=cnt(s1 < -THR, tFlag), rf_L2=cnt(s2 < -THR, tFlag), rf_L3=cnt(e3 < -THR, tFlag), ov_L3=cnt(v3, tOver)))
R = pd.DataFrame(rows); R.to_pickle(f"monitoring_coverage_raw{SUF}.pkl")
def agg(g):
    out = {"days": g.day.nunique()}
    for c in ["rmse_P_L1", "rmse_P_L2", "rmse_P_L3", "rmse_Vmax_L3", "rmse_Xfmr_L3"]: out[c] = g[c].mean()
    for c in ["rf_L1", "rf_L2", "rf_L3", "ov_L3"]:
        a = np.array(g[c].tolist()).sum(0); tp, fp, fn = a
        out["recall_" + c[3:] if c.startswith("rf") else "recall_ov_L3"] = tp / (tp + fn) if tp + fn else np.nan
        out["prec_" + c[3:] if c.startswith("rf") else "prec_ov_L3"] = tp / (tp + fp) if tp + fp else np.nan
    return pd.Series(out)
S = R.groupby(["kind", "coverage"]).apply(agg).reset_index()
A = R.groupby("coverage").apply(agg).reset_index(); A.insert(0, "kind", "all")
S = pd.concat([S, A]).sort_values(["kind", "coverage"], ascending=[True, False])
S.to_csv(f"monitoring_coverage_summary_pen{pen}_V{int(round(V0*100))}{SUF}.csv", index=False)
pd.set_option("display.width", 250)
print(f"PEN {pen}%  V0 {V0} {SUF}  {len(chosen)} days x {NDRAW} draws ({time.time()-t0:.0f}s)")
print(S.round(3).to_string(index=False))
