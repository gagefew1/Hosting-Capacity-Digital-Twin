function res = bfs_powerflow(par, z, S, tol, maxIter, V0)

if nargin < 4 || isempty(tol),     tol = 1e-8;  end
if nargin < 5 || isempty(maxIter), maxIter = 100; end
if nargin < 6 || isempty(V0),      V0 = 1;      end

par = par(:);  z = z(:);  S = S(:);
n = numel(par);
assert(numel(z) == n && numel(S) == n, 'par, z and S must have equal length.');
assert(par(1) == 0 && all(par(2:n) >= 1 & par(2:n) < (2:n)'), ...
    'Order buses so every parent index is smaller than its child (use radial_order).');

V = V0 * ones(n, 1);
converged = false;
for k = 1:maxIter
    Ibr = sweep_back(par, conj(S ./ V));
    Vnew = V;  Vnew(1) = V0;
    for i = 2:n
        Vnew(i) = Vnew(par(i)) - z(i) * Ibr(i);
    end
    if any(isnan(Vnew))
        error('bfs_powerflow:nan', 'NaN voltages: check z and S for NaN values.');
    end
    err = max(abs(Vnew - V));
    V = Vnew;
    if err < tol, converged = true; break; end
end

Ibr = sweep_back(par, conj(S ./ V));
Sbr = zeros(n, 1);
Sbr(1) = V(1) * conj(Ibr(1));
for i = 2:n
    Sbr(i) = V(par(i)) * conj(Ibr(i));
end

res.V = V;  res.Ibr = Ibr;  res.Sbr = Sbr;
res.loss = sum(real(z(2:n)) .* abs(Ibr(2:n)).^2);
res.iter = k;  res.converged = converged;
end

function Ibr = sweep_back(par, Iload)
Ibr = Iload;
for i = numel(par):-1:2
    Ibr(par(i)) = Ibr(par(i)) + Ibr(i);
end
end