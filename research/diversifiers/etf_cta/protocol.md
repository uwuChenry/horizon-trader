# Protocol: ETF trend sleeve without equities (written 2026-11-24, before running)

**Idea.** Managed futures diversify because they trade currencies, rates and commodities as
well as equities. The bought funds (DBMF, KMLM, WTMF) failed D2 or earned nothing
([etf_benchmark](../etf_benchmark/README.md)), partly because their equity-trend legs ride the
same rally as the book. This sleeve applies time-series momentum to non-equity ETFs only,
long and short.

**Sources.** [Moskowitz, Ooi & Pedersen, *JFE* 2012, "Time Series
Momentum"](https://doi.org/10.1016/j.jfineco.2011.11.003): 12-month sign, each asset sized to
40% ex-ante vol, monthly rebalance. [Hurst, Ooi & Pedersen 2017, "A Century of Evidence on
Trend-Following Investing"](https://doi.org/10.3905/jpm.2017.44.1.015): equal-weighted 1-, 3-
and 12-month signals.

**Universes (fixed):**
- FXC (currencies and commodities): FXE, FXY, FXB, FXA, FXC, FXF (CurrencyShares, each long a
  currency vs USD); GLD, SLV, USO, UNG, DBA (agriculture), DBB (base metals).
- FXCB: FXC plus bonds: TLT, IEF, TIP, BWX (international Treasuries).

**Signals (fixed):**
- MOP: sign of the asset's trailing 12-month return minus the T-bill return.
- HOP: the mean of the 1-, 3- and 12-month signs, giving values in {-1, -1/3, 1/3, 1}.

**Sizing (MOP).** Asset weight = signal x 40% / sigma_i / N, where sigma_i is the annualized
EWMA vol of daily returns (center of mass 60 days) and N is the number of assets with data.
If gross exposure exceeds 2x (Reg T), all weights are scaled down to 2x. Signals are formed
at the month-end close and traded at the next open, monthly. An asset joins once it has 12
months of history.

**Costs.** $15k, $0 commission. 5 bps per side (10 bps for UNG, DBA, DBB, BWX). 1%/yr borrow
on short notional. No interest is earned on cash. 10 bps everywhere is reported as a
sensitivity.

**Variants (4):** FXC-MOP, FXC-HOP, FXCB-MOP, FXCB-HOP. All are judged on the umbrella D1-D3
(`../protocol.md`, amendment 1). With four variants, a single pass among them counts for less.
The sample starts when every ETF in the universe has 12 months of data (about 2008-05).

**Reported only:** each asset class's share of P&L; correlation with SPY on SPY's worst 5% of
days; 2008, 2020 and 2022 returns.
