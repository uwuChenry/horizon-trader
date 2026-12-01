# Design brief: horizon-trader dashboard (for Claude Design)

Paste everything below the line into Claude Design. Attach screenshots of the current Live overview,
a position-book page and an intraday page as "current state, keep the information, redesign the look".

---

Design a dashboard for a **personal systematic-trading system**: one user, read-only (it never places
orders), opened from a desktop browser and sometimes a phone. It tracks seven paper-trading forward
tests and a library of research studies. The owner wants **honest evidence over flattering numbers**,
so every return sits next to its benchmark, and "paper" or "simulated" is always visible.

## Feel

- Calm, dense, professional: closer to a well-made terminal or an internal desk tool than a retail
  trading app. No gradients, no glow, no gamification, no giant hero numbers.
- Numbers are the content: tabular (monospace) figures, right-aligned, always signed (+/−) so gains
  and losses read without color (color-blind safe). Green = gain, red = loss, amber = needs attention.
- Hierarchy on every page: **what needs attention** (kill switch on, failed job, stale ledger)
  → **money** (equity, P&L, vs benchmark) → **detail** (positions, trades, fills).
- Dark and light themes, both first-class.

## Constraints (it will be built in an existing codebase)

- React + Tailwind v4. Colors are CSS variables; keep these names and propose new values (both themes):
  `--bg --panel --panel-2 --hover --border --border-strong --text --muted --faint --accent
  --accent-soft --pos --pos-soft --neg --neg-soft --warn --warn-soft --violet --grid`.
- Fonts: Inter (UI), JetBrains Mono (numbers). Propose a type scale and spacing scale.
- Time-series and candlestick charts are TradingView **lightweight-charts** (canvas): style them within
  what that library can do (line/area/histogram/candles, horizontal price lines with labels, arrow
  markers with short text, a volume pane, crosshair). Small charts (sparklines, horizontal bars) are SVG.
- Layout: left sidebar nav (Overview, Research, Backtests, Live, Journal, ORB day), content max ~1400px.
  Must work at 1440px and 390px (tables scroll horizontally on phones; KPIs wrap 2 per row).

## Screens to design (in priority order)

### 1. Live overview: "how are my forward tests doing?"

- **Kill-switch banner** (rare, must be unmissable): "Kill switch is ON. No orders will be placed."
- **Forward-tests table**, grouped "Position books (held days to months)" and "Intraday (flat every
  night)". Each row clicks through to its page. Columns and real sample rows:

| Strategy (name / broker · since) | Equity | Last day | Total | vs benchmark | Max DD | Open | Equity sparkline | Updated |
|---|---|---|---|---|---|---|---|---|
| AI contest trader / Alpaca paper · since 2026-11-05 | $5,049 | +$14.09 (+0.28%) | +0.97% | −2.32% (SPY +3.29%) | 0.0% | 2 | ▁▁▂▅ | ● 2026-11-12 |
| ETF daily book / Alpaca paper · since 2026-11-05 | $5,075 | −$18.30 (−0.36%) | +1.50% | −1.79% (SPY +3.29%) | −0.4% | 7 | ▁▃▄▃ | ● 2026-11-12 |
| ETF daily book / Simulator · since 2026-09-30 | $4,905 | −$17.54 (−0.36%) | −1.90% | −1.18% (SPY −0.72%) | −4.6% | 7 | ▅▆▄▂ | ● 2026-11-12 |
| Large-cap momentum top 10 / Alpaca paper · since 2026-11-06 | $5,645 | +$462.34 (+8.92%) | +12.89% | +9.56% (SPY +3.33%) | −1.9% | 10 | ▁▃▂▆ | ● 2026-11-11 |
| ORB top-1 / IBKR paper · since 2026-11-09 | $4,999 | +$3.89 | −0.02% | cash | −0.1% | – | ▅▁▄ | ● 2026-11-12 |
| ORB top-1 / Alpaca paper · since 2026-11-11 | $5,002 | +$9.67 | +0.19% | cash | – | – | ▁▆ | ● 2026-11-12 |
| QQQ noise area / Alpaca paper · since 2026-11-09 | $5,036 | $0.00 | +2.81% | +1.51% (QQQ +1.30%) | 0.0% | – | ▁▆▆ | ● 2026-11-12 |

- **Health card**: ~19 checks (status ok / warn / bad, name, one-line detail such as "Last ledger
  update 2026-11-12 (0 trading days ago)", "Massive daily download", "IB Gateway connected at 14:24
  UTC", "Data disk ### GB free (##%)"). Problems first; when all is fine it collapses to "All 19 checks
  OK". A "Live check" button runs them now (takes ~10 s: needs a loading state).
- **IBKR connection log**: one line per day for 14 days: dot (connected / failed), date, a summary like
  "2.8M quotes · 2 scans · 17 API errors" or "connection failed".

### 2. Position-book page (e.g. "Large-cap momentum top 10")

- Header: name, broker badge ("Alpaca paper"), period "2026-11-06 → 2026-11-11 · 4 days", one-line
  description ("12-1 momentum, top 10 of the 200 largest, monthly").
- **8 KPI tiles**: Equity $5,645 (from $5,000) · Last day +$462.34 (+8.92%) · Total return +12.89%
  (SPY +3.33%) · Max drawdown −1.9% · Unrealized +$644.74 (10 positions) · Realized $0.00 ·
  Cash −$94.52 · Commissions $0.00 (model $3.60).
- **Equity vs benchmarks** line chart (ledger solid, SPY and QQQ dashed, rescaled to the same start).
- **Allocation**: horizontal bars of weight per symbol plus cash (cash can be negative).
- **Positions table** (the most important table in the app):

| Symbol | Qty | Avg cost | Last | Value | Cost | Unrealized | Unreal. % | Weight | Opened |
|---|---|---|---|---|---|---|---|---|---|
| LITE | 0.9283 | 546.48 | 648.06 | $601.59 | $507.30 | +$94.30 | +18.59% | 10.7% | 2026-11-09 |
| STX | 1.0846 | 470.00 | 551.72 | $598.40 | $509.76 | +$88.63 | +17.39% | 10.6% | 2026-11-09 |
| MU | 0.7246 | 703.00 | 811.30 | $587.87 | $509.39 | +$78.47 | +15.41% | 10.4% | 2026-11-09 |
| MRNA | 1.9670 | 255.74 | 248.69 | $489.17 | $503.04 | −$13.87 | −2.76% | 8.7% | 2026-11-09 |

  Footer totals: Invested $5,739 · Cash −$94.52 · Unrealized +$644.74 · Realized $0.00. Row states: an
  option position (badge "option", quantity in contracts), a position whose fills don't reconcile
  (warning icon), a position with no price ("–", warning in the footer). The "Last" price has a source
  and date (e.g. "Massive close 2026-11-11"), shown on hover or as a subtle caption.
- **Pending orders** (queued for the next open): "BUY SPY 0.3467 @ ~759.45 · signal 2026-11-05".
- **Same orders on the other ledger** (shadow simulator vs Alpaca paper): date, symbol, buy/sell,
  qty and price on each, difference in basis points.
- **Closed positions**: symbol, realized P&L, commissions, number of fills.
- **Fills log**: time, symbol, signed quantity, price, "slip vs" price, slip in cents (+ = worse),
  sized-at price, open, commission vs modeled commission, source.

### 3. Intraday page (e.g. "ORB top-1": one opening-range-breakout trade a day, flat at night)

- 8 KPI tiles: Equity · Last day · Total return · Max drawdown · Trades 3 (33% winners · 1 overnight)
  · Avg per trade −$0.37 (+0.03 R) · Avg entry slip 0.0c · Commissions $6.07 (model $3.03).
- **Daily P&L** bars (green/red per day) next to a small equity line.
- **Trades table**: one row per round trip; click a row to open that day below.

| Entry | Symbol | Side | Qty | Trigger | Entry | Slip in | Exit | Exit px | Slip out | R | bps | Fees | Net |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 11-12 09:38 | TTEK | short | 37 | 39.59 | 39.59 | 0.0c | 11-12 15:59 | 39.43 | – | +0.12 | +40.4 | $2.03 | +$3.89 |
| 11-11 09:36 | MIR | short | 46 | 17.75 | 17.75 | 0.0c | 11-11 15:59 | 17.75 | – | 0.00 | 0.0 | $2.02 | −$2.02 |
| 11-10 09:35 | FA 🌙 | long | 48 | 21.41 | 21.41 | 0.0c | 11-11 09:30 | 21.39 | – | −0.02 | −9.3 | $2.02 | −$2.98 |

  🌙 = held overnight by mistake (should be flat at the close): make it visible but not alarming.
- **Day view**: date picker + symbol switch, one-line plan summary ("Pick MIR short · trigger 17.75 ·
  stop 18.82 · 46 sh · relvol 11.6x · runner: closed at the close"), then a **minute candlestick chart**
  09:30–16:00 with: horizontal level lines (trigger, stop, opening-range high/low, labeled on the price
  axis), arrow markers for fills from **two brokers** (this ledger vs the paired one, distinct colors,
  short labels like "S 17.75"), a volume pane. For the QQQ strategy the same chart also carries
  dashed **band overlays** (upper/lower noise band, VWAP) and a small table of the half-hourly checks.
  Empty state: "Minute bars for 2026-11-12 arrive with the next morning's download."
- **Same pick on the other broker** (IBKR paper vs Alpaca paper): date, symbol, side, entry here/there,
  entry difference in cents, exit here/there, net here/there, difference.
- **Fills log** as above.

### 4. Overview (home), lighter priority

Today's date; one line "All scheduled jobs and ledgers are up to date" or "2 checks need attention";
forward-test cards (name, equity, total return, last day, benchmark, sparkline); health; research
pipeline (a stacked bar of studies by status: core, candidate, running, inconclusive, idea, reference,
dead, plus cards for active studies with a one-sentence verdict); recently saved backtests (name,
dates, CAGR, Sharpe, max DD).

## States to show

Loading, error, empty (flat ledger, no trades yet, no bars yet), a failing health check, the kill
switch on, a stale ledger (amber dot), very long symbol lists, negative cash.

## Deliverables

1. Live overview, position-book page and intraday page in **dark and light** at 1440px, plus the
   Live overview and the position page at 390px.
2. A component sheet: KPI tile, table (header, row hover, selected row, totals footer, warning badge),
   status dot and badges (broker, paper/simulated, option, overnight), buttons, segmented control,
   date select, health row, chart styling (line, dashed benchmark, P&L bars, candles, level lines,
   markers, bands).
3. Token values for every CSS variable listed above, both themes, plus type and spacing scales.
