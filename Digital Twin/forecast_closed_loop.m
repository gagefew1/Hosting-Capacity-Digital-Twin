clear; clc;
here = fileparts(mfilename('fullpath')); addpath(here);
load(fullfile(here,'network.mat'));
root  = fullfile(here,'twin_inputs');
days  = {'2024-06-02','2024-07-25','2024-05-29','2024-05-20','2025-01-15'};
cases = {'NoFlex','Persistence','ML','Perfect'};
tanphi = tan(acos(0.95));
vPh = 416/sqrt(3);  vHi = 253/vPh;  vLo = 216.2/vPh;
nLoad = numel(loadIdx);
opts = detectImportOptions(fullfile(root, 'python_reference.csv'));
opts = setvartype(opts, {'day','scenario'}, 'string');
ref  = readtable(fullfile(root, 'python_reference.csv'), opts);

rows = cell(0, 11);
for d = 1:numel(days)
    L  = readmatrix(fullfile(root, ['day_' days{d}], 'load_kW.csv'));
    PV = readmatrix(fullfile(root, ['day_' days{d}], 'pv_kW.csv'));
    if size(L,2) ~= nLoad || size(L,1) ~= 48
        error('Expected 48 x %d matrices (network has %d loads), got %d x %d.', nLoad, nLoad, size(L,1), size(L,2));
    end
    for c = 1:numel(cases)
        F   = readmatrix(fullfile(root, ['day_' days{d}], ['F_' cases{c} '.csv']));
        P30 = L + F;   Q30 = tanphi * P30;
        o   = run_day(parent, zPU, loadIdx, n, V0, Sbase_kVA, P30, Q30, PV, vLo, vHi);
        Vb  = o.Vabs(2:end, :);
        k   = (ref.day == string(days{d})) & (ref.scenario == string(cases{c}));
        rows(end+1, :) = {days{d}, cases{c}, 0.5*nnz(o.Ptr < -0.5), 0.5*sum(max(-o.Ptr, 0)), max(o.Ptr), ...
                          max(o.Vmax), nnz(o.nOver > 0), nnz(Vb > vHi | Vb < vLo), 0.5*sum(o.loss), ...
                          max(o.Xfmr), ref.export_kWh(k)};
    end
end
T = cell2table(rows, 'VariableNames', {'day','scenario','revFlow_h','export_kWh','peakImport_kW','maxV_pu', ...
    'violIntervals','violBusIntervals','losses_kWh','maxXfmr_pct','pyExport_kWh'});
disp(T);
fprintf('UK limits in pu: %.4f to %.4f\n', vLo, vHi);
fprintf('Cross-check: export_kWh (twin, includes losses) should be close to pyExport_kWh (aggregate, no losses).\n');
writetable(T, fullfile(here,'closed_loop_twin_results.csv'));
save(fullfile(here,'closed_loop_twin_results.mat'), 'T');

d = 1;  L = readmatrix(fullfile(root, ['day_' days{d}], 'load_kW.csv'));  PV = readmatrix(fullfile(root, ['day_' days{d}], 'pv_kW.csv'));
figure('Position',[100 100 900 650]); tod = (1:48)'*0.5; ls = {'--','-','-','-'};
for c = 1:numel(cases)
    F = readmatrix(fullfile(root, ['day_' days{d}], ['F_' cases{c} '.csv']));  P30 = L + F;
    o = run_day(parent, zPU, loadIdx, n, V0, Sbase_kVA, P30, tanphi*P30, PV, vLo, vHi);
    subplot(2,1,1); plot(tod, o.Ptr, ls{c}, 'LineWidth', 1.5); hold on;
    subplot(2,1,2); plot(tod, o.Vmax, ls{c}, 'LineWidth', 1.5); hold on;
end
subplot(2,1,1); yline(0,'k:'); grid on; ylabel('Transformer P (kW)'); legend(cases, 'Location','eastoutside'); title(['Day ' days{d} ': transformer power (negative = export)']);
subplot(2,1,2); yline(vHi,'r--'); grid on; ylabel('Max |V| (pu)'); xlabel('Hour (UTC), period end'); title('Maximum voltage vs UK upper limit');
exportgraphics(gcf, fullfile(here,'fig_twin_matlab_day.png'), 'Resolution', 200);
