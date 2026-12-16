clear; clc;
here = fileparts(mfilename('fullpath'));
rootDir = here;
if ~isfolder(fullfile(rootDir,'European_LV_CSV'))
    rootDir = fullfile(here,'..','..','twin');
end
dataDir = fullfile(rootDir, 'European_LV_CSV');

Lines     = readtable(fullfile(dataDir,'Lines.csv'),      'NumHeaderLines',1,'TextType','string');
LineCodes = readtable(fullfile(dataDir,'LineCodes.csv'),  'NumHeaderLines',1,'TextType','string');
Loads     = readtable(fullfile(dataDir,'Loads.csv'),      'NumHeaderLines',2,'TextType','string');
Shapes    = readtable(fullfile(dataDir,'LoadShapes.csv'), 'NumHeaderLines',1,'TextType','string');
fprintf('Lines: %d | LineCodes: %d | Loads: %d | LoadShapes: %d\n', ...
    height(Lines), height(LineCodes), height(Loads), height(Shapes));

L  = strtrim(readlines(fullfile(dataDir,'Transformer.csv')));
tr = strtrim(split(L(startsWith(L,"TR")), ","));
trBus1 = tr(3);  trBus2 = tr(4);
kVsec  = str2double(tr(6));  MVA = str2double(tr(7));
xhl    = str2double(tr(10)); rpc = str2double(tr(11));

txt   = strjoin(readlines(fullfile(dataDir,'Source.csv')), newline);
kVsrc = str2double(regexp(txt, 'Voltage=\s*([\d.]+)', 'tokens', 'once', 'ignorecase'));
puSrc = str2double(regexp(txt, 'pu=\s*([\d.]+)',      'tokens', 'once', 'ignorecase'));
Isc3  = str2double(regexp(txt, 'ISC3=\s*([\d.]+)',    'tokens', 'once', 'ignorecase'));

Sbase_kVA = MVA * 1000;
Vbase_kV  = kVsec;
Zbase     = (Vbase_kV*1000)^2 / (Sbase_kVA*1000);
V0        = puSrc;

assert(all(strtrim(LineCodes.Units) == "km"), 'LineCodes are expected in ohm/km');
unitKm = struct('m',1e-3,'km',1,'ft',3.048e-4,'kft',0.3048,'mi',1.609344);
nL = height(Lines);
lenKm = zeros(nL,1);
for i = 1:nL
    lenKm(i) = Lines.Length(i) * unitKm.(char(lower(strtrim(Lines.Units(i)))));
end
[tf, loc] = ismember(Lines.LineCode, LineCodes.Name);
assert(all(tf), 'Some LineCodes in Lines.csv are missing from LineCodes.csv');
zLine = (LineCodes.R1(loc) + 1i*LineCodes.X1(loc)) .* lenKm / Zbase;

zTr  = rpc/100 + 1i*xhl/100;
Ssc  = sqrt(3) * kVsrc * Isc3 / 1000;
zSrc = (MVA / Ssc) * (1 + 4i) / sqrt(17);
zTrTotal = zTr + zSrc;

fromName = [ "SourceBus"; strtrim(string(Lines.Bus1)) ];
toName   = [ trBus2;      strtrim(string(Lines.Bus2)) ];
zAll     = [ zTrTotal; zLine ];
lenAll   = [ 0; lenKm ];
allNames = unique([fromName; toName], 'stable');
[~, s] = ismember(fromName, allNames);
[~, t] = ismember(toName,   allNames);
ET = table([s t], (1:numel(s))', 'VariableNames', {'EndNodes','RowId'});
G  = graph(ET);
root = find(allNames == "SourceBus");
[order, parent, edgeIdx] = radial_order(G, root);
n = numel(order);
names = allNames(order);
zPU = zeros(n,1);   dist = zeros(n,1);
for k = 2:n
    r = G.Edges.RowId(edgeIdx(k));
    zPU(k)  = zAll(r);
    dist(k) = dist(parent(k)) + lenAll(r);
end
fprintf('Network: %d buses, %d branches, radial and connected.\n', n, n-1);

[tf, loadIdx] = ismember(strtrim(string(Loads.Bus)), names);
assert(all(tf), 'A load bus is missing from the network');
[tf, shIdx] = ismember(Loads.Yearly, Shapes.Name);
assert(all(tf), 'A load shape is missing from LoadShapes.csv');
nLoad = height(Loads);
P = zeros(1440, nLoad);
for k = 1:nLoad
    x = readmatrix(fullfile(dataDir,'Load Profiles', Shapes.File(shIdx(k))), 'NumHeaderLines', 1);
    assert(size(x,2) == 2 && size(x,1) >= 1440, 'Unexpected format in %s', Shapes.File(shIdx(k)));
    P(:,k) = x(1:1440, 2);
end
Q = P .* tan(acos(Loads.PF.'));

assert(~any(isnan(zPU)), 'NaN in branch impedances');
if any(isnan(P(:)))
    badCol = find(any(isnan(P),1), 1);
    error('NaN in %s (%d NaN values). Run check_profiles to inspect the file format.', ...
        Shapes.File(shIdx(badCol)), nnz(isnan(P(:,badCol))));
end

mins = [1 566 1440];
resSnap = cell(1, numel(mins));
fprintf('\n%-6s %-10s %-10s %-9s %-10s %-9s %-9s %-6s\n', 'min','Load kW','Vmin pu','at bus','Vmax pu','Xfmr %','Loss kW','iter');
for m = mins
    x  = (P(m,:).' + 1i*Q(m,:).') / Sbase_kVA;
    S  = accumarray(loadIdx, real(x), [n 1]) + 1i*accumarray(loadIdx, imag(x), [n 1]);
    res = bfs_powerflow(parent, zPU, S, 1e-8, 100, V0);
    assert(res.converged, 'Power flow did not converge at minute %d', m);
    Vm = abs(res.V);
    [vmin, imin] = min(Vm(2:end));   [vmax, ~] = max(Vm(2:end));
    fprintf('%-6d %-10.2f %-10.4f %-9s %-10.4f %-9.1f %-9.3f %-6d\n', m, sum(P(m,:)), ...
        vmin, names(imin+1), vmax, 100*abs(res.Sbr(2)), res.loss*Sbase_kVA, res.iter);
    resSnap{find(mins == m)} = res;
    if m == 566, res566 = res; end
end

figure; plot(dist*1000, abs(res566.V), '.'); hold on;
yline(1.10,'r--'); yline(0.94,'r--'); grid on;
xlabel('Distance from substation along feeder (m)'); ylabel('|V| (pu)');
title('Voltage profile, minute 566 (on-peak)');

snapFiles = {1, 'Snapshot_1min_Initialization_Off Peak.xlsx'; ...
             566, 'Snapshot_566min_On Peak.xlsx'; ...
             1440, 'Snapshot_1440min_End.xlsx'};
fprintf('\nVERIFICATION vs OpenDSS (voltage errors in pu, mine minus OpenDSS mean-of-phases)\n');
fprintf('%-6s %-9s %-9s %-9s %-11s %-11s %-9s %-24s\n', 'min','MaxAbs','Mean','RMSE', ...
    'Vmin(DSS)','Vmin(mine)','Vmin(DSS worst phase)','LINE1 kW,kvar mine | DSS');
for r = 1:size(snapFiles,1)
    m = snapFiles{r,1};
    f = fullfile(rootDir,'Solutions','OpenDSS','Snapshots', snapFiles{r,2});
    Vt = readtable(f, 'Sheet','Voltages', 'TextType','string', 'VariableNamingRule','modify');
    Pt = readtable(f, 'Sheet','Powers',   'TextType','string', 'VariableNamingRule','modify');
    res = resSnap{find(mins == m)};
    busName = strtrim(string(Vt.Bus));
    [tf, kk] = ismember(busName, names);
    ok = tf & upper(busName) ~= "SOURCEBUS";
    ph = double([Vt.pu1 Vt.pu2 Vt.pu3]);
    ref  = mean(ph(ok,:), 2, 'omitnan');
    worst = min(ph(ok,:), [], 2, 'omitnan');
    mine = abs(res.V(kk(ok)));
    err  = mine - ref;
    i1 = find(Pt.Element == "Line.LINE1" & Pt.Terminal == 1, 1);
    j  = find(names == "2", 1);
    mineS = res.Sbr(j) * Sbase_kVA;
    fprintf('%-6d %-9.4f %-9.4f %-9.4f %-11.4f %-11.4f %-21.4f %6.1f,%5.1f | %6.1f,%5.1f\n', m, ...
        max(abs(err)), mean(err), sqrt(mean(err.^2)), min(ref), min(mine), min(worst), ...
        real(mineS), imag(mineS), Pt{i1,3}, Pt{i1,4});
    if m == 566
        figure; plot(ref, mine, '.'); hold on; plot([0.9 1.06],[0.9 1.06],'k--'); grid on; axis equal;
        xlabel('OpenDSS mean phase voltage (pu)'); ylabel('My balanced model |V| (pu)');
        title('Minute 566: balanced model vs OpenDSS');
    end
end

save(fullfile(here,'network.mat'),'names','parent','zPU','dist','loadIdx','P','Q','Sbase_kVA','V0','n','Loads');
fprintf('\nSaved network.mat. Next: compare these numbers with Solutions\\OpenDSS\\Snapshots.\n');