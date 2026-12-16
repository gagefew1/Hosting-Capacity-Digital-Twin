import sys, os, pathlib
_H = pathlib.Path(__file__).resolve().parent; os.chdir(_H)
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt

TAGS = [("z1", "benchmark feeder (x1)"), ("z1p5", "weaker feeder (x1.5 impedance)"), ("z2", "weakest feeder (x2 impedance)")]
col = {"No scheduling": "#444444", "Persistence": "#e6ab02", "ML": "#7570b3", "Perfect": "#1b9e77", "ML voltage-aware": "#e7298a"}
curves = {t: pd.read_csv(f"hosting_capacity_curves_{t}.csv") for t, _ in TAGS if os.path.exists(f"hosting_capacity_curves_{t}.csv")}
summ = {t: pd.read_csv(f"hosting_capacity_summary_{t}.csv") for t, _ in TAGS if os.path.exists(f"hosting_capacity_summary_{t}.csv")}
label = dict(TAGS)

panels = []
for t, G in curves.items():
    for v0 in sorted(G.V0.unique(), reverse=True): panels.append((t, v0, G[G.V0 == v0]))
n = len(panels); nc = 2; nr = int(np.ceil(n / nc))
fig, axs = plt.subplots(nr, nc, figsize=(10.5, 3.9 * nr), squeeze=False, sharey=False)
for ax in axs.ravel()[n:]: ax.axis("off")
for k, (t, v0, G) in enumerate(panels):
    ax = axs.ravel()[k]
    for name, c in (("No scheduling", "NoFlex"), ("Persistence", "Persistence"), ("ML", "ML"), ("Perfect", "Perfect"), ("ML voltage-aware", "ML_Volt")):
        if c not in set(G.case): continue
        g = G[G.case == c].groupby("pen").days_overV_pct; m = g.mean()
        ax.plot(m.index, m.values, color=col[name], lw=2.2 if c == "NoFlex" else 1.8, ls="-", label=name, zorder=3 if c == "ML" else 2)
        if c in ("NoFlex", "ML") and g.min().ne(g.max()).any(): ax.fill_between(m.index, g.min().values, g.max().values, color=col[name], alpha=0.15)
    ax.axhline(5, color="r", ls=":", lw=1); ax.set_title(f"{label[t]}, source {v0:g} pu", fontsize=9.5); ax.grid(alpha=0.3)
    if k % nc == 0: ax.set_ylabel("Days with any bus > 253 V (%)")
    if k >= n - nc: ax.set_xlabel("PV penetration (% of homes, 4 kWp each)")
axs[0][0].legend(frameon=False, fontsize=8, loc="upper left")
fig.suptitle("Over-voltage days vs PV penetration (dotted: 5 % of days; band: spread over PV placements)", fontsize=10.5)
fig.tight_layout(); fig.savefig("fig_report_hosting_overvoltage.png", dpi=200); plt.close(fig)

cases = ["NoFlex", "Persistence", "ML", "Perfect"]; names = ["No flexible\nscheduling", "Persistence\nforecast", "ML\nforecast", "Perfect\nforecast"]
cc = ["#444444", "#e6ab02", "#7570b3", "#1b9e77"]
if all("ML_Volt" in set(S.case) for S in summ.values()):
    cases.append("ML_Volt"); names.append("ML voltage-\naware"); cc.append("#e7298a")
nseed = min(int(S.n_seeds.min()) for S in summ.values()) if all("n_seeds" in S for S in summ.values()) else 3
groups = []
for t, S in summ.items():
    for v0 in sorted(S.V0.unique(), reverse=True): groups.append((t, v0, S[S.V0 == v0]))
fig, axs = plt.subplots(1, 2, figsize=(11.5, 4.3), sharey=True)
for ax, thr, ttl in ((axs[0], 0, "Strict: no day with over-voltage"), (axs[1], 5, "Relaxed: at most 5 % of days")):
    w = 0.8 / len(cases)
    for j, c in enumerate(cases):
        y = [g[(g.case == c) & (g.threshold_pct_days == thr)].iloc[0] for _, _, g in groups]
        ax.bar(np.arange(len(groups)) + j * w, [r.HC_mean_pct for r in y], w, color=cc[j], label=names[j].replace("\n", " "),
               yerr=[[r.HC_mean_pct - r.HC_min for r in y], [r.HC_max - r.HC_mean_pct for r in y]], capsize=2)
    ax.set_xticks(np.arange(len(groups)) + 0.4 - w / 2); ax.set_xticklabels([f"{label[t].split(' (')[0].replace(' feeder','')}\n{v0:g} pu" for t, v0, _ in groups], fontsize=8)
    ax.set_title(ttl, fontsize=10); ax.grid(axis="y", alpha=0.3); ax.set_ylim(0, 108)
axs[0].set_ylabel("Hosting capacity (% of homes with 4 kWp PV)"); axs[1].legend(frameon=False, fontsize=8, loc="upper right")
fig.text(0.5, 0.005, f"100 % = largest level tested (a lower bound); error bars: spread over {nseed} PV placements", ha="center", fontsize=8)
fig.tight_layout(rect=(0, 0.03, 1, 1)); fig.savefig("fig_report_hosting_capacity.png", dpi=200); plt.close(fig)
print("wrote fig_report_hosting_overvoltage.png and fig_report_hosting_capacity.png from", list(curves))
