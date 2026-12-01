import clsx from "clsx";
import { useMemo, useState, type ReactNode } from "react";
import { ArrowLeft, Moon, TriangleAlert } from "lucide-react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { Bars, CandleChart, TimeChart, type Mark, type PriceLine } from "../components/charts";
import { Callout, Card, CardTitle, DataTable, Empty, ErrorState, Kpi, Loading, PageHeader, Segmented, Select } from "../components/ui";
import { useLedger, useLedgerDay, type LedgerDetail, type Position, type Table } from "../lib/api";
import { clock, fixed, isNum, money, pct, tone } from "../lib/format";
import { tokens } from "../lib/theme";
import { current, ddTone } from "./Live";

// ---------------------------------------------------------------- cell renderers

const usd = (sign = false) => (v: unknown) => <span className={clsx("num", sign && tone(v))}>{money(v, { sign, cents: true })}</span>;
const price = (v: unknown) => <span className="num">{isNum(v) ? fixed(v, Math.abs(v) < 1 ? 4 : 2) : "–"}</span>;
const signedPct = (v: unknown) => <span className={clsx("num", tone(v))}>{pct(v, 2, true)}</span>;
const qty = (v: unknown) => <span className={clsx("num", tone(v))}>{isNum(v) ? fixed(v, Number.isInteger(v) ? 0 : 4, true) : "–"}</span>;
/** Slippage in cents per share; positive = worse than the reference price. */
const cents = (v: unknown) =>
  isNum(v) ? (
    <span className={clsx("num", v > 0.05 ? "text-neg" : v < -0.05 ? "text-pos" : "text-muted")}>
      {v > 0 ? "+" : ""}
      {v.toFixed(1)}c
    </span>
  ) : (
    <span className="text-faint">–</span>
  );
const when = (v: unknown) => (typeof v === "string" ? <span className="num">{`${v.slice(5, 10)} ${v.slice(11, 16)}`}</span> : "–");
const side = (v: unknown) => (v === 1 ? <span className="text-pos">long</span> : v === -1 ? <span className="text-neg">short</span> : "–");

function toTable<T extends Record<string, unknown>>(rows: T[], columns: (keyof T & string)[]): Table {
  return { columns, rows: rows.map((r) => columns.map((c) => r[c])), total: rows.length };
}

// ---------------------------------------------------------------- shared cards

function Section({ title, sub, right, children }: { title: ReactNode; sub?: ReactNode; right?: ReactNode; children: ReactNode }) {
  return (
    <Card className="min-w-0">
      <CardTitle sub={sub} right={right}>
        {title}
      </CardTitle>
      {children}
    </Card>
  );
}

function EquityChart({ l, height = 300 }: { l: LedgerDetail; height?: number }) {
  const k = tokens();
  return (
    <TimeChart
      title={l.benchmarks.length ? `Equity vs ${l.benchmarks.map((b) => b.symbol).join(", ")} (rescaled)` : "Equity"}
      height={height}
      lines={[
        { name: "ledger", points: l.equity },
        ...l.benchmarks.map((b, i) => ({ name: b.symbol, points: b.points, color: i ? k.violet : k.faint, dashed: true })),
      ]}
    />
  );
}

function FillsCard({ fills }: { fills: Table }) {
  return (
    <Section
      title="Fills"
      sub="Most recent first. Slip = cents per share worse (+) or better (−) than “slip vs”: the day's open for at-the-open orders, else the signal or trigger price. Sized at = the price the order was sized on"
    >
      <DataTable
        data={fills}
        dense
        maxHeight={360}
        columns={fills.columns.map((c) => ({
          key: c,
          label: ({ slip_c: "slip", ref: "slip vs", ref_price: "sized at", open_price: "open" } as Record<string, string>)[c] ?? c.replaceAll("_", " "),
          render:
            c === "time"
              ? (v: unknown) => <span className="num">{typeof v === "string" ? v.slice(0, 16).replace("T", " ") : "–"}</span>
              : c === "quantity"
                ? qty
                : c === "slip_c"
                  ? cents
                  : ["price", "ref", "ref_price", "open_price"].includes(c)
                    ? price
                    : c.includes("commission")
                      ? usd()
                      : undefined,
        }))}
      />
    </Section>
  );
}

function PairCard({ l }: { l: LedgerDetail }) {
  if (!l.pair_trades) return null;
  return (
    <Section
      title={`Same pick on ${l.pair_label}`}
      sub="Matched on entry date and symbol. Entry diff = how many cents worse (+) the other broker filled; paper fills on both are simulated, so this tests mechanics, not real slippage"
    >
      <DataTable
        data={l.pair_trades}
        dense
        maxHeight={320}
        columns={[
          { key: "date", label: "date" },
          { key: "symbol", label: "symbol" },
          { key: "side", label: "side", render: side },
          { key: "entry", label: "entry here", render: price },
          { key: "other_entry", label: "entry there", render: price },
          { key: "entry_diff_c", label: "entry diff", render: cents },
          { key: "exit", label: "exit here", render: price },
          { key: "other_exit", label: "exit there", render: price },
          { key: "pnl", label: "net here", render: usd(true) },
          { key: "other_pnl", label: "net there", render: usd(true) },
          { key: "pnl_diff", label: "difference", render: usd(true) },
        ]}
      />
    </Section>
  );
}

function PairFillsCard({ l }: { l: LedgerDetail }) {
  if (!l.pair_fills) return null;
  return (
    <Section
      title={`Same orders on ${l.pair_label}`}
      sub="Matched on date, symbol and direction (quantities summed, prices volume-weighted). Diff = how many basis points worse (+) the other ledger filled"
    >
      <DataTable
        data={l.pair_fills}
        dense
        maxHeight={320}
        columns={[
          { key: "date", label: "date" },
          { key: "symbol", label: "symbol" },
          { key: "side", label: "side", render: (v) => (v === 1 ? <span className="text-pos">buy</span> : <span className="text-neg">sell</span>) },
          { key: "qty", label: "qty here", render: (v) => <span className="num">{fixed(v, 4)}</span> },
          { key: "price", label: "price here", render: price },
          { key: "other_qty", label: "qty there", render: (v) => <span className="num">{fixed(v, 4)}</span> },
          { key: "other_price", label: "price there", render: price },
          {
            key: "diff_bps",
            label: "diff",
            render: (v) => <span className={clsx("num", isNum(v) && v > 0.5 ? "text-neg" : isNum(v) && v < -0.5 ? "text-pos" : "text-muted")}>{fixed(v, 1, true)} bp</span>,
          },
        ]}
      />
    </Section>
  );
}

// ---------------------------------------------------------------- position books

function PositionsTable({ positions }: { positions: Position[] }) {
  const data = toTable(positions as unknown as Record<string, unknown>[], [
    "symbol", "qty", "avg_cost", "last", "value", "cost", "unrealized", "unrealized_pct", "weight", "opened", "mark_date", "mark_source", "mark_time", "mark_live", "reconciled", "unit",
  ]);
  return (
    <DataTable
      data={data}
      maxHeight={null}
      columns={[
        {
          key: "symbol",
          label: "symbol",
          render: (v, r) => (
            <span className="inline-flex items-center gap-1.5 font-medium">
              {String(v)}
              {r.unit === "contracts" && <span className="rounded bg-panel-2 px-1 text-[10px] text-muted">option</span>}
              {r.reconciled === false && (
                <span title="Fills don't add up to this quantity (state.json is the source of truth)">
                  <TriangleAlert className="size-3.5 text-warn" />
                </span>
              )}
            </span>
          ),
        },
        { key: "qty", label: "qty", render: (v) => <span className="num">{isNum(v) ? fixed(v, Number.isInteger(v) ? 0 : 4) : "–"}</span> },
        { key: "avg_cost", label: "avg cost", render: price },
        {
          key: "last",
          label: "last",
          render: (v, r) => (
            <span
              className={clsx("num", r.mark_live === false && typeof r.mark_source === "string" && "text-muted")}
              title={r.mark_source ? `${r.mark_source}, ${typeof r.mark_time === "string" ? clock(r.mark_time) : r.mark_date}` : "no price"}
            >
              {isNum(v) ? fixed(v, 2) : "–"}
            </span>
          ),
        },
        { key: "value", label: "value", render: usd() },
        { key: "cost", label: "cost", render: usd() },
        { key: "unrealized", label: "unrealized", render: usd(true) },
        { key: "unrealized_pct", label: "unreal. %", render: signedPct },
        { key: "weight", label: "weight", render: (v) => <span className="num">{pct(v)}</span> },
        { key: "opened", label: "opened", render: (v) => <span className="num text-muted">{typeof v === "string" ? v.slice(0, 10) : "–"}</span> },
      ]}
    />
  );
}

function ClosedTable({ closed }: { closed: Table }) {
  const day = (v: unknown) => <span className="num text-muted">{typeof v === "string" ? v.slice(0, 10) : "–"}</span>;
  return (
    <DataTable
      data={closed}
      maxHeight={420}
      columns={[
        {
          key: "symbol",
          label: "symbol",
          render: (v, r) => (
            <span className="inline-flex items-center gap-1.5 font-medium">
              {String(v)}
              {r.unit === "contracts" && <span className="rounded bg-panel-2 px-1 text-[10px] text-muted">option</span>}
              {isNum(r.qty) && r.qty < 0 && <span className="rounded bg-panel-2 px-1 text-[10px] text-muted">short</span>}
            </span>
          ),
        },
        { key: "qty", label: "qty", render: (v) => <span className="num">{isNum(v) ? fixed(v, Number.isInteger(v) ? 0 : 4) : "–"}</span> },
        { key: "avg_cost", label: "avg cost", render: price },
        { key: "exit", label: "exit", render: price },
        { key: "value", label: "value", render: usd() },
        { key: "cost", label: "cost", render: usd() },
        { key: "realized", label: "realized", render: usd(true) },
        { key: "realized_pct", label: "realized %", render: signedPct },
        { key: "commissions", label: "fees", render: usd() },
        { key: "net_pct", label: "net %", render: signedPct },
        { key: "opened", label: "opened", render: day },
        { key: "closed", label: "closed", render: day },
        { key: "days", label: "days", render: (v) => <span className="num text-muted">{isNum(v) ? v : "–"}</span> },
      ]}
    />
  );
}

function PositionView({ l }: { l: LedgerDetail }) {
  const t = l.totals;
  const mark = l.positions.find((p) => p.mark_date);
  const lv = l.live;
  const equityNow = lv?.equity ?? l.equity_now;
  const cashW = l.cash !== null && equityNow ? l.cash / equityNow : null;
  const marked =
    lv && lv.live_symbols
      ? `live (${lv.sources.join(", ")}; newest ${clock(lv.asof)})${lv.live_symbols < lv.symbols ? `; ${lv.symbols - lv.live_symbols} at the ledger's marks (grey)` : ""}`
      : `at ${mark ? `${mark.mark_source} ${mark.mark_date}` : "the last close"}`;
  return (
    <>
      <div className="grid gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <Card className="min-w-0">
          <EquityChart l={l} />
        </Card>
        <Section title="Allocation" sub={lv?.asof ? "Weight of equity at live prices" : "Weight of equity at the last marks"}>
          {l.positions.length ? (
            <Bars
              format={(v) => pct(v)}
              rows={[
                ...l.positions.map((p) => ({ label: p.symbol, value: p.weight ?? 0, note: p.last === null ? "no price" : undefined })),
                ...(cashW !== null ? [{ label: "cash", value: cashW, tone: (cashW >= 0 ? "pos" : "neg") as "pos" | "neg" }] : []),
              ]}
            />
          ) : (
            <Empty>Flat: all cash.</Empty>
          )}
        </Section>
      </div>
      <Section
        title="Positions"
        sub={
          <>
            Quantity from the ledger, average cost from its fills (split-adjusted), marked {marked}. Refreshes every minute; hover a price for its source.
          </>
        }
      >
        {l.positions.length ? (
          <>
            <PositionsTable positions={l.positions} />
            <div className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-xs text-muted">
              <span>
                Invested <span className="num text-fg">{money(t.invested)}</span>
              </span>
              <span>
                Cash <span className="num text-fg">{money(l.cash)}</span>
              </span>
              <span>
                Unrealized <span className={clsx("num", tone(t.unrealized))}>{money(t.unrealized, { sign: true, cents: true })}</span>
              </span>
              <span>
                Realized <span className={clsx("num", tone(t.realized))}>{money(t.realized, { sign: true, cents: true })}</span>
              </span>
              {t.unpriced.length > 0 && <span className="text-warn">No price for {t.unpriced.join(", ")}</span>}
            </div>
          </>
        ) : (
          <Empty>No open positions.</Empty>
        )}
      </Section>
      {!!l.pending.length && (
        <Section title="Pending orders" sub="Queued for the next open">
          <div className="divide-y divide-line">
            {l.pending.map((p, i) => (
              <div key={i} className="flex justify-between py-1.5 text-[13px]">
                <span className={clsx("font-medium", p.quantity >= 0 ? "text-pos" : "text-neg")}>
                  {p.quantity >= 0 ? "BUY" : "SELL"} {p.symbol}
                </span>
                <span className="num text-muted">
                  {fixed(Math.abs(p.quantity), 4)}
                  {p.ref_price != null && <> @ ~{fixed(p.ref_price)}</>} · signal {p.asof}
                </span>
              </div>
            ))}
          </div>
        </Section>
      )}
      <PairFillsCard l={l} />
      {l.closed && (
        <Section
          title="Closed positions"
          sub={
            <>
              One row per position, from the first fill until it was flat again (newest first). Avg cost and exit are volume-weighted fill prices (split-adjusted); value = what it was closed for; realized = value − cost, before commissions; net % after them. Partial sells of positions still open count in the Realized total
              above, not here.
            </>
          }
        >
          <ClosedTable closed={l.closed} />
        </Section>
      )}
    </>
  );
}

// ---------------------------------------------------------------- intraday

function TradesTable({ trades, onPick, picked }: { trades: Table; onPick: (date: string) => void; picked: string | null }) {
  const idx = trades.columns.indexOf("entry_time");
  const sel = picked ? trades.rows.findIndex((r) => String(r[idx]).startsWith(picked)) : null;
  const hasR = trades.rows.some((r) => isNum(r[trades.columns.indexOf("R")]));
  return (
    <DataTable
      data={trades}
      dense
      maxHeight={360}
      selected={sel}
      onRowClick={(_, r) => onPick(String(r.entry_time).slice(0, 10))}
      columns={[
        { key: "entry_time", label: "entry", render: when },
        { key: "symbol", label: "symbol", render: (v, r) => <span className="inline-flex items-center gap-1 font-medium">{String(v)}{r.overnight === true && <span title="Held overnight: not closed the same day"><Moon className="size-3 text-warn" /></span>}</span> },
        { key: "side", label: "side", render: side },
        { key: "qty", label: "qty" },
        ...(hasR ? [{ key: "level", label: "trigger", render: price }] : []),
        { key: "entry_px", label: "entry", render: price },
        { key: "entry_slip_c", label: "slip in", render: cents },
        { key: "exit_time", label: "exit", render: when },
        { key: "exit_px", label: "exit px", render: price },
        { key: "exit_slip_c", label: "slip out", render: cents },
        ...(hasR ? [{ key: "R", label: "R", render: (v: unknown) => <span className={clsx("num", tone(v))}>{fixed(v, 2, true)}</span> }] : []),
        { key: "bps", label: "bps", render: (v) => <span className={clsx("num", tone(v))}>{fixed(v, 1, true)}</span> },
        { key: "costs", label: "fees", render: usd() },
        { key: "pnl", label: "net", render: usd(true) },
      ]}
    />
  );
}

function DayView({ l, date, onDate }: { l: LedgerDetail; date: string | null; onDate: (d: string) => void }) {
  const [symbol, setSymbol] = useState<string | null>(null);
  const q = useLedgerDay(l.name, date, symbol);
  const k = tokens();
  const d = q.data;
  const marks = useMemo<Mark[]>(
    () =>
      (d?.fills ?? []).map((f) => {
        const here = f.broker === l.broker;
        return {
          t: f.t,
          text: `${here ? "" : f.broker.split(" ")[0] + " "}${f.qty > 0 ? "B" : "S"} ${fixed(f.price, 2)}`,
          color: here ? k.accent : k.violet,
          position: f.qty > 0 ? "belowBar" : "aboveBar",
          shape: f.qty > 0 ? "arrowUp" : "arrowDown",
        };
      }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [d, l.broker],
  );
  const lines = useMemo<PriceLine[]>(() => {
    const p = d?.plan;
    if (!p) return [];
    const out: PriceLine[] = [{ price: p.level, color: k.accent, title: "trigger" }, { price: p.stop_px, color: k.neg, title: "stop", dashed: true }];
    if (isNum(p.or_high) && p.or_high !== p.level) out.push({ price: p.or_high, color: k.faint, title: "OR high", dashed: true });
    if (isNum(p.or_low) && p.or_low !== p.level) out.push({ price: p.or_low, color: k.faint, title: "OR low", dashed: true });
    return out;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [d]);
  const overlays = useMemo(() => {
    const color: Record<string, string> = { upper: k.warn, lower: k.warn, vwap: k.violet, price: k.text };
    return (d?.bands ?? [])
      .filter((b) => b.name !== "price" || !d?.candles.length)
      .map((b) => ({ name: b.name, points: b.points, color: color[b.name], dashed: b.name !== "price" }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [d]);
  return (
    <Section
      title="Day view"
      sub="Massive minute bars (they arrive with the next morning's download), this ledger's fills (blue) and the paired broker's (violet)"
      right={
        <div className="flex flex-wrap items-center gap-2">
          {d && d.symbols.length > 1 && <Segmented value={d.symbol ?? ""} onChange={(v) => setSymbol(v)} options={d.symbols.map((s) => ({ value: s, label: s }))} />}
          <Select
            value={date ?? ""}
            onChange={(v) => {
              setSymbol(null);
              onDate(v);
            }}
            options={l.trading_days.map((x) => ({ value: x, label: x }))}
          />
        </div>
      }
    >
      {!date ? (
        <Empty>No sessions yet.</Empty>
      ) : q.isLoading ? (
        <Loading />
      ) : q.error ? (
        <ErrorState error={q.error} />
      ) : !d?.symbol ? (
        <Empty>Nothing traded or planned on {date}.</Empty>
      ) : (
        <div className="space-y-3">
          {d.plan && (
            <div className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-muted">
              <span>
                Pick <span className="font-medium text-fg">{d.plan.ticker}</span> {d.plan.side > 0 ? "long" : "short"}
              </span>
              <span>
                trigger <span className="num text-fg">{fixed(d.plan.level)}</span>
              </span>
              <span>
                stop <span className="num text-fg">{fixed(d.plan.stop_px)}</span>
              </span>
              <span>
                {d.plan.qty} sh{isNum(d.plan.relvol) && <> · relvol {fixed(d.plan.relvol, 1)}x</>}
              </span>
              {d.plan.decision && <span>runner: {d.plan.decision}</span>}
            </div>
          )}
          {d.candles.length ? (
            <CandleChart candles={d.candles} marks={marks} lines={lines} overlays={overlays} volume height={420} />
          ) : overlays.length ? (
            <>
              <Callout tone="info">Minute bars for {date} aren't downloaded yet; showing the runner's own checks.</Callout>
              <TimeChart intraday fmt="num" height={300} lines={overlays} />
            </>
          ) : (
            <Empty>Minute bars for {date} arrive with the next morning's Massive download.</Empty>
          )}
          {d.checks && (
            <DataTable
              data={d.checks}
              dense
              maxHeight={260}
              columns={d.checks.columns.map((c) => ({ key: c, render: ["price", "upper", "lower", "vwap"].includes(c) ? price : undefined }))}
            />
          )}
        </div>
      )}
    </Section>
  );
}

function IntradayView({ l }: { l: LedgerDetail }) {
  const [params, setParams] = useSearchParams();
  const day = params.get("day");
  const setDay = (d: string) => setParams((p) => (p.set("day", d), p), { replace: true });
  const date = day && l.trading_days.includes(day) ? day : (l.trading_days[0] ?? null);
  return (
    <>
      <div className="grid gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <Card className="min-w-0">
          <TimeChart title="Daily P&L" height={260} lines={[{ name: "P&L", points: l.daily_pnl, kind: "histogram", signColors: true }]} zeroLine />
        </Card>
        <Card className="min-w-0">
          <EquityChart l={l} height={260} />
        </Card>
      </div>
      <Section
        title="Trades"
        sub="One row per round trip. Slip = cents per share worse (+) or better (−) than the trigger or signal price. Click a row to open that day below"
      >
        {l.trades ? <TradesTable trades={l.trades} onPick={setDay} picked={date} /> : <Empty>No completed trades yet.</Empty>}
      </Section>
      <DayView l={l} date={date} onDate={setDay} />
      <PairCard l={l} />
    </>
  );
}

// ---------------------------------------------------------------- page

function Kpis({ l }: { l: LedgerDetail }) {
  const now = current(l);
  const b = now.bench;
  const c = l.commissions;
  const s = l.trade_stats;
  const common = (
    <>
      <Kpi
        label="Equity"
        value={money(now.equity)}
        sub={l.live ? `${now.tag} · booked ${money(l.equity_now)}` : `from ${money(l.start_equity)}`}
      />
      <Kpi
        label={l.live ? "Today" : "Last day"}
        value={money(now.change, { sign: true, cents: true })}
        tone={tone(now.change)}
        sub={`${pct(now.changePct, 2, true)}${now.since ? ` vs booked ${now.since}` : ""}`}
      />
      <Kpi label="Total return" value={pct(now.ret, 2, true)} tone={tone(now.ret)} sub={b ? `${b.symbol} ${pct(b.ret, 2, true)}` : `${l.days} days`} />
      <Kpi label="Max drawdown" value={pct(l.max_dd)} tone={ddTone(l.max_dd)} />
    </>
  );
  if (l.style === "intraday")
    return (
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {common}
        <Kpi label="Trades" value={s ? String(s.trades) : "0"} sub={s ? `${pct(s.win_rate, 0)} winners${s.overnight ? ` · ${s.overnight} overnight` : ""}` : undefined} />
        <Kpi label="Avg per trade" value={money(s?.avg, { sign: true, cents: true })} tone={tone(s?.avg)} sub={isNum(s?.avg_R) ? `${fixed(s!.avg_R, 2, true)} R` : undefined} />
        <Kpi label="Avg entry slip" value={isNum(s?.avg_entry_slip_c) ? `${fixed(s!.avg_entry_slip_c, 1, true)}c` : "–"} sub="per share, + = worse than signal" />
        <Kpi label="Commissions" value={money(c?.actual, { cents: true })} sub={c ? `model ${money(c.modeled, { cents: true })}` : undefined} />
      </div>
    );
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      {common}
      <Kpi label="Unrealized" value={money(l.totals.unrealized, { sign: true, cents: true })} tone={tone(l.totals.unrealized)} sub={`${l.positions.length} positions`} />
      <Kpi
        label="Realized"
        value={money(l.totals.realized, { sign: true, cents: true })}
        tone={tone(l.totals.realized)}
        sub={isNum(l.totals.realized_pct) ? `${pct(l.totals.realized_pct, 2, true)} on closed cost` : undefined}
      />
      <Kpi label="Cash" value={money(l.cash)} sub={l.pending.length ? `${l.pending.length} pending orders` : undefined} />
      <Kpi label="Commissions" value={money(c?.actual, { cents: true })} sub={c ? `${c.orders} fills · model ${money(c.modeled, { cents: true })}` : undefined} />
    </div>
  );
}

export function LedgerPage() {
  const { name = "" } = useParams();
  const q = useLedger(name);
  const l = q.data;
  return (
    <>
      <Link to="/live" className="mb-3 inline-flex items-center gap-1 text-xs font-medium text-muted hover:text-fg">
        <ArrowLeft className="size-3" /> All forward tests
      </Link>
      {q.isLoading ? (
        <Loading />
      ) : q.error ? (
        <ErrorState error={q.error} />
      ) : (
        l && (
          <>
            <PageHeader
              eyebrow={
                <span className="inline-flex flex-wrap items-center gap-2">
                  <span className="rounded-full bg-panel-2 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wider text-muted">{l.broker}</span>
                  <span className="num">
                    {l.start} → {l.end} · {l.days} days
                  </span>
                  {l.account && <span className="num">account {l.account}</span>}
                </span>
              }
              title={l.label}
              sub={l.about}
            />
            <div className="space-y-4">
              <Kpis l={l} />
              {l.style === "intraday" ? <IntradayView l={l} /> : <PositionView l={l} />}
              {l.ideas && (
                <Section title="Journal ideas" sub="The retired journal follower: every idea, opened or skipped, and why">
                  <DataTable data={l.ideas} dense maxHeight={320} columns={l.ideas.columns.map((c) => ({ key: c, render: c === "cost" ? usd() : undefined }))} />
                </Section>
              )}
              {l.fills && <FillsCard fills={l.fills} />}
            </div>
          </>
        )
      )}
    </>
  );
}
