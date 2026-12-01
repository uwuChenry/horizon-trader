"""Re-score every diversifier study under the corrected rules (amendments 1-3).

    uv run python -m horizon_trader.diversifiers.rescore

Protocol: research/diversifiers/rescore/protocol.md. Each verdict-bearing variant is rebuilt
with its study's own code and scored twice: as registered (legacy D1, no overlay financing in
D3) and re-scored (D1 and D3 financing-aware: long exposure x (T-bill + 1.5%), nothing for
dollar-neutral books). Long sleeves are rebuilt here so their exposure is known; dollar-neutral
studies are re-run through their own main() with E.evaluate wrapped to capture the series.
Writes research/diversifiers/rescore/rescore.csv; study logs go to the data cache.
"""

from __future__ import annotations

import argparse
import contextlib
import functools
import importlib
import io
import sys
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from horizon_trader.backtest import megacap as M
from horizon_trader.config import REPO_ROOT
from horizon_trader.datasources.store import load_bars
from horizon_trader.diversifiers import crypto_donchian as CD
from horizon_trader.diversifiers import crypto_trend as CT
from horizon_trader.diversifiers import etf_benchmark as EB
from horizon_trader.diversifiers import etf_cta as CTA
from horizon_trader.diversifiers import evaluate as E
from horizon_trader.diversifiers import fomc_bonds as FOMC
from horizon_trader.diversifiers import fx_month_end as FXME
from horizon_trader.diversifiers import month_end_treasuries as ME
from horizon_trader.diversifiers import nfp_bonds as NFP
from horizon_trader.diversifiers import overnight_assets as ON
from horizon_trader.diversifiers import streams as S
from horizon_trader.diversifiers import treasury_auctions as TA
from horizon_trader.diversifiers import vix_carry as VIX
from horizon_trader.diversifiers.sim import run_weights

OUT = REPO_ROOT / "research" / "diversifiers" / "rescore"
RANK = {"dead": 0, "inconclusive": 1, "candidate": 2}
# studies registered under amendment 2 already (their upgrades are not capped)
AFTER_AMENDMENT_2 = {"month_end_treasuries", "nfp_bonds", "fx_month_end"}


@dataclass
class Cand:
    study: str
    variant: str
    r: pd.Series
    exposure: pd.Series | None = None  # long exposure held overnight into each day
    neutral: bool = False
    registered: dict = field(default_factory=dict)  # financing kwargs the study was run with
    primary: bool = True

    @property
    def financing(self) -> str:
        if self.neutral:
            return "dollar-neutral: none"
        x = self.exposure.reindex(self.r.index).fillna(0.0)
        return f"long x (T-bill+1.5%), mean x {x.mean():.2f}"


def ones(r: pd.Series) -> pd.Series:
    return pd.Series(1.0, index=r.index)


# ---------------------------------------------------------------- long sleeves, rebuilt here


def etf_benchmark(st) -> list[Cand]:
    closes = load_bars(list(EB.FUNDS))["close"]
    out = []
    for t in EB.FUNDS:
        if t not in closes or closes[t].dropna().empty:
            continue
        r = closes[t].pct_change().dropna()
        r.iloc[0] -= 0.0005
        out.append(Cand("etf_benchmark", t, r, ones(r)))
    return out


def crypto(st) -> list[Cand]:
    px = load_bars(["BTC-USD", "ETH-USD"])["close"]
    btc, eth = px["BTC-USD"].dropna(), px["ETH-USD"].dropna()
    rb, hb = CT.run(btc, CT.target_weights(btc), CT.COST, holdings=True)
    re_, he = CT.run(eth, CT.target_weights(eth), CT.COST, holdings=True)
    both = pd.concat([rb, re_], axis=1).dropna()
    r2 = 0.5 * both.iloc[:, 0] + 0.5 * both.iloc[:, 1]
    h2 = 0.5 * pd.concat([hb, he], axis=1).reindex(both.index).sum(axis=1)
    rd, hd = CT.run(btc, CD.combo_weight(btc, 1.0), CT.COST, holdings=True)
    out = []
    for study, name, r, h in (
        ("crypto_trend", "V1 BTC trend", rb, hb),
        ("crypto_trend", "V2 BTC+ETH trend", r2, h2),
        ("crypto_trend", "B2 Donchian (implementable)", rd, hd),
    ):
        out.append(Cand(study, name, CT.to_sessions(r, st.index), CT.held_sessions(h, st.index)))
    return out


def etf_cta(st) -> list[Cand]:
    rf = st["rf"]
    tickers = sorted(set(CTA.FX + CTA.COMMOD + CTA.BONDS))
    bars = load_bars(tickers)
    closes, opens = bars["close"][tickers], bars["open"][tickers]
    out = []
    for uname, uni in CTA.UNIVERSES.items():
        start = closes[uni].apply(lambda s: s.first_valid_index()).max() + pd.Timedelta(days=380)
        for kind in ("MOP", "HOP"):
            tw = CTA.target_weights(closes[uni], rf, kind)
            tw = tw[tw.index >= start]
            slip = pd.Series({t: 0.001 if t in CTA.WIDE else 0.0005 for t in uni})
            r, _, x = run_weights(tw, opens[uni], closes[uni], slip, CTA.BORROW, with_exposure=True)
            out.append(Cand("etf_cta", f"{uname}-{kind}", r, x))
    return out


def vix_carry(st) -> list[Cand]:
    px = load_bars(["SVXY", "^VIX", "^VIX3M"])["close"]
    pos = VIX.contango_position(px["^VIX"], px["^VIX3M"])
    svxy = px["SVXY"].dropna()
    r = VIX.run(svxy, pos)
    r = r[r.index >= svxy.index[0] + pd.Timedelta(days=5)]
    held = pos.reindex(svxy.index).ffill().shift(2).fillna(0.0)
    return [Cand("vix_carry", "SVXY contango", r, held)]


def overnight(st) -> list[Cand]:
    bars = load_bars(list(ON.TICKERS))
    o, c = bars["open"]["GLD"].dropna(), bars["close"]["GLD"].dropna()
    idx = o.index.intersection(c.index)
    r = ON.overnight_sleeve(o.loc[idx], c.loc[idx], 0.0001)
    return [Cand("overnight_assets", "O1 GLD overnight", r, ones(r))]


def auctions(st) -> list[Cand]:
    cal = TA.calendar(False)
    closes = load_bars(list(TA.LEGS))["close"][list(TA.LEGS)].dropna()
    closes = closes.loc[TA.START : cal["auction_date"].max() + pd.Timedelta(days=10)]
    rets = closes.pct_change().fillna(0.0)
    sessions = closes.index
    dates = {t: TA.nominal_dates(cal, term) for t, (term, _) in TA.LEGS.items()}

    def book(parts="both"):
        return pd.DataFrame(
            {t: TA.window_positions(sessions, dates[t], TA.LEGS[t][1], parts) for t in TA.LEGS}
        )

    out = []
    for name, pos in (("T1 long/short timing", book()), ("T2 long/flat post", book("post"))):
        r = TA.returns(pos, rets).iloc[1:]
        out.append(Cand("treasury_auctions", name, r, pos.clip(lower=0).sum(axis=1)))
    return out


def windows(st) -> list[Cand]:
    px = load_bars(["IEF", "TLT"])["close"]
    out = []
    c = px["IEF"].dropna().loc["2002-08":]
    mask = FOMC.window_mask(c.index, pd.read_csv(FOMC.DATES, parse_dates=["date"])["date"])
    r = FOMC.run(c, mask, 0.0002)
    out.append(Cand("fomc_bonds", "F1 IEF FOMC window", r, held(mask, r)))
    mask = ME.month_end_mask(c.index, 2)
    r = FOMC.run(c, mask, 0.0002)
    x = held(mask, r)
    out.append(
        Cand("month_end_treasuries", "M1 IEF last 2 sessions", r, x, registered={"exposure": x})
    )
    c = px["IEF"].dropna().loc["2007-12":]
    mask = NFP.event_mask(c.index, pd.read_csv(NFP.DATES, parse_dates=["date"])["date"], 0)
    r = FOMC.run(c, mask, 0.0002).loc["2008":]
    x = held(mask, r)
    out.append(Cand("nfp_bonds", "N1 IEF jobs-report day", r, x, registered={"exposure": x}))
    fx = load_bars(["UUP", "SPY", "EFA"])["close"][["UUP", "SPY", "EFA"]].dropna()
    pos = FXME.positions(fx[["SPY", "EFA"]])
    r = FXME.run(fx["UUP"], pos)
    x = pos.clip(lower=0).reindex(r.index).fillna(0)
    out.append(Cand("fx_month_end", "UUP month-end flow", r, x, registered={"exposure": x}))
    return out


def held(mask: pd.Series, r: pd.Series) -> pd.Series:
    return mask.reindex(r.index).fillna(False).astype(float)


def cross_asset_noise(st) -> list[Cand]:
    from horizon_trader.diversifiers import cross_asset_noise as CAN

    CAN.build_caches(CAN.PRIMARY)
    both = pd.concat([CAN.sleeve(t)[0] for t in CAN.PRIMARY], axis=1).fillna(0.0).mean(axis=1)
    # flat every night: no overnight exposure, so no financing
    return [Cand("cross_asset_noise", "TLT+GLD noise (intraday)", both, both * 0.0)]


# ------------------------------------------- dollar-neutral studies, captured from their main()

# study module -> {captured name prefix: (variant label, primary?)}; anything else is skipped
CAPTURED = {
    "rebalancing": {
        "P2 next open": ("P2 next open (primary)", True),
        "P1 MOC timing": ("P1 MOC", True),
    },
    "tug_of_war": {"S1": ("S1", True), "S2": ("S2", True), "S3": ("S3", True)},
    "st_reversal": {
        "R1": ("R1 weekly raw", True),
        "R2": ("R2 weekly within-industry", True),
        "R3": ("R3 monthly raw", True),
    },
    "earnings_premium": {"E1": ("E1 daily window", True), "E2": ("E2 monthly", False)},
    "ear_drift": {"EAR drift": ("EAR drift", True)},
    "insider_buys": {"I1": ("I1 cluster buys", True), "I2": ("I2 large buys", False)},
    "fx_carry": {"C1": ("C1 long 2 / short 2", True), "C2": ("C2 long top 2 only", False)},
    "dividend_month": {"dividend month": ("dividend month", True)},
    "xs_etf_momentum": {"SECT": ("SECT", True), "CTRY": ("CTRY", True)},
    "st_reversal_tier2": {
        "R1": ("R1 tier 2 (ranks 301-600)", False),
        "R2": ("R2 tier 2 within-industry", False),
    },
}
LONG_ONLY = {("fx_carry", "C2")}  # long-only variants inside otherwise dollar-neutral studies


def captured(study: str) -> list[Cand]:
    mod = importlib.import_module(f"horizon_trader.diversifiers.{study}")
    got: list[tuple[str, pd.Series]] = []
    real = E.evaluate

    def wrapper(cand, streams, name="candidate", **kw):
        got.append((name, cand.copy()))
        return real(cand, streams, name, **kw)

    E.evaluate, argv = wrapper, sys.argv
    sys.argv = [study]
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            mod.main()
    finally:
        E.evaluate, sys.argv = real, argv
    (S.cache_dir() / f"rescore_{study}.log").write_bytes(buf.getvalue().encode())
    out, seen = [], set()
    for name, r in got:
        hit = next((k for k in CAPTURED[study] if name.startswith(k)), None)
        if hit is None or hit in seen:  # first capture per prefix (insider runs I1 twice)
            continue
        seen.add(hit)
        label, primary = CAPTURED[study][hit]
        if (study, hit) in LONG_ONLY:
            out.append(Cand(study, label, r, ones(r), primary=primary))
        else:
            out.append(Cand(study, label, r, neutral=True, primary=primary))
    return out


# ---------------------------------------------------------------------------------- scoring


def summary(v: E.Verdict) -> dict:
    c = v.checks
    return {
        "D1 h1/h2": f"{c['sharpe_h1']:.2f}/{c['sharpe_h2']:.2f}",
        "D1": c["D1"],
        "D2": c["D2"],
        "D3 book->combo": "{:.2f}/{:.2f}->{:.2f}/{:.2f}".format(
            *c["book_sharpe_h1_h2"], *c["combo_sharpe_h1_h2"]
        ),
        "D3": c["D3"],
        "t": c["t"],
        "status": v.status,
    }


def final_status(study: str, registered: str, rescored: str) -> str:
    if RANK[rescored] > RANK[registered] and study not in AFTER_AMENDMENT_2:
        return min(rescored, "inconclusive", key=RANK.get)
    return rescored


def score(c: Cand, st: pd.DataFrame) -> dict:
    reg = E.evaluate(c.r, st, c.variant, overlay_financing=False, **c.registered)
    fin = {"dollar_neutral": True} if c.neutral else {"exposure": c.exposure}
    new = E.evaluate(c.r, st, c.variant, **fin)
    a, b = summary(reg), summary(new)
    row = {
        "study": c.study,
        "variant": c.variant,
        "primary": c.primary,
        "from": c.r.dropna().index[0].date(),
        "financing": c.financing,
    }
    row |= {f"registered {k}": x for k, x in a.items()}
    row |= {f"rescored {k}": x for k, x in b.items()}
    row["status after rescore"] = final_status(c.study, a["status"], b["status"])
    row["changed"] = row["status after rescore"] != a["status"]
    return row


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument(
        "--cash-aware-book",
        action="store_true",
        help="score against the book with idle cash credited (backtest.rescore_books output)",
    )
    args = p.parse_args()
    st = S.load()
    name = "rescore.csv"
    if args.cash_aware_book:
        book = pd.read_parquet(S.cache_dir() / "book_cash_aware.parquet")["book"]
        st["book"] = book.reindex(st.index)
        name = "rescore_cash_aware_book.csv"
    M.pit_data = functools.cache(M.pit_data)  # one load shared by the stock-panel studies
    builders = [
        etf_benchmark,
        crypto,
        etf_cta,
        vix_carry,
        overnight,
        auctions,
        windows,
        cross_asset_noise,
    ]
    rows = []
    for b in builders:
        print(f"building {b.__name__} ...", flush=True)
        rows += [score(c, st) for c in b(st)]
    for study in CAPTURED:
        print(f"re-running {study} ...", flush=True)
        rows += [score(c, st) for c in captured(study)]
    tab = pd.DataFrame(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    tab.to_csv(OUT / name, index=False, float_format="%.3f", lineterminator="\n")
    show = [
        "study",
        "variant",
        "registered D1 h1/h2",
        "registered D3 book->combo",
        "registered t",
        "registered status",
        "rescored D1 h1/h2",
        "rescored D2",
        "rescored D3 book->combo",
        "rescored t",
        "rescored status",
        "status after rescore",
    ]
    with pd.option_context("display.width", 300, "display.max_columns", 40):
        print(tab[show].round(2).to_string(index=False))
        print("\nchanged:\n", tab.loc[tab["changed"], show].round(2).to_string(index=False))
    print(f"wrote {OUT / name} ({len(tab)} variants, {np.sum(tab['changed'])} changed)")


if __name__ == "__main__":
    main()
