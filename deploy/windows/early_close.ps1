# Weekday 12:40 job (Task Scheduler, New York time): acts only on NYSE 13:00 early closes
# (ops.jobs.EARLY_CLOSES): the 0DTE close snapshot and the option-chain log, which the 15:35 /
# 15:50 runs skip on those days (journal-trade exits run at 12:15, early_exit.ps1). Other days
# it does nothing.
$repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $repo
& uv run python -m horizon_trader.ops.jobs early_close
$code = $LASTEXITCODE
# Task Scheduler has no OnFailure hook (systemd does): alert from here.
if ($code -ne 0) { & uv run python -m horizon_trader.ops.health --notify --failed early_close }
exit $code
