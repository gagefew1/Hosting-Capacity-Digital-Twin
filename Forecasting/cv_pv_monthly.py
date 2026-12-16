import sys, os, pathlib
_H = pathlib.Path(__file__).resolve().parent
for _p in [_H] + list(_H.parents):
    if (_p / "project_paths.py").exists(): sys.path.insert(0, str(_p)); break
from project_paths import find as _find
def find(n): return _find(n, __file__)
os.chdir(_H)
import numpy as np, pandas as pd
import runpy
g = runpy.run_path("forecast_pipeline.py")
from sklearn.ensemble import HistGradientBoostingRegressor as GBR
idx, y, X, day, ok, daymask, cap = g["idx"], g["y_pv"], g["Xtr"], g["day"], g["ok"], g["daymask"], g["cap_pv"]
pers = g["pers"]
loc = idx.tz_convert("Europe/London"); month = pd.Series(loc.strftime("%Y-%m"), index=idx)
pred = np.full(len(idx), np.nan); rows = []
for m in sorted(month.unique()):
    test = (month == m).values
    t0, t1 = idx[test].min(), idx[test].max()
    buf = (idx >= t0 - pd.Timedelta(days=2)) & (idx <= t1 + pd.Timedelta(days=2))
    tr = (~buf) & ok & day
    mod = GBR(max_iter=300, learning_rate=0.06, max_depth=5, random_state=0).fit(X[tr], y[tr])
    p = np.where(day, np.clip(mod.predict(X), 0, None), 0)
    pred[test] = p[test]
    msk = test & ok & day & ~np.isnan(pers)
    e_m, e_p = (y.values - p)[msk], (y.values - pers)[msk]
    rows.append(dict(month=m, n=int(msk.sum()), nRMSE_cv=np.sqrt((e_m**2).mean())/cap*100, nRMSE_persist=np.sqrt((e_p**2).mean())/cap*100,
                     bias_cv=e_m.mean()))
r = pd.DataFrame(rows); r.to_csv("cv_pv_monthly.csv", index=False)
msk = ok & day & ~np.isnan(pers) & ~np.isnan(pred)
tot_m = np.sqrt(((y.values - pred)[msk]**2).mean())/cap*100; tot_p = np.sqrt(((y.values - pers)[msk]**2).mean())/cap*100
w = (~month.isin(["2024-11", "2024-12", "2025-01", "2025-02"])).values
print(r.round(2).to_string(index=False))
print(f"ALL months  : CV nRMSE {tot_m:.1f}%  persistence {tot_p:.1f}%")
for name, sel in (("Mar-Oct", w), ("Nov-Feb", ~w)):
    m2 = msk & sel
    print(f"{name:10s}: CV nRMSE {np.sqrt(((y.values-pred)[m2]**2).mean())/cap*100:.1f}%  persistence {np.sqrt(((y.values-pers)[m2]**2).mean())/cap*100:.1f}%")

o = pd.read_csv(find("forecasts_halfhourly.csv")); o["pv_ml_cv"] = pred; o.to_csv(find("forecasts_halfhourly.csv"), index=False)
print("added pv_ml_cv to forecasts_halfhourly.csv")
