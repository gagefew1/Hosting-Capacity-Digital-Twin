import os, sys, pathlib
import numpy as np, scipy.io as sio

class Network:
    def __init__(self, path=None, V0=None):
        if path is None:
            import sys, pathlib
            for _p in pathlib.Path(__file__).resolve().parents:
                if (_p / 'project_paths.py').exists(): sys.path.insert(0, str(_p)); break
            from project_paths import find; path = find('network.mat')
        m = sio.loadmat(path, squeeze_me=True)
        self.par = m["parent"].astype(int) - 1; self.par[0] = -1
        self.z = np.asarray(m["zPU"], complex); self.loadIdx = m["loadIdx"].astype(int) - 1
        self.n = int(m["n"]); self.V0 = float(m["V0"]) if V0 is None else V0; self.Sbase = float(m["Sbase_kVA"])
        assert np.all(self.par[1:] < np.arange(1, self.n)), "buses must be ordered parent < child"

def bfs_batch(par, z, S, V0, tol=1e-8, maxit=100):
    n, T = S.shape
    V = np.full((n, T), V0, complex)
    def back(Iload):
        I = Iload.copy()
        for i in range(n - 1, 0, -1): I[par[i]] += I[i]
        return I
    for k in range(maxit):
        I = back(np.conj(S / V)); Vn = V.copy(); Vn[0] = V0
        for i in range(1, n): Vn[i] = Vn[par[i]] - z[i] * I[i]
        if np.isnan(Vn).any(): raise ValueError("NaN voltages")
        err = np.abs(Vn - V).max(); V = Vn
        if err < tol: break
    I = back(np.conj(S / V))
    Sbr = np.zeros((n, T), complex); Sbr[0] = V[0] * np.conj(I[0])
    for i in range(1, n): Sbr[i] = V[par[i]] * np.conj(I[i])
    loss = (z[1:].real[:, None] * np.abs(I[1:]) ** 2).sum(0)
    return V, I, Sbr, loss, k + 1

def run_steps(net, Pnet_kW, Q_kW, vLo, vHi):
    T = Pnet_kW.shape[0]
    x = (Pnet_kW.T + 1j * Q_kW.T) / net.Sbase
    S = np.zeros((net.n, T), complex)
    np.add.at(S, net.loadIdx, x)
    V, I, Sbr, loss, it = bfs_batch(net.par, net.z, S, net.V0)
    Vm = np.abs(V[1:])
    return dict(Ptr=Sbr[1].real * net.Sbase, Vmax=Vm.max(0), Vmin=Vm.min(0), nOver=((Vm > vHi) | (Vm < vLo)).sum(0),
                nHigh=(Vm > vHi).sum(0), loss=loss * net.Sbase, Xfmr=100 * np.abs(Sbr[1]), iters=it)
