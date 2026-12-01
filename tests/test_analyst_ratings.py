import numpy as np
import pandas as pd

from horizon_trader.analysts import archive
from horizon_trader.analysts import event_study as E

TZ = "America/New_York"
DAYS = pd.bdate_range("2026-03-02", periods=60)  # Mon 2 Mar ..


def et(s: str) -> pd.Timestamp:
    return pd.Timestamp(s, tz=TZ)


def test_rating_words_map_to_buy_hold_sell():
    cases = {
        "Buy": "buy", "Strong Buy": "buy", "Outperform": "buy", "Sector Outperform": "buy",
        "Overweight": "buy", "Positive": "buy", "Accumulate": "buy",
        "Hold": "hold", "Neutral": "hold", "Equal-Weight": "hold", "Market Perform": "hold",
        "Sector Weight": "hold", "In-Line": "hold", "Peer Perform": "hold",
        "Sell": "sell", "Underperform": "sell", "Underweight": "sell", "Reduce": "sell",
        "Sector Underperform": "sell", "": "other", None: "other",
    }  # fmt: skip
    for word, label in cases.items():
        assert archive.bucket(word) == label, word


def test_entry_is_the_first_open_after_the_note_and_reaction_starts_at_the_last_close():
    ts = pd.Series(
        [et("2026-03-03 07:15"), et("2026-03-03 11:00"), et("2026-03-03 17:30"),
         et("2026-03-03 09:30"), et("2026-03-07 10:00")]
    )  # fmt: skip
    entry, prev = E.session_rows(ts, DAYS)
    # pre-market Tue -> Tue open, from Mon close; in session -> Wed open, from Mon close;
    # after the close -> Wed open, from Tue close; stamped 9:30:00 -> Wed; Saturday -> Monday
    assert list(entry) == [1, 2, 2, 2, 5]
    assert list(prev) == [0, 0, 1, 0, 4]


def test_universe_month_is_the_last_month_end_strictly_before_the_note():
    ends = [pd.Timestamp("2026-01-30"), pd.Timestamp("2026-02-27")]
    ts = pd.Series([et("2026-02-27 08:00"), et("2026-02-28 08:00"), et("2026-01-15 08:00")])
    got = E.month_end_before(ts, ends)
    assert got.iloc[0] == ends[0]  # on the month-end day itself: the previous month's list
    assert got.iloc[1] == ends[1]
    assert pd.isna(got.iloc[2])


def _panels(cols: dict[str, np.ndarray]) -> dict:
    close = pd.DataFrame(cols, index=DAYS)
    return {"close": close, "adj": close, "adj_open": close, "factor": close * 0 + 1}


def test_rename_is_spliced_and_the_new_symbols_earlier_security_never_leaks_in():
    old = np.r_[np.linspace(100, 109, 10), [np.nan] * 50]
    new = np.r_[[15.0] * 6, [np.nan] * 4, np.linspace(110, 159, 50)]  # a muni fund, then us
    px = _panels({"OLD": old, "NEW": new})
    uni = pd.DataFrame({"date": [DAYS[5], DAYS[20]], "ticker": ["OLD", "NEW"], "cik": ["c1", "c1"]})
    cpx = E.company_prices(uni, px, {"c1": "NEW"})
    s = cpx["adj"]["c1"]
    assert s.iloc[:10].tolist() == old[:10].tolist()
    assert s.iloc[10:].tolist() == new[10:].tolist()
    assert not (s == 15.0).any()


def test_a_share_class_that_still_trades_is_not_spliced():
    a = np.linspace(100, 159, 60)
    b = a * 1500  # BRK.A next to BRK.B: mixing them would be a 1500x jump
    px = _panels({"BRK.B": a, "BRK.A": b})
    uni = pd.DataFrame(
        {"date": [DAYS[5], DAYS[20]], "ticker": ["BRK.A", "BRK.B"], "cik": ["c1", "c1"]}
    )
    cpx = E.company_prices(uni, px, {"c1": "BRK.B"})
    assert cpx["adj"]["c1"].tolist() == a.tolist()


def _targets(rows):
    df = pd.DataFrame(rows, columns=["ts", "cik", "firm", "target_adj"])
    df["ts"] = pd.to_datetime(df["ts"]).dt.tz_localize(TZ)
    return df


def test_consensus_is_the_median_of_each_firms_latest_target_with_three_firms():
    tg = _targets(
        [
            ("2026-01-05 08:00", "c1", "A", 100.0),
            ("2026-02-10 08:00", "c1", "A", 120.0),  # A's latest
            ("2026-02-11 08:00", "c1", "B", 90.0),
            ("2026-02-12 08:00", "c1", "C", 200.0),
            ("2026-02-12 08:00", "c2", "A", 50.0),  # c2: one firm only
            ("2025-01-02 08:00", "c1", "D", 999.0),  # older than 365 days
        ]
    )
    got = E.consensus(tg, pd.Timestamp("2026-02-27"), {"c1", "c2"})
    assert got.to_dict() == {"c1": 120.0}


def test_consensus_at_a_month_end_ignores_anything_dated_that_day_or_later():
    base = [
        ("2026-02-10 08:00", "c1", "A", 120.0),
        ("2026-02-11 08:00", "c1", "B", 90.0),
        ("2026-02-12 08:00", "c1", "C", 200.0),
    ]
    m = pd.Timestamp("2026-02-27")
    before = E.consensus(_targets(base), m, {"c1"})
    future = base + [
        ("2026-02-27 07:00", "c1", "A", 500.0),  # the month-end morning: excluded
        ("2026-03-02 08:00", "c1", "B", 500.0),
        ("2026-03-02 08:00", "c1", "E", 500.0),
    ]
    assert E.consensus(_targets(future), m, {"c1"}).equals(before)


def test_equal_weight_universe_return_runs_from_the_entry_open_to_the_close_h_days_later():
    close = pd.DataFrame({"A": np.arange(60.0) + 100, "B": np.full(60, 50.0)}, index=DAYS)
    opn = close - 1.0
    px = {"adj": close, "adj_open": opn}
    uni = pd.DataFrame({"date": [DAYS[0], DAYS[0]], "ticker": ["A", "B"]})
    pairs = pd.DataFrame({"month_end": [DAYS[0]], "entry": [10]})
    got = E.ew_universe_returns(pairs, uni, px, horizons=(1, 5))
    a1, b1 = close.iat[10, 0] / opn.iat[10, 0] - 1, 50 / 49 - 1
    a5 = close.iat[14, 0] / opn.iat[10, 0] - 1
    assert np.isclose(got.at[0, "ew_1d"], (a1 + b1) / 2)
    assert np.isclose(got.at[0, "ew_5d"], (a5 + b1) / 2)
