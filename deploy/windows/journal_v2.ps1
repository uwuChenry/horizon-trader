# Weekday 14:30 job (Task Scheduler, New York time): journal v2, gpt-6.2-astra and Claude Opus
# vote on tomorrow (research/journal_v2/protocol.md). No orders. Needs the Codex and Claude logins.
# Skips 13:00 early closes. Log: data/logs/<date>-journal-v2.log. Steps live in ops/jobs.py.
$repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $repo
& uv run python -m horizon_trader.ops.jobs journal_v2
$code = $LASTEXITCODE
# Task Scheduler has no OnFailure hook (systemd does): alert from here.
if ($code -ne 0) { & uv run python -m horizon_trader.ops.health --notify --failed journal_v2 }
exit $code
