addpath(fullfile(fileparts(mfilename('fullpath')), '..', 'Digital Twin'));
par = [0; 1; 2; 2];
z   = [0; 0.02+0.04i; 0.03+0.05i; 0.025+0.03i];

S1 = [0; 0.10+0.04i; 0.20+0.08i; 0.15+0.05i];
r1 = bfs_powerflow(par, z, S1);
assert(r1.converged);
assert(max(abs(abs(r1.V).' - [1 0.98365 0.97335 0.97828])) < 1e-5, 'Case 1 voltages wrong');
assert(abs(r1.loss - 0.006968) < 1e-6, 'Case 1 loss wrong');

S2 = S1;  S2(3) = -0.15 + 0.08i;
r2 = bfs_powerflow(par, z, S2);
assert(max(abs(abs(r2.V).' - [1 0.99100 0.99145 0.98567])) < 1e-5, 'Case 2 voltages wrong');
assert(real(r2.Sbr(3)) < 0, 'Reverse power flow on branch 2->3 not detected');
assert(abs(r2.V(3)) > abs(r2.V(2)), 'Voltage rise at PV bus not reproduced');

disp('bfs_powerflow: all toy tests passed.');
fprintf('Case 1 |V| = %s\n', mat2str(abs(r1.V).', 5));
fprintf('Case 2 |V| = %s  (bus 3 higher than bus 2: PV voltage rise)\n', mat2str(abs(r2.V).', 5));
