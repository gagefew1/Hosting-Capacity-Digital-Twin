import sys, os, pathlib
_H = pathlib.Path(__file__).resolve().parent
for _p in [_H] + list(_H.parents):
    if (_p / "project_paths.py").exists(): sys.path.insert(0, str(_p)); break
from project_paths import find as _find
def find(n): return _find(n, __file__)
os.chdir(_H)
sys.path.insert(0, str(pathlib.Path(find("twin_py.py")).parent))
import argparse, time, numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from twin_py import Network, run_steps, bfs_batch
from config import E_DEV, P_MAX, WIN, T_UNC, PF, V_HI_V, V_LO_V, V_PH

ap = argparse.ArgumentParser()
ap.add_argument("--seeds", type=int, default=3); ap.add_argument("--v0", type=float, nargs="+", default=[1.05, 1.04, 1.03])
ap.add_argument("--step", type=int, default=10); ap.add_argument("--zscale", type=float, default=1.0)
ap.add_argument("--cables-only", dest="cables", action="store_true")
ap.add_argument("--pen", type=int, default=60); ap.add_argument("--quick", action="store_true")
ap.add_argument("--flexfrac", type=float, default=None); ap.add_argument("--flexrandom", action="store_true")
ap.add_argument("--voltaware", action="store_true"); ap.add_argument("--het", action="store_true")
ap.add_argument("--uncontrolled", action="store_true")
a = ap.parse_args()
if a.quick: a.seeds, a.step, a.v0 = 1, 25, [a.v0[0]]

st = pd.read_pickle(find(f"experiment_state_pen{a.pen}.pkl"))
H, flC, y_pv, idx, KWP, tod, dayid = (st[k] for k in ("H", "flexCust", "y_pv", "idx", "KWP", "tod", "dayid"))
y_comm, ld_ml = st["y_comm"], st["ld_ml"]; saved = st["saved"]
fc = pd.read_csv(find("forecasts_halfhourly.csv"), parse_dates=["t"]).set_index("t")
pv_ml, pv_pers = fc["pv_ml_cv"], fc["pv_persist"]
W0, W1 = WIN; N_HOME = H.shape[1]
if a.flexfrac is not None:
    flC = np.sort(np.random.default_rng(7).choice(N_HOME, int(round(a.flexfrac * N_HOME)), replace=False))
nFlex = len(flC); Etot, Pcap = nFlex * E_DEV, nFlex * P_MAX
CASES = ["NoFlex"] + (["Uncontrolled"] if a.uncontrolled else []) + ["Persistence", "ML", "Perfect"] + (["ML_Volt"] if a.voltaware else [])
days = sorted(saved)

tag = (f"z{a.zscale:g}" + ("_cab" if a.cables else "") + (f"_f{a.flexfrac:g}" if a.flexfrac is not None else "")
       + ("_rand" if a.flexrandom else "") + ("_volt" if a.voltaware else "") + ("_het" if a.het else "")
       + ("_quick" if a.quick else "")).replace(".", "p")

def waterfill(N, allowed, E, Pcap):
    lo, hi = np.nanmin(N[allowed]), np.nanmax(N[allowed]) + Pcap
    for _ in range(80):
        lam = 0.5 * (lo + hi); F = np.where(allowed, np.clip(lam - N, 0, Pcap), 0.0)
        if 0.5 * F.sum() < E: lo = lam
        else: hi = lam
    F = np.where(allowed, np.clip(0.5 * (lo + hi) - N, 0, Pcap), 0.0)
    return F * (E / (0.5 * F.sum())) if F.sum() > 0 else F

def uncontrolled(t):
    F = np.zeros(48); e = Etot
    for k in np.where(t >= T_UNC)[0]:
        p = min(Pcap, e / 0.5); F[k] = p; e -= 0.5 * p
        if e <= 1e-9: break
    return F

pens = list(range(0, 101, a.step)); nPVs = sorted({int(round(p / 100 * N_HOME)) for p in pens})
sched = {}
for nPV in nPVs:
    N_true = N_HOME * y_comm - nPV * KWP * y_pv
    N_ml = N_HOME * ld_ml - nPV * KWP * pv_ml; N_pers = N_true.shift(48)
    for d in days:
        ix = pd.DatetimeIndex(dayid[dayid == d].index); pos = idx.get_indexer(ix)
        nt, nm, npers = N_true.iloc[pos].values, N_ml.iloc[pos].values, N_pers.iloc[pos].values
        if np.isnan(nt).any() or np.isnan(nm).any() or np.isnan(npers).any(): continue
        t = tod[pos]; allowed = (t >= W0) & (t + 0.5 <= W1)
        c = {"NoFlex": np.zeros(48), "Persistence": waterfill(npers, allowed, Etot, Pcap),
             "ML": waterfill(nm, allowed, Etot, Pcap), "Perfect": waterfill(nt, allowed, Etot, Pcap)}
        if a.uncontrolled: c["Uncontrolled"] = uncontrolled(t)
        sched[(nPV, d)] = c
days = sorted({d for (_, d) in sched if all((n, d) in sched for n in nPVs)})
print(f"{len(days)} valid days, {len(nPVs)} penetration levels, {nFlex} flexible homes, cases {CASES}, tag {tag}")

net = Network(find("network.mat"))
if a.cables: net.z[2:] = net.z[2:] * a.zscale
else: net.z = net.z * a.zscale
vHi, vLo = V_HI_V / V_PH, V_LO_V / V_PH; tanphi = np.tan(np.arccos(PF))
Lday = {d: H.iloc[idx.get_indexer(pd.DatetimeIndex(dayid[dayid == d].index))].values for d in days}
Yday = {d: KWP * y_pv[pd.DatetimeIndex(dayid[dayid == d].index)].values for d in days}
Tday = {d: tod[idx.get_indexer(pd.DatetimeIndex(dayid[dayid == d].index))] for d in days}
if a.voltaware:
    LFday = {d: ld_ml[pd.DatetimeIndex(dayid[dayid == d].index)].values for d in days}
    YFday = {d: KWP * pv_ml[pd.DatetimeIndex(dayid[dayid == d].index)].values for d in days}
pv_fac = np.ones(N_HOME)
if a.het:
    rh = np.random.default_rng(5)
    pv_fac = rh.uniform(2.0, 6.0, N_HOME) / KWP * rh.uniform(0.75, 1.0, N_HOME)

R_path = np.zeros(net.n)
for i in range(1, net.n): R_path[i] = R_path[net.par[i]] + net.z[i].real

def common_resistance(buses):
    anc = []
    for b in buses:
        s, i = set(), int(b)
        while i >= 0: s.add(i); i = net.par[i]
        anc.append(s)
    M = np.zeros((len(buses), len(buses)))
    for p in range(len(buses)):
        for q in range(p, len(buses)):
            M[p, q] = M[q, p] = max(R_path[i] for i in anc[p] & anc[q])
    return M

def voltaware_block(blk, pvC, flCs):
    buses = net.loadIdx[flCs]; Rc = common_resistance(buses); sens = np.diag(Rc) / net.Sbase
    order = np.argsort(-np.diag(Rc))
    Ps, Qs = [], []
    for d in blk:
        Lf = np.repeat(LFday[d][:, None], N_HOME, 1); PVf = np.zeros_like(Lf); PVf[:, pvC] = YFday[d][:, None]
        Ps.append(Lf - PVf); Qs.append(tanphi * Lf)
    P, Q = np.vstack(Ps), np.vstack(Qs)
    x = (P.T + 1j * Q.T) / net.Sbase; S = np.zeros((net.n, P.shape[0]), complex); np.add.at(S, net.loadIdx, x)
    V = np.abs(bfs_batch(net.par, net.z, S, net.V0)[0])[buses].T
    out = {}
    for j, d in enumerate(blk):
        v = V[48 * j:48 * j + 48].copy(); t = Tday[d]; allowed = (t >= W0) & (t + 0.5 <= W1)
        F = np.zeros((48, len(buses)))
        for k in order:
            F[:, k] = waterfill(-v[:, k] / sens[k], allowed, E_DEV, P_MAX)
            v -= np.outer(F[:, k], Rc[k]) / net.Sbase
        out[d] = F
    return out

rows = []; t0 = time.time()
for v0 in a.v0:
    net.V0 = v0
    for seed in range(a.seeds):
        order = np.random.default_rng(100 + seed).permutation(N_HOME)
        flCs = np.sort(np.random.default_rng(200 + seed).choice(N_HOME, nFlex, replace=False)) if a.flexrandom else np.asarray(flC)
        for p in pens:
            nPV = int(round(p / 100 * N_HOME))
            if nPV == 0 and seed > 0 and not a.flexrandom: continue
            pvC = np.sort(order[:nPV])
            for s in range(0, len(days), 20):
                blk = days[s:s + 20]; Ps, meta = [], []
                va = voltaware_block(blk, pvC, flCs) if a.voltaware else None
                for d in blk:
                    L = Lday[d]; PV = np.zeros_like(L); PV[:, pvC] = Yday[d][:, None] * pv_fac[pvC]
                    for c in CASES:
                        F = np.zeros_like(L)
                        if c == "ML_Volt": F[:, flCs] = va[d]
                        else: F[:, flCs] = (sched[(nPV, d)][c] / nFlex)[:, None]
                        Ps.append(np.c_[L + F - PV, tanphi * (L + F)]); meta.append((d, c))
                A = np.vstack(Ps); r = run_steps(net, A[:, :N_HOME], A[:, N_HOME:], vLo, vHi)
                for j, (d, c) in enumerate(meta):
                    sl = slice(48 * j, 48 * j + 48); Ptr = r["Ptr"][sl]
                    rows.append(dict(V0=v0, zscale=a.zscale, seed=0 if (nPV == 0 and not a.flexrandom) else seed, pen=p, day=d, case=c,
                                     overV_h=0.5 * (r["nHigh"][sl] > 0).sum(), underV_h=0.5 * ((r["nOver"][sl] - r["nHigh"][sl]) > 0).sum(),
                                     maxV_pu=r["Vmax"][sl].max(), minV_pu=r["Vmin"][sl].min(),
                                     export_kWh=0.5 * np.clip(-Ptr, 0, None).sum(), revflow_h=0.5 * (Ptr < -0.5).sum(),
                                     peak_import_kW=Ptr.max(), loss_kWh=0.5 * r["loss"][sl].sum(), maxXfmr_pct=r["Xfmr"][sl].max()))
        print(f"V0={v0} seed={seed} done  ({time.time()-t0:.0f}s)", flush=True)
D = pd.DataFrame(rows)
if not a.flexrandom:
    z = D[D.pen == 0]; D = pd.concat([D[D.pen > 0]] + [z.assign(seed=s) for s in range(a.seeds)], ignore_index=True)
D.to_csv(f"hosting_capacity_daily_{tag}.csv", index=False)

D["overV"] = D.overV_h > 0
G = D.groupby(["V0", "seed", "pen", "case"]).agg(days_overV_pct=("overV", lambda x: 100 * x.mean()), overV_h=("overV_h", "mean"),
        maxV_pu=("maxV_pu", "max"), export_kWh=("export_kWh", "mean"), revflow_h=("revflow_h", "mean"), peak_import_kW=("peak_import_kW", "mean"),
        loss_kWh=("loss_kWh", "mean"), maxXfmr_pct=("maxXfmr_pct", "max"), underV_days_pct=("underV_h", lambda x: 100 * (x > 0).mean())).reset_index()
G.to_csv(f"hosting_capacity_curves_{tag}.csv", index=False)

def hc(curve, thr):
    best = None
    for p, v in curve.sort_values("pen")[["pen", "days_overV_pct"]].itertuples(index=False):
        if v <= thr + 1e-9: best = p
        else: break
    return best if best is not None else -1
out, per_seed = [], []
for v0 in a.v0:
    for c in CASES:
        for thr in (0, 1, 5):
            vals = [hc(G[(G.V0 == v0) & (G.case == c) & (G.seed == s)], thr) for s in range(a.seeds)]
            per_seed += [dict(V0=v0, case=c, threshold_pct_days=thr, seed=s, HC=v) for s, v in enumerate(vals)]
            out.append(dict(V0=v0, zscale=a.zscale, case=c, threshold_pct_days=thr, HC_mean_pct=np.mean(vals),
                            HC_min=min(vals), HC_max=max(vals), HC_sd=np.std(vals, ddof=1) if len(vals) > 1 else 0.0, n_seeds=len(vals)))
HC = pd.DataFrame(out); HC.to_csv(f"hosting_capacity_summary_{tag}.csv", index=False)
PS = pd.DataFrame(per_seed); PS.to_csv(f"hosting_capacity_perseed_{tag}.csv", index=False)
print("\nHOSTING CAPACITY (% of homes with PV; mean over placements, range in brackets; -1 = violating with no PV)")
for thr in (0, 5):
    print(f"\n-- at most {thr}% of days with any over-voltage --")
    H2 = HC[HC.threshold_pct_days == thr].copy()
    H2["txt"] = [f"{m:5.1f} ({lo:g}-{hi:g})" for m, lo, hi in zip(H2.HC_mean_pct, H2.HC_min, H2.HC_max)]
    print(H2.pivot(index="case", columns="V0", values="txt").reindex(CASES).to_string())

def paired(c1, c2, thr):
    res = []
    for v0 in a.v0:
        x = PS[(PS.V0 == v0) & (PS.case == c1) & (PS.threshold_pct_days == thr)].set_index("seed").HC
        y = PS[(PS.V0 == v0) & (PS.case == c2) & (PS.threshold_pct_days == thr)].set_index("seed").HC
        res.append(dict(V0=v0, compare=f"{c1} vs {c2}", threshold_pct_days=thr, wins=int((x > y).sum()), ties=int((x == y).sum()),
                        losses=int((x < y).sum()), mean_gain_pts=float((x - y).mean())))
    return res
pairs = [("ML", "NoFlex"), ("ML", "Persistence"), ("Perfect", "ML")] + ([("ML_Volt", "ML")] if a.voltaware else [])
PR = pd.DataFrame([r for c1, c2 in pairs for thr in (0, 5) for r in paired(c1, c2, thr)])
PR.to_csv(f"hosting_capacity_paired_{tag}.csv", index=False)
print("\nPAIRED COMPARISON (same PV placements): wins / ties / losses, mean gain in percentage points")
print(PR.to_string(index=False))

col = {"NoFlex": "#555555", "Uncontrolled": "#d95f02", "Persistence": "#e6ab02", "ML": "#7570b3", "Perfect": "#1b9e77", "ML_Volt": "#e7298a"}
fig, ax = plt.subplots(1, len(a.v0), figsize=(5.2 * len(a.v0), 4.2), squeeze=False)
for k, v0 in enumerate(a.v0):
    for c in CASES:
        g = G[(G.V0 == v0) & (G.case == c)].groupby("pen").days_overV_pct
        m, lo, hi = g.mean(), g.min(), g.max()
        ax[0][k].plot(m.index, m.values, "--" if c == "NoFlex" else "-", color=col[c], lw=1.8, label=c)
        if a.seeds > 1 and c in ("NoFlex", "ML"): ax[0][k].fill_between(m.index, lo.values, hi.values, color=col[c], alpha=0.15)
    ax[0][k].axhline(5, color="r", ls=":", lw=1); ax[0][k].set_title(f"Source voltage {v0:g} pu", fontsize=10)
    ax[0][k].set_xlabel("PV penetration (% of homes)"); ax[0][k].grid(alpha=0.3)
ax[0][0].set_ylabel("Days with any bus > 253 V (%)"); ax[0][0].legend(frameon=False, fontsize=8)
fig.suptitle(f"Over-voltage vs PV penetration ({tag}; band = spread over PV placements)", fontsize=10)
fig.tight_layout(); fig.savefig(f"fig_hosting_overvoltage_{tag}.png", dpi=170); plt.close(fig)

fig, ax = plt.subplots(1, 2, figsize=(11, 4.2)); w = 0.8 / len(a.v0)
for k, v0 in enumerate(a.v0):
    h = HC[(HC.V0 == v0) & (HC.threshold_pct_days == 5)].set_index("case").reindex(CASES)
    ax[0].bar(np.arange(len(CASES)) + k * w, h.HC_mean_pct.clip(lower=0), w, label=f"{v0:g} pu",
              yerr=[h.HC_mean_pct - h.HC_min, h.HC_max - h.HC_mean_pct], capsize=2)
ax[0].set_xticks(np.arange(len(CASES)) + w * (len(a.v0) - 1) / 2); ax[0].set_xticklabels(CASES, fontsize=8)
ax[0].set_ylabel("Hosting capacity (% homes with PV)"); ax[0].set_title("HC: <= 5 % of days with over-voltage", fontsize=10); ax[0].legend(frameon=False); ax[0].grid(axis="y", alpha=0.3)
v0 = a.v0[0]
for c in CASES:
    if c == "Uncontrolled": continue
    m = G[(G.V0 == v0) & (G.case == c)].groupby("pen").export_kWh.mean(); ax[1].plot(m.index, m.values, "--" if c == "NoFlex" else "-", color=col[c], label=c)
ax[1].set_xlabel("PV penetration (% of homes)"); ax[1].set_ylabel("Mean daily export to grid (kWh)"); ax[1].grid(alpha=0.3); ax[1].legend(frameon=False, fontsize=8)
ax[1].set_title("Energy exported through the transformer", fontsize=10)
fig.tight_layout(); fig.savefig(f"fig_hosting_capacity_{tag}.png", dpi=170); plt.close(fig)
print(f"\nwrote hosting_capacity_*_{tag}.csv and fig_hosting_*_{tag}.png  ({time.time()-t0:.0f}s)")
