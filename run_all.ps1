# Stage 1 fetch weather once by hand
$ErrorActionPreference = "Stop"
function Step($cmd) {
    Write-Host "`n=== $cmd ===" -ForegroundColor Cyan
    Invoke-Expression $cmd
    if ($LASTEXITCODE -ne 0) { throw "FAILED: $cmd" }
}
$t0 = Get-Date

Step "python -m pytest -q test_core.py"

# Stage 2: forecasting
Step "python Forecasting\forecast_pipeline.py"
Step "python Forecasting\cv_pv_monthly.py"
Step "python Forecasting\forecast_figures.py"

# Stage 3: scheduler (writes experiment_state_pen60/80.pkl)
Step "python Scheduler\scheduler_experiment.py 0.8"   # 80 % PV first
Step "python Scheduler\scheduler_experiment.py"   # 60 % PV last (default; its state file feeds stages 6-8)
Step "python Scheduler\scheduler_figures_and_exports.py"
Step "python Scheduler\export_year_for_viewer.py"   # every day for feeder_viewer.m


# Stage 4b: year-long twin runs at three source voltages
foreach ($pen in 60, 80) { foreach ($v in "1.05", "1.04", "1.03") { Step "python `"Twin Validation\twin_year.py`" $pen $v" } }
Step "python `"Twin Validation\twin_figures.py`""
# Stage 4: MATLAB twin (needs MATLAB on the PATH; comment out and run by hand if not)
Step "matlab -batch `"cd('Digital Twin'); build_network; forecast_closed_loop`""

# Stage 6: hosting capacity (long - several hours; 10 placements, 5 % steps)
Step "python `"Hosting Capacity\hosting_capacity.py`" --seeds 10 --step 5 --v0 1.05 1.04 1.03"
Step "python `"Hosting Capacity\hosting_capacity.py`" --seeds 10 --step 5 --v0 1.04 1.03 --zscale 1.5"
Step "python `"Hosting Capacity\hosting_capacity.py`" --seeds 10 --step 5 --v0 1.04 1.03 --zscale 2"
Step "python `"Hosting Capacity\hosting_figures_report.py`""
# sensitivities at the headline voltage
foreach ($f in "0.1", "0.25") { Step "python `"Hosting Capacity\hosting_capacity.py`" --seeds 5 --step 5 --v0 1.04 --flexfrac $f" }
Step "python `"Hosting Capacity\hosting_capacity.py`" --seeds 5 --step 5 --v0 1.04 --flexrandom"
Step "python `"Hosting Capacity\hosting_capacity.py`" --seeds 5 --step 5 --v0 1.04 --het"
Step "python `"Hosting Capacity\hosting_capacity.py`" --seeds 5 --step 5 --v0 1.04 --zscale 1.5 --cables-only"

# Stage 7: monitoring coverage
Step "python `"Monitoring Coverage\monitoring_coverage.py`" 60 1.04 12 30"
Step "python `"Monitoring Coverage\monitoring_coverage.py`" 60 1.04 12 30 --het"
Step "python `"Monitoring Coverage\monitoring_coverage.py`" 60 1.04 12 30 --far"

# Stage 8: three-phase check (sample days, then the full year at three source voltages) - only if the OpenDSS files are in ThreePhase Check
if (Test-Path "ThreePhase Check\Master.dss") { Step "python `"ThreePhase Check\threephase_check.py`" 1.04"; foreach ($v in "1.05", "1.04", "1.03") { Step "python `"ThreePhase Check\threephase_check.py`" $v 60 --year" } }
else { Write-Host "`nSkipping three-phase check: put the IEEE OpenDSS files (Master.dss) in ThreePhase Check" -ForegroundColor Yellow }

Write-Host "`nALL DONE in $([int]((Get-Date) - $t0).TotalMinutes) minutes" -ForegroundColor Green
