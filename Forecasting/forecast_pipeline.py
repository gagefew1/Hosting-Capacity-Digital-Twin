import sys, os, pathlib
_H = pathlib.Path(__file__).resolve().parent
for _p in [_H] + list(_H.parents):
    if (_p / "project_paths.py").exists(): sys.path.insert(0, str(_p)); break
from project_paths import find as _find
def find(n): return _find(n, __file__)
os.chdir(_H)
import numpy as np, pandas as pd, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.ensemble import HistGradientBoostingRegressor as GBR

rng = np.random.default_rng(0)
START, END = pd.Timestamp("2024-03-01 00:30", tz="UTC"), pd.Timestamp("2025-03-01 00:00", tz="UTC")
idx = pd.date_range(START, END, freq="30min")

pv = pd.read_csv(find("pv_region_yield_south_2024-03_to_2025-02.csv"))
pv.index = pd.to_datetime(pv.time_s, unit="s", utc=True)
y_pv = pv.yield_kW_per_kWp.reindex(idx)
y_pv[(y_pv.index.hour == 0) & (y_pv.index.minute == 0) & y_pv.isna()] = 0.0
bad_days = pd.to_datetime(["2024-12-01", "2024-12-15", "2024-12-25"]).date

w = pd.read_csv(find("weather_south.csv")); w.index = pd.to_datetime(w.time, utc=True)
def to_half(s):
    return s.reindex(s.index.union(idx)).interpolate(limit_area="inside").reindex(idx)
rad, cloud, temp = (to_half(w[c]) for c in ("shortwave_radiation", "cloud_cover", "temperature_2m"))

LAT, LON = 51.4, -1.2
mid = idx - pd.Timedelta(minutes=15)
doy = mid.dayofyear.values; hr = (mid.hour + mid.minute / 60).values
g = 2 * np.pi / 365 * (doy - 1 + (hr - 12) / 24)
decl = 0.006918 - 0.399912*np.cos(g) + 0.070257*np.sin(g) - 0.006758*np.cos(2*g) + 0.000907*np.sin(2*g)
eqt = 229.18 * (0.000075 + 0.001868*np.cos(g) - 0.032077*np.sin(g) - 0.014615*np.cos(2*g) - 0.040849*np.sin(2*g))
ha = np.deg2rad((hr * 60 + eqt + 4 * LON - 720) / 4)
cosz = np.sin(np.deg2rad(LAT))*np.sin(decl) + np.cos(np.deg2rad(LAT))*np.cos(decl)*np.cos(ha)
cosz = np.clip(cosz, 0, None)

f = pd.read_csv(find("ssen_south_feeders.csv"), parse_dates=["t"])
scr = pd.read_csv(find("feeder_screen.csv")); keep = set(scr[scr.keep].dataset_id)
f = f[f.dataset_id.isin(keep) & (f.kW_per_home <= 10)]
y_ld = f.groupby("t").kW_per_home.mean().reindex(idx)
n_feed = f.groupby("t").dataset_id.nunique().reindex(idx)
y_ld[n_feed < 0.7 * len(keep)] = np.nan
print(f"{len(keep)} feeders used; demand available for {y_ld.notna().mean():.1%} of half-hours")

bh = pd.to_datetime(["2024-03-29", "2024-04-01", "2024-05-06", "2024-05-27", "2024-08-26", "2024-12-25", "2024-12-26",
                     "2025-01-01"]).date
local = idx.tz_convert("Europe/London")
cal = pd.DataFrame(index=idx)
cal["hod"] = local.hour + local.minute / 60
cal["dow"] = local.dayofweek
cal["is_hol"] = [(d in bh) or (d.weekday() >= 5) for d in local.date]
cal["doy_s"] = np.sin(2*np.pi*idx.dayofyear/365.25); cal["doy_c"] = np.cos(2*np.pi*idx.dayofyear/365.25)

def noisy(s, sd_rel, sd_abs=0):
    return (s * (1 + rng.normal(0, sd_rel, len(s))) + rng.normal(0, sd_abs, len(s)))

def pv_features(rad, cloud, temp):
    X = cal[["hod", "doy_s", "doy_c"]].copy()
    X["cosz"] = cosz; X["rad"] = rad.values; X["cloud"] = cloud.values; X["temp"] = temp.values
    return X

def ld_features(temp):
    X = cal[["hod", "dow", "is_hol", "doy_s", "doy_c"]].copy().astype(float)
    X["temp"] = temp.values
    X["lag48"] = y_ld.shift(48).values
    X["lag336"] = y_ld.shift(336).values
    X["lag48_mean"] = y_ld.rolling(48, min_periods=24).mean().shift(48).values
    return X

def split_masks(index):
    local_m = index.tz_convert("Europe/London")
    train = (index < pd.Timestamp("2024-11-01", tz="UTC"))
    test = ~train
    return train, test

def metrics(y, p, cap, mask):
    m = mask & y.notna().values & ~np.isnan(p)
    e = (y.values - p)[m]
    return dict(n=int(m.sum()), MAE=np.abs(e).mean(), RMSE=np.sqrt((e**2).mean()), nMAE=np.abs(e).mean()/cap, nRMSE=np.sqrt((e**2).mean())/cap,
                bias=e.mean())

rows = []; out = pd.DataFrame(index=idx)
train, test = split_masks(idx)
daymask = pd.Series(~pd.Series(idx.tz_convert("Europe/London").date).isin(bad_days).values, index=idx).values

cap_pv = float(y_pv[train].quantile(0.999))
day = (cosz > 0.05)
ok = y_pv.notna().values & daymask
Xtr = pv_features(rad, cloud, temp)
pers = y_pv.shift(48).values
out["pv_true"] = y_pv.values
out["pv_persist"] = pers
mod = GBR(max_iter=300, learning_rate=0.06, max_depth=5, random_state=0).fit(Xtr[train & ok & day], y_pv[train & ok & day])
p = np.where(day, np.clip(mod.predict(Xtr), 0, None), 0); out["pv_ml"] = p
Xn = pv_features(noisy(rad, 0.25), noisy(cloud, 0.0, 20).clip(0, 100), temp)
pn = np.where(day, np.clip(mod.predict(Xn), 0, None), 0); out["pv_ml_noisy"] = pn
cs = pd.Series(cosz, index=idx)
kt = (y_pv / (cs.where(cs > 0.05) )).replace([np.inf], np.nan)
smart = (kt.shift(48) * cs).values; out["pv_smart_persist"] = smart
for name, col in [("persistence (24 h)", "pv_persist"), ("smart persistence", "pv_smart_persist"),
                  ("GBM + weather", "pv_ml"), ("GBM + noisy weather", "pv_ml_noisy")]:
    for part, msk in (("train", train), ("test", test)):
        r = metrics(y_pv, out[col].values, cap_pv, msk & daymask & day); r.update(target="PV kW/kWp", model=name, set=part); rows.append(r)

cap_ld = float(y_ld[train].mean())
Xl = ld_features(temp); okl = y_ld.notna().values & Xl.notna().all(axis=1).values
out["ld_true"] = y_ld.values
out["ld_persist24"] = y_ld.shift(48).values; out["ld_persist168"] = y_ld.shift(336).values
ml = GBR(max_iter=300, learning_rate=0.05, max_depth=5, random_state=0).fit(Xl[train & okl], y_ld[train & okl])
out["ld_ml_abs"] = np.where(Xl.notna().all(axis=1).values, ml.predict(Xl), np.nan)
lvl = y_ld.rolling(336, min_periods=200).mean().shift(48)
def ld_feats_ratio(tempser):
    X = ld_features(tempser).drop(columns=["temp", "lag48", "lag336", "lag48_mean"])
    X["tanom"] = (tempser - tempser.rolling(336, min_periods=100).mean().shift(48)).values
    X["r48"] = (y_ld.shift(48) / lvl).values; X["r336"] = (y_ld.shift(336) / lvl).values
    X["r48_mean"] = (y_ld.rolling(48, min_periods=24).mean().shift(48) / lvl).values
    return X
Xr = ld_feats_ratio(temp); okr = (y_ld / lvl).notna().values & Xr.notna().all(axis=1).values
mr = GBR(max_iter=300, learning_rate=0.05, max_depth=4, random_state=0).fit(Xr[train & okr], (y_ld / lvl)[train & okr])
okp = Xr.notna().all(axis=1).values & lvl.notna().values
out["ld_ml"] = np.where(okp, mr.predict(Xr.fillna(0)) * lvl.values, np.nan)
Xr2 = ld_feats_ratio(noisy(temp, 0, 1.5))
out["ld_ml_noisy"] = np.where(okp, mr.predict(Xr2.fillna(0)) * lvl.values, np.nan)
for name, col in [("persistence (24 h)", "ld_persist24"), ("seasonal naive (168 h)", "ld_persist168"),
                  ("GBM absolute (fails off-season)", "ld_ml_abs"), ("GBM level-normalised", "ld_ml"), ("GBM level-normalised, noisy temp", "ld_ml_noisy")]:
    for part, msk in (("train", train), ("test", test)):
        r = metrics(y_ld, out[col].values, cap_ld, msk); r.update(target="Demand kW/home", model=name, set=part); rows.append(r)

res = pd.DataFrame(rows)[["target", "model", "set", "n", "MAE", "RMSE", "nMAE", "nRMSE", "bias"]]
res.to_csv("forecast_metrics.csv", index=False)
_o2 = out.reset_index(names="t")
if os.path.exists("forecasts_halfhourly.csv"):
    _old = pd.read_csv("forecasts_halfhourly.csv")
    if len(_old) == len(_o2):
        for _c in [c for c in _old.columns if c not in _o2.columns]: _o2[_c] = _old[_c].values
_o2.to_csv("forecasts_halfhourly.csv", index=False)
print(res[res.set == "test"].round(4).to_string(index=False))
print("PV capacity for normalisation (99.9th pct of train):", round(cap_pv, 3), " demand mean (train):", round(cap_ld, 3))
