# Weekday 12:15 job (Task Scheduler, New York time): acts only on NYSE 13:00 early closes
# (ops.jobs.EARLY_CLOSES): the journal trade sells its TQQQ and option positions 45 minutes
# before the close, ahead of Alpaca's expiration-day auto-liquidation (its half-day time isn't
# published). Other days it does nothing.
$repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $repo
& uv run python -m horizon_trader.ops.jobs early_exit
$code = $LASTEXITCODE
# Task Scheduler has no OnFailure hook (systemd does): alert from here.
if ($code -ne 0) { & uv run python -m horizon_trader.ops.health --notify --failed early_exit }
exit $code
