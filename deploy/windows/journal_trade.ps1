# Weekday 15:15 job (Task Scheduler, New York time): Alpaca PAPER forward test of journal v2's
# QQQ 1-day vote (TQQQ + one QQQ 1DTE option, agents/journal_trader.py). Runs only with
# ALPACA_JOURNAL_TQQQ_* and ALPACA_JOURNAL_OPTIONS_* paper keys in .env. Log: data/logs/<date>-journal-trade.log
$repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $repo
& uv run python -m horizon_trader.ops.jobs journal_trade
$code = $LASTEXITCODE
# Task Scheduler has no OnFailure hook (systemd does): alert from here.
if ($code -ne 0) { & uv run python -m horizon_trader.ops.health --notify --failed journal_trade }
exit $code
