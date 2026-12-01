# Protocol: short VIX futures carry with a term-structure filter (written 2026-11-24, before running)

**Idea.** VIX futures usually trade above the VIX (contango) and roll down toward it, so short
VIX futures earns the volatility risk premium. The standard risk control is to hold the short
only while the curve is in contango and step aside in backwardation, when stress is building.
Sources: [Simon & Campasano, *JFQA* 2014, "The VIX Futures Basis: Evidence and Trading
Strategies"](https://doi.org/10.1017/S0022109014000519); [Whaley 2013, "Trading Volatility: At
What Cost?"](https://doi.org/10.3905/jpm.2013.40.1.095). It is economically a short put on the
S&P 500, so the expectation is that it fails the tail rule (D2). It is tested so the project
records the number rather than assuming it.

**Data.** yfinance SVXY (from 2011-10; -1x short-term VIX futures until 2018-02-27, -0.5x
since), ^VIX and ^VIX3M. Using SVXY's actual prices keeps the February 2018 blow-up and the
leverage change.

**Rule (one variant).** Signal at the close of t: contango = VIX(t) < VIX3M(t). If contango,
hold SVXY at 1x from the close of t+1 (MOC; a day's delay, as in other studies). Otherwise
hold cash.

**Costs.** $15k, $0 commission, 5 bps per side (SVXY spreads are wider than SPY's), SEC/FINRA.

**Pass.** Umbrella D1-D3. Also reported: 2018-02-05 and 2020-03, the share of days invested,
and correlation with SPY on SPY's worst 5% of days.
