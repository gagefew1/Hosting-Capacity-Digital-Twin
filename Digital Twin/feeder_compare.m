function feeder_compare(day, caseA, caseB, V0)

here = fileparts(mfilename('fullpath')); addpath(here);
N    = load(fullfile(here, 'network.mat'));
yearFile = fullfile(here, 'twin_inputs', 'year_inputs_pen60.mat');
if ~isfile(yearFile)
    error('%s', ['twin_inputs/year_inputs_pen60.mat not found. In PowerShell, from the Project folder, run:  ' ...
                 'python Scheduler/export_year_for_viewer.py']);
end
Y = load(yearFile);
dayList  = cellstr(Y.days);
hasFc    = isfield(Y, 'fc_pv_ml');
dayLabels = arrayfun(@(k) sprintf('%s  (export %3.0f kWh)', dayList{k}, Y.export_NoFlex(k)), 1:numel(dayList), 'UniformOutput', false);
caseList = {'NoFlex', 'Persistence', 'ML', 'Perfect'};
v0List   = [1.05 1.04 1.03];
if nargin < 1 || isempty(day),   day = '2024-06-02'; end
if nargin < 2 || isempty(caseA), caseA = 'NoFlex'; end
if nargin < 3 || isempty(caseB), caseB = 'ML'; end
if nargin < 4 || isempty(V0),    V0 = N.V0; end
iDay = find(strcmp(dayList, day), 1);  if isempty(iDay), iDay = 1; end

pvC = double(Y.pvCust(:));  flC = double(Y.flexCust(:));
nH  = numel(N.loadIdx);  isPV = false(nH, 1); isPV(pvC) = true;  isFl = false(nH, 1); isFl(flC) = true;
vPh = 416/sqrt(3);  vHi = 253/vPh;  vLo = 216.2/vPh;  tanphi = tan(acos(0.95));
cA = [0.30 0.30 0.30];  cB = [0.46 0.44 0.70];

xy = busXY(N, here);  span = max(xy) - min(xy);  d0 = 0.012 * max(span);
xyH = xy(N.loadIdx, :);  br = find(N.parent > 0);  src = find(N.parent == 0, 1);

scr = get(0, 'ScreenSize');  fw = min(1500, scr(3) - 40);  fh = min(860, scr(4) - 110);
fig = figure('Name', 'LV feeder digital shadow - side-by-side replay', 'Color', 'w', ...
             'Position', [20 50 fw fh], 'CloseRequestFcn', @onClose);
M(1) = makeMap([0.005 0.37 0.40 0.52]);
M(2) = makeMap([0.405 0.37 0.40 0.52]);
cbV = colorbar(M(1).ax, 'Location', 'southoutside');  cbV.Label.String = 'Cable voltage (pu)';
cbD = colorbar(M(2).ax, 'Location', 'southoutside');  cbD.Visible = 'off';
cbD.Units = 'normalized';

lg(1) = scatter(M(2).ax, nan, nan, 60, [0.3 0.5 0.9], 's', 'filled', 'MarkerEdgeColor', 'k');
lg(2) = scatter(M(2).ax, nan, nan, 60, [0.95 0.5 0.1], 's', 'filled', 'MarkerEdgeColor', 'k');
lg(3) = scatter(M(2).ax, nan, nan, 40, [1 0.8 0], '^', 'filled');
lg(4) = scatter(M(2).ax, nan, nan, 40, [0.85 0 0.75], 'o', 'filled');
lg(5) = scatter(M(2).ax, nan, nan, 60, [1 1 1], 's', 'MarkerEdgeColor', 'r', 'LineWidth', 2);
lg(6) = plot(M(2).ax, nan, nan, 'ks', 'MarkerFaceColor', 'k', 'MarkerSize', 9);
lgd = legend(M(2).ax, lg, {'Importing', 'Exporting', 'Rooftop PV', 'Flexible device (filled = on)', 'Above 253 V', 'Substation'}, ...
       'Box', 'off', 'FontSize', 8, 'NumColumns', 3);
lgd.Units = 'normalized';  lgd.Position = [0.43 0.295 0.36 0.05];

axP = axes(fig, 'Position', [0.045 0.06 0.24 0.20]); hold(axP, 'on'); grid(axP, 'on'); xlim(axP, [0 24]);
ylabel(axP, 'Transformer P (kW)'); xlabel(axP, 'Hour (UTC)');
axV = axes(fig, 'Position', [0.33 0.06 0.24 0.20]);  hold(axV, 'on'); grid(axV, 'on'); xlim(axV, [0 24]);
ylabel(axV, 'Highest voltage (pu)'); xlabel(axV, 'Hour (UTC)');
axF = axes(fig, 'Position', [0.615 0.06 0.19 0.20]); hold(axF, 'on'); grid(axF, 'on'); xlim(axF, [0 24]);
ylabel(axF, 'Community power (kW)'); xlabel(axF, 'Hour (UTC)');

x0 = 0.815; w = 0.18;
lbl = @(y, s) uicontrol(fig, 'Style', 'text', 'Units', 'normalized', 'Position', [x0 y 0.05 0.025], 'String', s, ...
                        'BackgroundColor', 'w', 'HorizontalAlignment', 'left');
lbl(0.945, 'Day');
uDay = uicontrol(fig, 'Style', 'popupmenu', 'Units', 'normalized', 'Position', [x0 + 0.03 0.945 w - 0.03 0.03], ...
                 'String', dayLabels, 'Value', iDay, 'Callback', @onReload);
lbl(0.905, 'Left');
uA = uicontrol(fig, 'Style', 'popupmenu', 'Units', 'normalized', 'Position', [x0 + 0.03 0.905 0.06 0.03], ...
               'String', caseList, 'Value', max(1, find(strcmp(caseList, caseA))), 'Callback', @onReload);
uicontrol(fig, 'Style', 'text', 'Units', 'normalized', 'Position', [x0 + 0.095 0.905 0.025 0.025], 'String', 'Right', 'BackgroundColor', 'w');
uB = uicontrol(fig, 'Style', 'popupmenu', 'Units', 'normalized', 'Position', [x0 + 0.12 0.905 0.06 0.03], ...
               'String', caseList, 'Value', max(1, find(strcmp(caseList, caseB))), 'Callback', @onReload);
lbl(0.865, 'Source');
[~, iv] = min(abs(v0List - V0));
uV0 = uicontrol(fig, 'Style', 'popupmenu', 'Units', 'normalized', 'Position', [x0 + 0.03 0.865 0.06 0.03], ...
                'String', arrayfun(@(v) sprintf('%.2f pu', v), v0List, 'UniformOutput', false), 'Value', iv, 'Callback', @onReload);
uDiff = uicontrol(fig, 'Style', 'checkbox', 'Units', 'normalized', 'Position', [x0 + 0.095 0.865 0.085 0.03], ...
                  'String', 'Show difference', 'BackgroundColor', 'w', 'Callback', @onDiff);
uSlider = uicontrol(fig, 'Style', 'slider', 'Units', 'normalized', 'Position', [x0 0.825 w 0.025], 'Min', 1, 'Max', 48, ...
                    'Value', 24, 'SliderStep', [1/47 4/47], 'Callback', @(s, ~) showStep(round(s.Value)));
uPlay = uicontrol(fig, 'Style', 'togglebutton', 'Units', 'normalized', 'Position', [x0 0.785 0.055 0.032], 'String', 'Play', 'Callback', @onPlay);
uSpeed = uicontrol(fig, 'Style', 'popupmenu', 'Units', 'normalized', 'Position', [x0 + 0.06 0.785 0.055 0.032], ...
                   'String', {'slow', 'normal', 'fast'}, 'Value', 2);
uicontrol(fig, 'Style', 'pushbutton', 'Units', 'normalized', 'Position', [x0 + 0.12 0.785 0.06 0.032], 'String', 'Save MP4', 'Callback', @onVideo);
uBadge = uicontrol(fig, 'Style', 'text', 'Units', 'normalized', 'Position', [x0 0.675 w 0.10], 'BackgroundColor', [1 0.97 0.85], ...
                   'HorizontalAlignment', 'left', 'FontSize', 9, 'FontWeight', 'bold', 'String', '');
uInfo = uicontrol(fig, 'Style', 'text', 'Units', 'normalized', 'Position', [x0 0.06 w 0.605], 'BackgroundColor', [0.97 0.97 0.97], ...
                  'HorizontalAlignment', 'left', 'FontName', 'Consolas', 'FontSize', 9, 'String', '');

hSgt = annotation(fig, 'textbox', [0.005 0.95 0.80 0.045], 'String', '', 'EdgeColor', 'none', 'FontSize', 13, ...
                  'FontWeight', 'bold', 'HorizontalAlignment', 'center');
D = struct();  tNow = 24;  selHouse = [];  playing = false;  cur = gobjects(0);
onReload();

    function m = makeMap(pos)
        m.ax = axes(fig, 'Position', pos); hold(m.ax, 'on'); axis(m.ax, 'equal'); axis(m.ax, 'off');
        m.cab = patch(m.ax, 'Faces', [N.parent(br) br], 'Vertices', xy, 'FaceVertexCData', V0 * ones(N.n, 1), ...
                      'EdgeColor', 'interp', 'FaceColor', 'none', 'LineWidth', 1.5);
        m.house = scatter(m.ax, xyH(:,1), xyH(:,2), 40*ones(nH,1), repmat([0.3 0.5 0.9], nH, 1), 's', 'filled', ...
                          'MarkerEdgeColor', [0.2 0.2 0.2], 'LineWidth', 0.5);
        m.pv = scatter(m.ax, xyH(isPV,1) + d0, xyH(isPV,2) + d0, 20*ones(nnz(isPV),1), [1 0.8 0], '^', 'filled', ...
                       'MarkerEdgeColor', [0.6 0.45 0]);
        m.fl = scatter(m.ax, xyH(isFl,1) - d0, xyH(isFl,2) + d0, 26, repmat([0.85 0 0.75], nnz(isFl), 1), 'o', ...
                       'MarkerFaceColor', 'flat', 'MarkerEdgeColor', [0.85 0 0.75], 'LineWidth', 1.1);
        plot(m.ax, xy(src,1), xy(src,2), 'ks', 'MarkerSize', 12, 'MarkerFaceColor', 'k');
        m.tr = text(m.ax, xy(src,1), xy(src,2) - 3*d0, '', 'FontSize', 9, 'FontWeight', 'bold', 'HorizontalAlignment', 'center');
        m.ttl = title(m.ax, '', 'FontSize', 10);
        m.over = scatter(m.ax, nan, nan, 110, 'r', 's', 'LineWidth', 2, 'HitTest', 'off');
        m.house.ButtonDownFcn = @onClickHouse;
    end

    function onReload(~, ~)
        iDay = uDay.Value;  day = dayList{iDay};  V0 = v0List(uV0.Value);
        cs = {caseList{uA.Value}, caseList{uB.Value}};
        L = Y.L(:, :, iDay);  PV = Y.PV(:, :, iDay);
        D = struct('L', L, 'PV', PV, 'cases', {cs});
        for k = 1:2
            F = Y.(['F_' cs{k}])(:, :, iDay);  P30 = L + F;
            o = run_day(N.parent, N.zPU, N.loadIdx, N.n, V0, N.Sbase_kVA, P30, tanphi * P30, PV, vLo, vHi);
            D.F{k} = F;  D.net{k} = P30 - PV;  D.V{k} = o.Vabs;  D.Ptr{k} = o.Ptr;  D.Vmax{k} = o.Vmax;  D.loss{k} = o.loss;
        end
        th = (1:48)' * 0.5;
        cla(axP); yline(axP, 0, ':');
        h1 = plot(axP, th, D.Ptr{1}, '-', 'Color', cA, 'LineWidth', 1.4);  h2 = plot(axP, th, D.Ptr{2}, '-', 'Color', cB, 'LineWidth', 1.8);
        legend(axP, [h1 h2], cs, 'Location', 'best', 'Box', 'off', 'FontSize', 8, 'AutoUpdate', 'off');
        title(axP, 'Transformer power (negative = export)', 'FontSize', 9);
        cla(axV); yline(axV, vHi, 'r--', '253 V', 'LabelHorizontalAlignment', 'left', 'FontSize', 8);
        plot(axV, th, D.Vmax{1}, '-', 'Color', cA, 'LineWidth', 1.4);  plot(axV, th, D.Vmax{2}, '-', 'Color', cB, 'LineWidth', 1.8);
        lo = min([D.Vmax{1}; D.Vmax{2}]); hi = max([D.Vmax{1}; D.Vmax{2}; vHi]);
        ylim(axV, [lo - 0.002, hi + 0.003]);
        title(axV, 'Highest voltage on the feeder', 'FontSize', 9);
        cla(axF); badge = 'Forecast data not in year file: rerun export_year_for_viewer.py';
        if hasFc
            nPV = double(Y.nPV); kwp = double(Y.KWP); nHh = nH;
            pvA = nPV * kwp * Y.act_pv(:, iDay);   pvF = nPV * kwp * Y.fc_pv_ml(:, iDay);
            ldA = nHh * Y.act_ld(:, iDay);         ldF = nHh * Y.fc_ld_ml(:, iDay);
            plot(axF, th, pvA, '-', 'Color', [0.9 0.65 0], 'LineWidth', 1.6);  plot(axF, th, pvF, '--', 'Color', [0.9 0.65 0], 'LineWidth', 1.4);
            plot(axF, th, ldA, '-', 'Color', [0.3 0.5 0.9], 'LineWidth', 1.6); plot(axF, th, ldF, '--', 'Color', [0.3 0.5 0.9], 'LineWidth', 1.4);
            legend(axF, {'PV actual', 'PV forecast', 'Demand actual', 'Demand forecast'}, 'Location', 'northoutside', 'Orientation', 'horizontal', ...
                   'NumColumns', 2, 'Box', 'off', 'FontSize', 7, 'AutoUpdate', 'off');
            a = Y.act_pv(:, iDay); f = Y.fc_pv_ml(:, iDay); dl = (a > 0.01) | (f > 0.01);
            ePV = 100 * sqrt(mean((a(dl) - f(dl)).^2)) / Y.pv_cap;
            eLD = 100 * sqrt(mean((Y.act_ld(:, iDay) - Y.fc_ld_ml(:, iDay)).^2)) / Y.ld_mean;
            pp = Y.fc_pv_pers(:, iDay); ok = dl & ~isnan(pp);
            ePers = 100 * sqrt(mean((a(ok) - pp(ok)).^2)) / Y.pv_cap;
            badge = sprintf('Day-ahead forecast error today\nPV: %.1f %%  (persistence %.1f %%)\nDemand: %.1f %%', ePV, ePers, eLD);
        end
        uBadge.String = badge;
        title(axF, 'Forecast (dashed) vs reality (solid)', 'FontSize', 9);
        cur = [xline(axP, 12, 'b-', 'LineWidth', 1.1), xline(axV, 12, 'b-', 'LineWidth', 1.1), xline(axF, 12, 'b-', 'LineWidth', 1.1)];
        showStep(tNow);
    end

    function showStep(t)
        t = max(1, min(48, t)); tNow = t; uSlider.Value = t;
        diffMode = uDiff.Value == 1;
        for k = 1:2
            m = M(k);  V = D.V{k}(:, t);
            if k == 2 && diffMode
                m.cab.FaceVertexCData = D.V{2}(:, t) - D.V{1}(:, t);
            else
                m.cab.FaceVertexCData = V;
            end
            net = D.net{k}(t, :)';  mag = abs(net);
            col = repmat([0.3 0.5 0.9], nH, 1);  col(net < 0, :) = repmat([0.95 0.5 0.1], nnz(net < 0), 1);
            m.house.CData = col;  m.house.SizeData = 25 + 90 * sqrt(mag / max(1, max(abs(D.net{1}(:)))));
            ov = V(N.loadIdx) > vHi;
            if any(ov), set(m.over, 'XData', xyH(ov, 1), 'YData', xyH(ov, 2)); else, set(m.over, 'XData', nan, 'YData', nan); end
            m.pv.SizeData = 8 + 110 * D.PV(t, isPV)' / max(1, max(D.PV(:)));
            on = D.F{k}(t, isFl)' > 1e-3;  cf = repmat([0.85 0 0.75], nnz(isFl), 1);  cf(~on, :) = 1;  m.fl.CData = cf;
            m.tr.String = sprintf('%+.1f kW', D.Ptr{k}(t));
            ttl = D.cases{k};  if k == 2 && diffMode, ttl = sprintf('%s minus %s (voltage change)', D.cases{2}, D.cases{1}); end
            m.ttl.String = sprintf('%s   |   %d houses > 253 V   |   max %.4f pu', ttl, nnz(ov), max(V(2:end)));
        end
        colormap(M(1).ax, voltageMap());  caxis(M(1).ax, [V0 - 0.02, vHi + 0.02]);
        if diffMode
            colormap(M(2).ax, divergingMap());  dv = D.V{2} - D.V{1};  lim = max(0.002, max(abs(dv(:))));
            caxis(M(2).ax, [-lim lim]);  cbD.Visible = 'on';  lgd.Visible = 'off';  cbD.Label.String = sprintf('Voltage change, %s - %s (pu)', D.cases{2}, D.cases{1});
        else
            colormap(M(2).ax, voltageMap());  caxis(M(2).ax, [V0 - 0.02, vHi + 0.02]);  cbD.Visible = 'off';  lgd.Visible = 'on';
        end
        tk = [V0 - 0.02, V0, vHi, vHi + 0.02];  if abs(V0 - vHi) < 0.008, tk(2) = []; end
        cbV.Ticks = unique(round(tk, 4));
        cbV.TickLabels = arrayfun(@(v) sprintf('%.3f', v), cbV.Ticks, 'UniformOutput', false);
        kl = find(abs(cbV.Ticks - vHi) < 1e-4, 1);  if ~isempty(kl), cbV.TickLabels{kl} = '253 V'; end
        for c = cur, c.Value = t * 0.5; end
        hh = floor((t - 1) * 0.5); mm = mod((t - 1) * 30, 60);
        hSgt.String = sprintf('%s   %02d:%02d-%02d:%02d UTC   source %.2f pu', day, hh, mm, floor(t * 0.5), mod(t * 30, 60), V0);
        updateInfo(t);
        drawnow limitrate;
    end

    function updateInfo(t)
        c = D.cases;  w1 = @(lab, a, b, f) sprintf(['%-15s' f '  ' f], lab, a, b);
        V1 = D.V{1}(:, t);  V2 = D.V{2}(:, t);
        s = {sprintf('Half-hour %d of 48', t), '', sprintf('%-15s%8s  %8s', '', c{1}(1:min(8, end)), c{2}(1:min(8, end))), ...
             w1('Load (kW)',     sum(D.L(t, :)), sum(D.L(t, :)), '%8.1f'), ...
             w1('Devices (kW)',  sum(D.F{1}(t, :)), sum(D.F{2}(t, :)), '%8.1f'), ...
             w1('PV (kW)',       sum(D.PV(t, :)), sum(D.PV(t, :)), '%8.1f'), ...
             w1('Transf. (kW)',  D.Ptr{1}(t), D.Ptr{2}(t), '%+8.1f'), ...
             w1('Max V (pu)',    max(V1(2:end)), max(V2(2:end)), '%8.4f'), ...
             w1('Max V (V)',     max(V1(2:end)) * vPh, max(V2(2:end)) * vPh, '%8.1f'), ...
             w1('Houses >253V',  nnz(V1(N.loadIdx) > vHi), nnz(V2(N.loadIdx) > vHi), '%8d'), ...
             w1('Losses (kW)',   D.loss{1}(t), D.loss{2}(t), '%8.2f'), '', 'Whole day', ...
             w1('Export (kWh)',  0.5 * sum(max(-D.Ptr{1}, 0)), 0.5 * sum(max(-D.Ptr{2}, 0)), '%8.0f'), ...
             w1('Peak imp (kW)', max(D.Ptr{1}), max(D.Ptr{2}), '%8.1f'), ...
             w1('Hours >253V',   0.5 * nnz(D.Vmax{1} > vHi), 0.5 * nnz(D.Vmax{2} > vHi), '%8.1f'), ...
             w1('Losses (kWh)',  0.5 * sum(D.loss{1}), 0.5 * sum(D.loss{2}), '%8.1f')};
        if ~isempty(selHouse)
            k = selHouse;  tag = '';  if isPV(k), tag = [tag ' PV']; end;  if isFl(k), tag = [tag ' flex']; end
            s = [s, {'', sprintf('-- House %d%s', k, tag), w1('Load (kW)', D.L(t, k), D.L(t, k), '%8.2f'), ...
                     w1('PV (kW)', D.PV(t, k), D.PV(t, k), '%8.2f'), w1('Device (kW)', D.F{1}(t, k), D.F{2}(t, k), '%8.2f'), ...
                     w1('Voltage (V)', V1(N.loadIdx(k)) * vPh, V2(N.loadIdx(k)) * vPh, '%8.1f')}];
        end
        uInfo.String = s;
    end

    function onDiff(~, ~)
        showStep(tNow);
    end

    function onClickHouse(~, ev)
        p = ev.IntersectionPoint(1:2);
        [~, selHouse] = min(sum((xyH - p).^2, 2));
        updateInfo(tNow);
    end

    function onPlay(b, ~)
        playing = b.Value == 1;  if playing, b.String = 'Pause'; else, b.String = 'Play'; end
        delays = [0.45 0.18 0.05];
        while playing && isvalid(fig)
            t = tNow + 1;  if t > 48, t = 1; end
            showStep(t);  pause(delays(uSpeed.Value));
            if ~isvalid(fig), return; end
            playing = uPlay.Value == 1;
        end
    end

    function onVideo(~, ~)
        fn = fullfile(here, sprintf('feeder_%s_%s_vs_%s_V%d.mp4', day, D.cases{1}, D.cases{2}, round(100 * V0)));
        vw = VideoWriter(fn, 'MPEG-4'); vw.FrameRate = 4; open(vw);
        for t = 1:48, showStep(t); writeVideo(vw, getframe(fig)); end
        close(vw); fprintf('saved %s\n', fn);
    end

    function onClose(~, ~)
        playing = false; delete(fig);
    end
end

function xy = busXY(N, here)
cand = {fullfile(here, '..', 'ThreePhase Check', 'Buscoords.txt'), fullfile(here, 'Buscoords.txt'), ...
        fullfile(here, 'European_LV_CSV', 'Buscoords.csv'), fullfile(here, '..', 'European_LV_CSV', 'Buscoords.csv')};
fn = '';
for i = 1:numel(cand), if isfile(cand{i}), fn = cand{i}; break; end, end
if isempty(fn), error('Buscoords file not found. Expected ThreePhase Check\\Buscoords.txt in the repository folder.'); end
lines = regexp(fileread(fn), '\r?\n', 'split');
C = zeros(0, 3);
for i = 1:numel(lines)
    nums = sscanf(strrep(lines{i}, ',', ' '), '%f').';
    if numel(nums) >= 3, C(end+1, :) = nums(1:3); end
end
id = str2double(regexprep(string(N.names(:)), '[^0-9.]', ''));
xy = nan(N.n, 2);
[tf, loc] = ismember(id, C(:, 1));  xy(tf, :) = C(loc(tf), 2:3);
for i = find(any(isnan(xy), 2)).'
    ch = find(N.parent == i, 1);
    if ~isempty(ch) && all(~isnan(xy(ch, :))), xy(i, :) = xy(ch, :) + [-4 0];
    else, xy(i, :) = mean(xy(~any(isnan(xy), 2), :), 1); end
end
xy = xy - min(xy, [], 1);
end

function m = voltageMap()
k = [0 0.25 0.55 0.8 1];
c = [0.20 0.35 0.85; 0.15 0.65 0.45; 0.55 0.80 0.20; 1.00 0.80 0.10; 0.85 0.10 0.10];
m = interp1(k, c, linspace(0, 1, 256));
end

function m = divergingMap()
k = [0 0.5 1];  c = [0.15 0.35 0.80; 0.97 0.97 0.97; 0.80 0.15 0.15];
m = interp1(k, c, linspace(0, 1, 256));
end
