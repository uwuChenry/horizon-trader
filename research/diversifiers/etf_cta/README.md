# ETF trend sleeve without equities: currencies, commodities, bonds (2026-11-24)

**Verdict: dead. Time-series momentum on non-equity ETFs lost money from 2008 to 2026 in all 4
pre-registered variants (Sharpe -0.13 to -0.29), even though it diversifies well (0.06-0.10
correlation with the book).** The textbook rules (Moskowitz-Ooi-Pedersen's 12-month sign at
40% vol per asset, or Hurst-Ooi-Pedersen's 1/3/12-month blend) on 6 currency ETFs and 6
commodity ETFs, optionally plus 4 bond ETFs, made money only in 2015, 2020 and 2022. They lost
in most other years, including -12% to -16% in 2023. Adding them to the book lowers its Sharpe
in both halves. This matches the bought funds ([etf_benchmark](../etf_benchmark/README.md)):
outside crises, trend on these markets hasn't paid since 2008, and the ETF wrappers add drag
(oil/gas contango when long, borrow costs when short).

Rules written first: [protocol.md](protocol.md). Code:
`uv run python -m horizon_trader.diversifiers.etf_cta` (`diversifiers/etf_cta.py`; the
long/short backtester `diversifiers/sim.py` was checked against buy-and-hold to six decimals).
$15k, $0 commission, 5-10 bps slippage, 1%/yr borrow on shorts.

| Variant | From | CAGR | Sharpe | t | h1 / h2 | Max DD | Corr book d / w | Tail beta | Book -> +cand (h1, h2) | 2008 / 2020 / 2022 | Turnover/yr |
|---|---|---|---|---|---|---|---|---|---|---|---|
| FXC-MOP | 2008-06 | -2.5% | -0.27 | -1.15 | -0.28 / -0.25 | -49% | 0.10 / 0.11 | 0.25 | 0.84/0.65 -> 0.60/0.60 | -9% / +9% / +5% | 7.7x |
| FXC-HOP | 2008-06 | -0.9% | -0.13 | -0.56 | -0.07 / -0.20 | -42% | 0.08 / 0.06 | 0.19 | 0.84/0.65 -> 0.69/0.60 | +9% / +13% / +4% | 19.3x |
| FXCB-MOP | 2008-11 | -1.9% | -0.29 | -1.24 | -0.28 / -0.31 | -42% | 0.08 / 0.09 | 0.21 | 1.07/0.60 -> 0.81/0.54 | +6% / +11% / +11% | 7.3x |
| FXCB-HOP | 2008-11 | -1.2% | -0.20 | -0.87 | -0.10 / -0.31 | -38% | 0.06 / 0.07 | 0.14 | 1.07/0.60 -> 0.89/0.53 | +4% / +11% / +9% | 20.1x |

FXC = FXE FXY FXB FXA FXC FXF + GLD SLV USO UNG DBA DBB. FXCB adds TLT IEF TIP BWX. All four
are dead (D1 and D3 fail). Year-by-year: [yearly.csv](yearly.csv).

**What it means**
- Trend on these markets is a crisis hedge with a negative carry the rest of the time: +9-13%
  in 2020, +4-11% in 2022, losses in most calm years. A hedge that loses about 1-2% a year on
  average lowers the combined Sharpe.
- The dollar finding from the ETF benchmark doesn't transfer: trading currencies by trend lost,
  while simply holding the dollar hedged the book. The book's anti-dollar exposure is what UUP
  offsets. Timing the dollar adds nothing.
- Commodity and currency trend are better traded with futures (no contango drag from the ETF
  roll, cheap shorting). That needs a futures account and data the project doesn't have
  (Norgate futures, per the roadmap). This result doesn't settle futures trend.
