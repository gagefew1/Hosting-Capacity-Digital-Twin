import argparse
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

ap = argparse.ArgumentParser()
ap.add_argument("--meta", required=True)
ap.add_argument("--files", nargs="+", required=True)
ap.add_argument("--lat", type=float, default=52.61)
ap.add_argument("--lon", type=float, default=-1.51)
ap.add_argument("--half", type=float, default=0.5)
ap.add_argument("--kwp-min", type=float, default=0.5)
ap.add_argument("--kwp-max", type=float, default=10.0)
ap.add_argument("--out", default="pv_region_yield.csv")
a = ap.parse_args()
import glob
a.files = sorted(f for pat in a.files for f in (glob.glob(pat) or [pat]))
print(f"{len(a.files)} input files")

m = pd.read_csv(a.meta)
box = ((m.latitude_rounded - a.lat).abs() <= a.half) & ((m.longitude_rounded - a.lon).abs() <= a.half * 1.6)
sel = m[box & m.kWp.between(a.kwp_min, a.kwp_max)][["ss_id", "kWp"]].copy()
print(f"systems in box and kWp range: {len(sel)}")
kwp = dict(zip(sel.ss_id, sel.kWp))
ids = pa.array(sel.ss_id.to_numpy(), type=pa.int32())

acc = []
dropped = 0
total = 0
for f in a.files:
    pf = pq.ParquetFile(f)
    for i in range(pf.num_row_groups):
        t = pf.read_row_group(i)
        t = t.filter(pc.is_in(t["ss_id"], value_set=ids))
        if t.num_rows == 0:
            continue
        d = t.to_pandas()
        d["kWp"] = d["ss_id"].map(kwp)
        total += len(d)
        ok = (d.generation_Wh >= 0) & (d.generation_Wh <= 750 * d.kWp)
        dropped += int((~ok).sum())
        d = d[ok]
        d["y"] = d.generation_Wh / 500.0 / d.kWp
        d["time_s"] = ((pd.to_datetime(d.datetime_GMT, utc=True) - pd.Timestamp("1970-01-01", tz="UTC"))
                       .dt.total_seconds().astype("int64"))
        acc.append(d.groupby("time_s")["y"].agg(["sum", "count"]).assign(sq=d.groupby("time_s")["y"].apply(lambda s: (s**2).sum())))
    print("done", f)

g = pd.concat(acc).groupby(level=0).sum()
out = pd.DataFrame({"time_s": g.index,
                    "yield_kW_per_kWp": (g["sum"] / g["count"]).values,
                    "n_systems": g["count"].values})
out["std"] = np.sqrt(np.maximum(g["sq"].values / g["count"].values - out["yield_kW_per_kWp"].values**2, 0))
out.to_csv(a.out, index=False)
print(f"rows {total}, dropped by cleaning {dropped}; wrote {len(out)} timestamps to {a.out}")