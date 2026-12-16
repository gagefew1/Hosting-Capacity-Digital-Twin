import argparse, json, urllib.parse, urllib.request
import pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument("--lat", type=float, required=True)
ap.add_argument("--lon", type=float, required=True)
ap.add_argument("--start", required=True)
ap.add_argument("--end", required=True)
ap.add_argument("--out", default="weather.csv")
ap.add_argument("--dayahead", action="store_true", help="use forecasts issued 24 h earlier (Previous Model Runs API)")
ap.add_argument("--url", default=None, help="override the API endpoint")
a = ap.parse_args()

VARS = ["temperature_2m", "shortwave_radiation", "cloud_cover"]
if a.dayahead:
    url = a.url or "https://previous-runs-api.open-meteo.com/v1/forecast"
    hourly = ",".join(v + "_previous_day1" for v in VARS)
else:
    url = a.url or "https://archive-api.open-meteo.com/v1/archive"
    hourly = ",".join(VARS)

def fetch(start, end):
    params = {"latitude": a.lat, "longitude": a.lon, "start_date": start, "end_date": end,
              "hourly": hourly, "timezone": "GMT"}
    full = url + "?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(full, timeout=120) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        raise SystemExit(f"Open-Meteo refused the request ({e.code}): {e.read().decode()[:400]}\nURL: {full}")
    df = pd.DataFrame(data["hourly"])
    df.columns = [c.replace("_previous_day1", "") for c in df.columns]
    return df, data.get("hourly_units")

edges = pd.date_range(pd.Timestamp(a.start).normalize(), pd.Timestamp(a.end), freq="MS").union(
        [pd.Timestamp(a.start), pd.Timestamp(a.end)])
parts, units = [], None
for s, e in zip(edges[:-1], edges[1:]):
    last = e if e == edges[-1] else e - pd.Timedelta(days=1)
    df, units = fetch(s.strftime("%Y-%m-%d"), last.strftime("%Y-%m-%d"))
    parts.append(df); print(f"  {s.date()} to {last.date()}: {len(df)} rows")
df = pd.concat(parts).drop_duplicates("time").reset_index(drop=True)

t = pd.to_datetime(df["time"], utc=True)
df.insert(0, "time_s", ((t - pd.Timestamp("1970-01-01", tz="UTC")).dt.total_seconds()).astype("int64"))
df.to_csv(a.out, index=False)
src = "day-ahead model forecasts (Previous Runs API)" if a.dayahead else "ERA5 reanalysis (Historical API)"
print(f"wrote {len(df)} hourly rows ({df['time'].iloc[0]} to {df['time'].iloc[-1]}) to {a.out}  [{src}]")
print("missing values per column:", df.isna().sum().to_dict())
print(units)
