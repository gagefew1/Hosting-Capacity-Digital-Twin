import sys, os, pathlib
_H = pathlib.Path(__file__).resolve().parent
for _p in [_H] + list(_H.parents):
    if (_p / "project_paths.py").exists(): sys.path.insert(0, str(_p)); break
from project_paths import find as _find
def find(n): return _find(n, __file__)
os.chdir(_H)
import numpy as np, pandas as pd, runpy, os, sys
from scipy.optimize import linprog
from sklearn.ensemble import HistGradientBoostingRegressor as GBR

PEN = float(sys.argv[1]) if len(sys.argv) > 1 else 0.6
from config import KWP, FLEX_FRAC, P_MAX, E_DEV
from config import WIN, T_UNC; W0, W1 = WIN
N_HOME = 55
rng = np.random.default_rng(11)

g = runpy.run_path(find("forecast_pipeline.py")); os.chdir(_H)
idx, y_pv, cosz, cal, temp = g["idx"], g["y_pv"].copy(), g["cosz"], g["cal"], g["temp"]
y_pv[cosz <= 0.05] = 0.0
fc = pd.read_csv(find("forecasts_halfhourly.csv"), parse_dates=["t"]).set_index("t")

f = pd.read_csv(find("ssen_south_feeders.csv"), parse_dates=["t"])
scr = pd.read_csv(find("feeder_screen.csv")); keep = list(scr[scr.keep].dataset_id)
f = f[f.dataset_id.isin(keep) & (f.kW_per_home <= 10)]
W = f.pivot_table(index="t", columns="dataset_id", values="kW_per_home").reindex(idx)
ybar = W.mean(axis=1).where(W.notna().sum(axis=1) >= 15)
ybar = ybar.interpolate(limit=4)
ratio = (W.div(ybar, axis=0)).median()
Wf = W.copy()
for c in Wf: Wf[c] = Wf[c].fillna(ybar * ratio[c])
assign = np.r_[rng.permutation(len(keep)), rng.choice(len(keep), N_HOME - len(keep), replace=False)]
H = Wf.iloc[:, assign].values
H = pd.DataFrame(H, index=idx)
y_comm = H.mean(axis=1, skipna=False)

lvl = y_comm.rolling(336, min_periods=200).mean().shift(48)
X = cal[["hod", "dow", "is_hol", "doy_s", "doy_c"]].copy().astype(float)
X["tanom"] = (temp - temp.rolling(336, min_periods=100).mean().shift(48)).values
X["r48"] = (y_comm.shift(48) / lvl).values; X["r336"] = (y_comm.shift(336) / lvl).values
X["r48_mean"] = (y_comm.rolling(48, min_periods=24).mean().shift(48) / lvl).values
tgt = (y_comm / lvl); okX = tgt.notna().values & X.notna().all(axis=1).values
month = pd.Series(idx.tz_convert("Europe/London").strftime("%Y-%m"), index=idx)
ld_cv = np.full(len(idx), np.nan)
for m in month.unique():
    te = (month == m).values; t0, t1 = idx[te].min(), idx[te].max()
    buf = (idx >= t0 - pd.Timedelta(days=2)) & (idx <= t1 + pd.Timedelta(days=2))
    mod = GBR(max_iter=300, learning_rate=0.05, max_depth=4, random_state=0).fit(X[(~buf) & okX], tgt[(~buf) & okX])
    ok_p = X.notna().all(axis=1).values & lvl.notna().values
    ld_cv[te & ok_p] = (mod.predict(X.fillna(0)) * lvl.values)[te & ok_p]
ld_ml = pd.Series(ld_cv, index=idx); ld_pers = y_comm.shift(48)
pv_ml, pv_pers = fc["pv_ml_cv"], fc["pv_persist"]

nPV = int(round(PEN * N_HOME)); nFlex = int(round(FLEX_FRAC * N_HOME))
pvCust = np.sort(rng.choice(N_HOME, nPV, replace=False)); flexCust = np.sort(rng.choice(N_HOME, nFlex, replace=False))
N_true = N_HOME * y_comm - nPV * KWP * y_pv
N_ml = N_HOME * ld_ml - nPV * KWP * pv_ml
N_pers = N_true.shift(48)
print(f"nPV={nPV} homes with {KWP} kWp; nFlex={nFlex}; flexible energy/day = {nFlex*E_DEV:.0f} kWh")

def waterfill(N, allowed, E, Pcap):
    lo, hi = np.nanmin(N[allowed]), np.nanmax(N[allowed]) + Pcap
    for _ in range(80):
        lam = 0.5 * (lo + hi); F = np.where(allowed, np.clip(lam - N, 0, Pcap), 0.0)
        if 0.5 * F.sum() < E: lo = lam
        else: hi = lam
    F = np.where(allowed, np.clip(0.5 * (lo + hi) - N, 0, Pcap), 0.0)
    return F * (E / (0.5 * F.sum()))

def lp_minmax(N, allowed, E, Pcap, w_exp=1.0, w_peak=2.0, w_ramp=0.01):
    n = len(N); nv = n + n + 1 + (n - 1); iF, iu, iz, ir = 0, n, 2 * n, 2 * n + 1
    c = np.zeros(nv); c[iu:iu + n] = w_exp * 0.5; c[iz] = w_peak; c[ir:] = w_ramp
    A, b = [], []
    for t in range(n):
        row = np.zeros(nv); row[iF + t] = -1; row[iu + t] = -1; A.append(row); b.append(N[t])
        row = np.zeros(nv); row[iF + t] = 1; row[iz] = -1; A.append(row); b.append(-N[t])
    for t in range(1, n):
        row = np.zeros(nv); row[iF + t] = 1; row[iF + t - 1] = -1; row[ir + t - 1] = -1; A.append(row); b.append(0)
        row = np.zeros(nv); row[iF + t] = -1; row[iF + t - 1] = 1; row[ir + t - 1] = -1; A.append(row); b.append(0)
    Aeq = np.zeros((1, nv)); Aeq[0, :n] = 0.5
    bounds = [(0, Pcap if allowed[i] else 0) for i in range(n)] + [(0, None)] * (n + 1 + n - 1)
    r = linprog(c, A_ub=np.array(A), b_ub=np.array(b), A_eq=Aeq, b_eq=[E], bounds=bounds, method="highs")
    return r.x[:n]

tod = (idx - pd.Timedelta(minutes=1)).hour + ((idx - pd.Timedelta(minutes=1)).minute // 30) * 0.5
dayid = pd.Series((idx - pd.Timedelta(minutes=1)).date, index=idx)
bad = set(pd.to_datetime(["2024-12-01", "2024-12-15", "2024-12-25"]).date)
Etot, Pcap = nFlex * E_DEV, nFlex * P_MAX

def metrics(P, Ntrue_day):
    return dict(revflow_h=0.5 * (P < -0.5).sum(), export_kWh=0.5 * np.clip(-P, 0, None).sum(), peak_import_kW=P.max(),
                peak_export_kW=max(-P.min(), 0), max_ramp_kW=np.abs(np.diff(P)).max(), min_P_kW=P.min())

rows = []; saved = {}
for d, ix in dayid.groupby(dayid).groups.items():
    ix = pd.DatetimeIndex(ix)
    if d in bad or len(ix) != 48: continue
    nt, nm, npers = N_true[ix].values, N_ml[ix].values, N_pers[ix].values
    if np.isnan(nt).any() or np.isnan(nm).any() or np.isnan(npers).any(): continue
    t = tod[idx.get_indexer(ix)]; allowed = (t >= W0) & (t + 0.5 <= W1)
    unc = np.zeros(48); e = Etot
    for k in np.where(t >= T_UNC)[0]:
        p = min(Pcap, e / 0.5); unc[k] = p; e -= p * 0.5
        if e <= 1e-9: break
    cases = {"NoFlex": np.zeros(48), "Uncontrolled": unc,
             "Persistence": waterfill(npers, allowed, Etot, Pcap), "ML": waterfill(nm, allowed, Etot, Pcap),
             "Perfect": waterfill(nt, allowed, Etot, Pcap), "ML_LP": lp_minmax(nm, allowed, Etot, Pcap),
             "Perfect_LP": lp_minmax(nt, allowed, Etot, Pcap)}
    for name, F in cases.items():
        if name != "NoFlex": assert abs(0.5 * F.sum() - Etot) < 1e-3, (d, name, 0.5 * F.sum())
        r = metrics(nt + F, nt); r.update(day=d, case=name, month=d.month, pv_kWh=0.5 * (nPV * KWP * y_pv[ix].values).sum(),
              N_rmse_pers=np.sqrt(np.mean((npers - nt) ** 2)), N_rmse_ml=np.sqrt(np.mean((nm - nt) ** 2)))
        rows.append(r)
    saved[d] = (nt, nm, npers, cases)

R = pd.DataFrame(rows); R["season"] = R.month.map(lambda m: {12: "Winter", 1: "Winter", 2: "Winter", 3: "Spring", 4: "Spring", 5: "Spring",
                                                                6: "Summer", 7: "Summer", 8: "Summer"}.get(m, "Autumn"))
R.to_csv(f"results_daily_pen{int(PEN*100)}.csv", index=False)
order = ["NoFlex", "Uncontrolled", "Persistence", "ML", "Perfect", "ML_LP", "Perfect_LP"]
S = R.groupby(["season", "case"])[["revflow_h", "export_kWh", "peak_import_kW", "peak_export_kW", "max_ramp_kW"]].mean().round(1)
S = S.reindex(pd.MultiIndex.from_product([["Spring", "Summer", "Autumn", "Winter"], order]))
A = R.groupby("case")[["revflow_h", "export_kWh", "peak_import_kW", "peak_export_kW", "max_ramp_kW"]].mean().round(1).reindex(order)
S.to_csv(f"results_summary_pen{int(PEN*100)}.csv"); A.to_csv(f"results_overall_pen{int(PEN*100)}.csv")
print(f"{R.day.nunique()} valid days"); print(A.to_string()); print(S.loc["Summer"].to_string())
pd.to_pickle(dict(saved=saved, H=H, pvCust=pvCust, flexCust=flexCust, y_pv=y_pv, idx=idx, KWP=KWP, tod=tod, dayid=dayid,
                  N_true=N_true, N_ml=N_ml, N_pers=N_pers, ld_ml=ld_ml, y_comm=y_comm, params=dict(PEN=PEN, nPV=nPV, nFlex=nFlex)),
              f"experiment_state_pen{int(PEN*100)}.pkl")
m_ = y_comm.notna() & ld_ml.notna() & ld_pers.notna()
cap = y_comm.mean()
print("community demand nRMSE: ML(CV) %.1f%%  persistence %.1f%%" % (100*np.sqrt(((y_comm-ld_ml)[m_]**2).mean())/cap, 100*np.sqrt(((y_comm-ld_pers)[m_]**2).mean())/cap))
