# Protocol: G10 currency carry with CurrencyShares ETFs (written 2026-11-24, before running)

**Idea.** High-interest-rate currencies tend to pay more than their interest differential
implies (the forward premium puzzle). Long high-yield and short low-yield currencies is one of
the oldest cross-asset premia: [Lustig, Roussanov & Verdelhan, *RFS*
2011](https://doi.org/10.1093/rfs/hhr068); [Koijen, Moskowitz, Pedersen & Vrugt, *JFE* 2018,
"Carry"](https://doi.org/10.1016/j.jfineco.2017.11.002). It is known to crash in risk-off
episodes (2008), so it may fail the tail rule, and that is worth knowing.

**Instruments.** CurrencyShares FXA (AUD), FXC (CAD), FXB (GBP), FXE (EUR), FXY (JPY), FXF
(CHF). Their total return (adjusted closes) includes the deposit interest they pay out.

**Signal.** Each currency's 3-month interbank rate from the OECD Main Economic Indicators on
FRED (IR3TIB01{AU,CA,GB,EZ,JP,CH}M156N, monthly averages). Each value is used only two months
after its reference month, to cover publication lag. At each month-end, rank the 6 currencies
by that rate.

**Strategies:**
- **C1 (PRIMARY):** long the top 2, short the bottom 2, equal weight, 1x per side, monthly,
  traded at the next open.
- **C2:** the top 2 only, long, hedged by nothing. This is long foreign carry against USD, so
  it carries dollar exposure; reported only.

**Costs.** $15k, $0 commission. 5 bps per side, SEC/FINRA, 1%/yr borrow on shorts.
Sensitivity: 10 bps.

**Sample.** From 2008-06, when all six ETFs have a year of history, to 2026-11.

**Pass.** Umbrella D1-D3 on C1.

## Amendment 1 (2026-11-24, before any result): carry from the ETFs' own payouts

FRED refused connections from this machine, and the project doesn't evade blocks. So the
signal is now each ETF's **trailing 12-month distributions divided by its price**, from the
ETF's own payout history. That is the deposit rate the fund actually passes on, net of its
fee, and it is known on each date. **Ties:** when currencies tie on yield (several paid nothing
in the negative-rate years), the tied currencies at the boundary share the leg's weight
equally. For example, if 3 currencies tie for the bottom 2 slots, each gets -1/3 instead of
-1/2. Everything else is unchanged.
