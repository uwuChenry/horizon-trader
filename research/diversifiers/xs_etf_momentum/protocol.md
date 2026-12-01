# Protocol: market-neutral momentum across sector and country ETFs (written 2026-11-24, before running)

**Idea.** The book's momentum sleeve is long-only (top 3 of 10 ETFs with a trend filter), so
it carries market beta. A dollar-neutral version, long the strongest and short the weakest,
keeps the cross-sectional momentum premium and removes most of the beta. Sources:
[Moskowitz & Grinblatt, *JF* 1999](https://doi.org/10.1111/0022-1082.00146) (industry
momentum); [Asness, Moskowitz & Pedersen, *JF* 2013, "Value and Momentum
Everywhere"](https://doi.org/10.1111/jofi.12021) (country index momentum).

**Universes (fixed):**
- SECT: the 9 original Select Sector SPDRs: XLB XLE XLF XLI XLK XLP XLU XLV XLY (from 1998-12).
- CTRY: iShares single-country ETFs with data from 2000: EWA EWC EWD EWG EWH EWI EWJ EWL EWM
  EWN EWP EWQ EWS EWU EWW EWY EWT EWZ EWK EWO.

**Rule.**
- Signal: 12-1 month return (252 to 21 sessions back).
- Portfolio: long the top third and short the bottom third, equal weight, 1x per side.
- Rebalance monthly: formed at the month-end close, traded at the next open (`sim.run_weights`).
- An ETF enters once it has 12 months of data.

**Costs.** $15k, $0 commission. Slippage 5 bps per side for sector ETFs, 10 bps for country
ETFs. SEC/FINRA fees, 1%/yr borrow on the short leg. Sensitivity: double slippage.

**Variants (2).** SECT and CTRY, each judged on the umbrella D1-D3. A pass in one of two counts
for less, as before. Also reported: correlation with the book's momentum sleeve proxy (the
book) and with `winners`, plus 2009 (momentum crash) and 2022.
