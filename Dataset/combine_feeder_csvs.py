import sys, glob, os
import pandas as pd

folder, out = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "ssen_south")
use = ["dataset_id", "aggregated_device_count_active", "total_consumption_active_import", "data_collection_log_timestamp"]
parts = []
for f in sorted(glob.glob(os.path.join(folder, "*.csv"))):
    d = pd.read_csv(f, usecols=lambda c: c in use)
    if not set(use) <= set(d.columns):
        print("skipping (not a feeder usage file):", os.path.basename(f)); continue
    parts.append(d)
d = pd.concat(parts, ignore_index=True)
d["t"] = pd.to_datetime(d.data_collection_log_timestamp.str.replace(" UTC", "", regex=False), utc=True)
d = d.rename(columns={"aggregated_device_count_active": "devices", "total_consumption_active_import": "active_Wh"})
d = d.dropna(subset=["devices", "active_Wh"]).drop_duplicates(["dataset_id", "t"])
lo, hi = pd.Timestamp("2024-03-01 00:30", tz="UTC"), pd.Timestamp("2025-03-01 00:00", tz="UTC")
d = d[(d.t >= lo) & (d.t <= hi)].sort_values(["t", "dataset_id"])
d["kW_per_home"] = d.active_Wh / (500 * d.devices)
n_bad = int((d.kW_per_home > 10).sum())
d = d[d.kW_per_home <= 10]
print("dropped", n_bad, "corrupt readings (> 10 kW per home)")
d[["t", "dataset_id", "devices", "active_Wh", "kW_per_home"]].to_csv(out + "_feeders.csv", index=False)
a = d.groupby("t").agg(n_feeders=("dataset_id", "nunique"), n_devices=("devices", "sum"), active_Wh=("active_Wh", "sum"))
a["kW_per_home"] = a.active_Wh / (500 * a.n_devices)
a.reset_index().to_csv(out + "_agg.csv", index=False)
full = pd.date_range(lo, hi, freq="30min")
cov = d.groupby("dataset_id").agg(rows=("t", "size"), first=("t", "min"), last=("t", "max"), mean_devices=("devices", "mean")).reset_index()
cov["missing_halfhours"] = len(full) - cov.rows
cov.to_csv(out + "_coverage.csv", index=False)
print(f"{d.dataset_id.nunique()} feeders, {len(d)} rows; expected {len(full)} half-hours per feeder")
print(cov[["rows", "missing_halfhours"]].describe().round(0).loc[["min", "50%", "max"]].to_string())
