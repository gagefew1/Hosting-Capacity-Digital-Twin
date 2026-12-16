function out = run_day(parent, zPU, loadIdx, n, V0, Sbase_kVA, P30, Q30, PV30, vLo, vHi)
vPh = 416/sqrt(3);
if nargin < 10 || isempty(vLo), vLo = 216.2/vPh; end
if nargin < 11 || isempty(vHi), vHi = 253/vPh;   end
nT = size(P30, 1);
out.Vmax = zeros(nT,1);  out.Vmin = out.Vmax;  out.Ptr = out.Vmax;
out.Xfmr = out.Vmax;     out.nOver = out.Vmax;  out.loss = out.Vmax;
out.Vabs = zeros(n, nT);
for t = 1:nT
    x = ((P30(t,:) - PV30(t,:)).' + 1i*Q30(t,:).') / Sbase_kVA;
    S = accumarray(loadIdx, real(x), [n 1]) + 1i*accumarray(loadIdx, imag(x), [n 1]);
    res = bfs_powerflow(parent, zPU, S, 1e-8, 100, V0);
    out.Vabs(:,t) = abs(res.V);
    Vm = abs(res.V(2:end));
    out.Vmax(t) = max(Vm);   out.Vmin(t) = min(Vm);
    out.Ptr(t)  = real(res.Sbr(2)) * Sbase_kVA;
    out.Xfmr(t) = 100 * abs(res.Sbr(2));
    out.nOver(t) = nnz(Vm > vHi | Vm < vLo);
    out.loss(t) = res.loss * Sbase_kVA;
end
end