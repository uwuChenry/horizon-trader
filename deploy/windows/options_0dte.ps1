# Weekday 09:40 and 15:50 job (Task Scheduler, New York time): snapshot today's SPY/QQQ expiry
# (0DTE, every strike within +-4%; config/options_log.yaml `zero_dte:`), read-only, needs IB
# Gateway. The slot (open/close) follows the time. Log: data/logs/<date>-options-0dte.log
# Steps live in horizon_trader/ops/jobs.py.
$repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $repo
& uv run python -m horizon_trader.ops.jobs options_0dte
$code = $LASTEXITCODE
# Task Scheduler has no OnFailure hook (systemd does): alert from here.
if ($code -ne 0) { & uv run python -m horizon_trader.ops.health --notify --failed options_0dte }
exit $code
