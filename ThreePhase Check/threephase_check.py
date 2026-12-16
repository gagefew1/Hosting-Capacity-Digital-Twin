import sys, os, pathlib
_H = pathlib.Path(__file__).resolve().parent
for _p in [_H] + list(_H.parents):
    if (_p / "project_paths.py").exists(): sys.path.insert(0, str(_p)); break
from project_paths import find as _find
def find(n): return _find(n, __file__)
sys.path.insert(0, str(pathlib.Path(find("twin_py.py")).parent))
os.chdir(_H)
import numpy as np, pandas as pd
import opendssdirect as dss
from twin_py import Network, run_steps
from config import PF, V_HI_V, V_LO_V, V_PH

YEAR = "--year" in sys.argv; sys.argv = [x for x in sys.argv if not x.startswith("--")]
V0 = float(sys.argv[1]) if len(sys.argv) > 1 else 1.04
PEN = int(sys.argv[2]) if len(sys.argv) > 2 else 60
DAYS = ["2024-05-20", "2024-05-29", "2024-06-02", "2024-07-25", "2025-01-15",
        "2024-04-15", "2024-06-21", "2024-08-10", "2024-09-05", "2024-10-01"]
CASES = ["NoFlex", "ML"]
vHi, vLo = V_HI_V / V_PH, V_LO_V / V_PH; tanphi = np.tan(np.arccos(PF))

st = pd.read_pickle(find(f"experiment_state_pen{PEN}.pkl"))
H, pvC, flC, y_pv, idx, KWP, dayid, saved = (st[k] for k in ("H", "pvCust", "flexCust", "y_pv", "idx", "KWP", "dayid", "saved"))
net = Network(find("network.mat"), V0=V0)

master = find("Master.dss")
dss.Text.Command(f'Compile "{master}"')
dss.Text.Command("Set Mode=Snap")
dss.Text.Command("Set ControlMode=Off")
dss.Circuit.SetActiveElement("Vsource.source"); dss.Text.Command(f"Edit Vsource.source pu={V0}")
dss.Text.Command("Set VoltageBases=[11, 0.416]"); dss.Text.Command("CalcVoltageBases")
loads = dss.Loads.AllNames()
print(f"OpenDSS model: {len(loads)} loads, {dss.Circuit.NumBuses()} buses; demand matrix has {H.shape[1]} homes")
if len(loads) != H.shape[1]:
    raise SystemExit("load count differs from the demand matrix - check the OpenDSS files")
loads = sorted(loads, key=lambda s: int("".join(ch for ch in s if ch.isdigit()) or 0))
for name in loads:
    dss.Text.Command(f"Edit Load.{name} model=1")
pv_bus = {}
for k in pvC:
    dss.Loads.Name(loads[k]); bus = dss.CktElement.BusNames()[0]; pv_bus[k] = bus
    dss.Text.Command(f"New Generator.pv{k} phases=1 bus1={bus} kV=0.23 kW=0 pf=1 model=1")
lv_nodes = [i for i, b in enumerate(dss.Circuit.AllNodeNames()) if not b.lower().startswith("sourcebus")]

if YEAR:
    DAYS = [str(d) for d in sorted(saved)]; CASES = ["NoFlex", "Persistence", "ML", "Perfect"]
rows = []
for dstr in DAYS:
    d = pd.Timestamp(dstr).date()
    if d not in saved: print("skip", dstr, "(not a valid day)"); continue
    ix = pd.DatetimeIndex(dayid[dayid == d].index)
    L = H.iloc[idx.get_indexer(ix)].values
    PV = np.zeros_like(L); PV[:, pvC] = (KWP * y_pv[ix].values)[:, None]
    for case in CASES:
        F = np.zeros_like(L); F[:, flC] = (saved[d][3][case] / len(flC))[:, None]
        bal = run_steps(net, L + F - PV, tanphi * (L + F), vLo, vHi)
        for t in range(48):
            for k, name in enumerate(loads):
                p = max(L[t, k] + F[t, k], 1e-3)
                dss.Loads.Name(name); dss.Loads.kW(p); dss.Loads.kvar(tanphi * p)
            for k in pvC:
                dss.Generators.Name(f"pv{k}"); dss.Generators.kW(max(PV[t, k], 0.0))
            dss.Solution.Solve()
            if not dss.Solution.Converged(): print("not converged", dstr, case, t)
            v = np.array(dss.Circuit.AllBusMagPu())
            mags = np.array(dss.Circuit.AllNodeVmagPUByPhase(1) + dss.Circuit.AllNodeVmagPUByPhase(2) + dss.Circuit.AllNodeVmagPUByPhase(3))
            v3 = mags[mags > 0.5].max() if mags.size else v.max()
            rows.append(dict(day=dstr, case=case, t=t, vmax_3ph=v3, vmax_bal=bal["Vmax"][t],
                             over_3ph=v3 > vHi, over_bal=bal["Vmax"][t] > vHi))
    if not YEAR: print("done", dstr, flush=True)

R = pd.DataFrame(rows); R["diff"] = R.vmax_3ph - R.vmax_bal
suf = f"_pen{PEN}_V{int(round(V0 * 100))}" + ("_year" if YEAR else "")
R.to_csv(f"threephase_vs_balanced{suf}.csv", index=False)
if YEAR:
    Dd = R.groupby(["day", "case"]).agg(o3=("over_3ph", "any"), ob=("over_bal", "any"), h3=("over_3ph", "sum"), hb=("over_bal", "sum")).reset_index()
    Y = Dd.groupby("case").agg(days_overV_3ph_pct=("o3", lambda x: 100 * x.mean()), days_overV_bal_pct=("ob", lambda x: 100 * x.mean()),
                               overV_h_3ph=("h3", lambda x: 0.5 * x.mean()), overV_h_bal=("hb", lambda x: 0.5 * x.mean())).reindex(CASES)
    Y.to_csv(f"threephase_year_summary{suf}.csv")
    print(f"\nYEAR ({Dd.day.nunique()} days, PV {PEN} %, V0 {V0}): share of days with any node above 253 V, and mean hours per day")
    print(Y.round(2).to_string())
S = R.groupby(["day", "case"]).agg(vmax_3ph=("vmax_3ph", "max"), vmax_bal=("vmax_bal", "max"), mean_diff=("diff", "mean"),
                                   max_diff=("diff", "max"), halfhours_over_3ph=("over_3ph", "sum"), halfhours_over_bal=("over_bal", "sum"))
pd.set_option("display.width", 200)
if not YEAR: print(S.round(4).to_string())
print(f"\nOVERALL at V0={V0}: three-phase max voltage is higher than balanced by {R['diff'].mean():.4f} pu on average, "
      f"{R['diff'].max():.4f} pu at most; half-hours over 253 V: three-phase {int(R.over_3ph.sum())}, balanced {int(R.over_bal.sum())}")
