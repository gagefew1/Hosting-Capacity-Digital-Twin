#Automatic checking for core maths in the system
import sys, pathlib, numpy as np
ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "Twin Validation"))
from twin_py import bfs_batch
#matching two-bus case by repeating voltage equation
def test_two_bus_matches_analytic():
    par = np.array([-1, 0]); z = np.array([0, 0.01 + 0.02j]); S = np.array([[0], [0.5 + 0j]])
    V, I, Sbr, loss, it = bfs_batch(par, z, S, 1.0)
    v = 1.0 + 0j
    for _ in range(200): v = 1.0 - z[1] * np.conj(0.5 / v)
    assert abs(V[1, 0] - v) < 1e-8
#solar export must push voltage above 1
def test_export_raises_voltage():
    par = np.array([-1, 0]); z = np.array([0, 0.01 + 0.02j]); S = np.array([[0], [-0.5 + 0j]])
    V, *_ = bfs_batch(par, z, S, 1.0)
    assert abs(V[1, 0]) > 1.0
# copy of scheduler
def waterfill(N, allowed, E, Pcap):
    lo, hi = np.nanmin(N[allowed]), np.nanmax(N[allowed]) + Pcap
    for _ in range(80):
        lam = 0.5 * (lo + hi); F = np.where(allowed, np.clip(lam - N, 0, Pcap), 0.0)
        if 0.5 * F.sum() < E: lo = lam
        else: hi = lam
    F = np.where(allowed, np.clip(0.5 * (lo + hi) - N, 0, Pcap), 0.0)
    return F * (E / (0.5 * F.sum()))
# waterfilling criteria (all energy delivered, ntg outside window, repect cap,fill lowest net load first)
def test_waterfill_energy_window_and_cap():
    from config import E_DEV, P_MAX
    E, Pcap = 28 * E_DEV, 28 * P_MAX
    N = np.r_[np.full(16, 10.0), np.linspace(-30, 10, 16), np.full(16, 20.0)]
    allowed = np.zeros(48, bool); allowed[14:42] = True
    F = waterfill(N, allowed, E, Pcap)
    assert abs(0.5 * F.sum() - E) < 1e-6
    assert F[~allowed].max() == 0
    assert F.max() <= Pcap * 1.001
    assert F[N.argmin()] >= F[allowed].min()
