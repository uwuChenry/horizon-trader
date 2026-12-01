import clsx from "clsx";
import { useState } from "react";
import { ChevronDown, ChevronRight, CircleAlert, CircleCheck, CircleX, OctagonX, RefreshCw, Stethoscope } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { Sparkline } from "../components/charts";
import { Button, Callout, Card, CardTitle, Empty, ErrorState, Loading, PageHeader } from "../components/ui";
import { runHealthCheck, useLiveSummary, type Health, type HealthCheck, type LedgerHead, type LiveSummary } from "../lib/api";
import { clock, compact, money, pct, tone } from "../lib/format";

const STATUS_ICON = { ok: CircleCheck, warn: CircleAlert, bad: CircleX } as const;
const STATUS_TEXT = { ok: "text-pos", warn: "text-warn", bad: "text-neg" } as const;

/** Health checks, problems first; OK checks collapse into one line unless `collapseOk` is false. */
export function HealthList({ items, collapseOk = true }: { items: Health[]; collapseOk?: boolean }) {
  const [open, setOpen] = useState(!collapseOk);
  const order = { bad: 0, warn: 1, ok: 2 } as const;
  const sorted = [...items].sort((a, b) => order[a.status] - order[b.status]);
  const problems = sorted.filter((h) => h.status !== "ok");
  const okCount = items.length - problems.length;
  const shown = open ? sorted : problems;
  return (
    <div>
      {!problems.length && (
        <div className="flex items-center gap-2 py-1.5 text-[13px] font-medium text-pos">
          <CircleCheck className="size-4" /> All {items.length} checks OK
        </div>
      )}
      <div className="divide-y divide-line">
        {shown.map((h) => {
          const Icon = STATUS_ICON[h.status];
          return (
            <div key={h.name} className="flex min-w-0 items-start gap-2.5 py-2">
              <Icon className={clsx("mt-0.5 size-4 shrink-0", STATUS_TEXT[h.status])} />
              <div className="min-w-0 flex-1">
                <div className="truncate text-[13px] font-medium text-fg">{h.name}</div>
                <div className="text-xs text-muted">{h.detail}</div>
              </div>
            </div>
          );
        })}
      </div>
      {collapseOk && okCount > 0 && (
        <button onClick={() => setOpen((o) => !o)} className="mt-1 inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline">
          {open ? <ChevronDown className="size-3" /> : <ChevronRight className="size-3" />}
          {open ? "Hide OK checks" : `Show ${okCount} OK check${okCount > 1 ? "s" : ""}`}
        </button>
      )}
    </div>
  );
}

function HealthCard({ items }: { items: Health[] }) {
  const [live, setLive] = useState<HealthCheck | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const run = async () => {
    setRunning(true);
    setError(null);
    try {
      setLive(await runHealthCheck());
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setRunning(false);
    }
  };
  const when = live ? new Date(live.checked_at).toLocaleTimeString() : null;
  return (
    <Card className="min-w-0">
      <CardTitle
        sub={live ? `Live check at ${when}, with a read-only IB Gateway connection` : "Scheduled jobs and data, from the files on disk"}
        right={
          <Button onClick={run} disabled={running} className="shrink-0 whitespace-nowrap" title="Run every check now, with a live IB Gateway connection">
            <Stethoscope className={clsx("size-3.5", running && "animate-pulse")} /> {running ? "Checking…" : "Live check"}
          </Button>
        }
      >
        Health
      </CardTitle>
      {error && <ErrorState error={error} />}
      <HealthList items={live ? live.health : items} />
    </Card>
  );
}

const OBS_KEYS: [string, string][] = [
  ["quote", "quotes"],
  ["execution", "executions"],
  ["scanner", "scans"],
  ["api_error", "API errors"],
];

function ObservationsCard({ obs }: { obs: LiveSummary["observations"] }) {
  return (
    <Card className="min-w-0">
      <CardTitle sub="The 09:24 read-only observer session, last 14 logged days">IBKR connection</CardTitle>
      {obs.days.length ? (
        <div className="divide-y divide-line">
          {[...obs.days].reverse().map((d) => {
            const ok = (d.kinds.connected ?? 0) + (d.kinds.account ?? 0) > 0;
            const failed = d.kinds.connection_failed ?? 0;
            const parts = ok
              ? OBS_KEYS.filter(([k]) => d.kinds[k]).map(([k, label]) => `${compact(d.kinds[k])} ${label}`)
              : [failed ? "connection failed" : "no connection"];
            return (
              <div key={d.date} className="flex min-w-0 items-center gap-3 py-1.5 text-xs">
                <span className={clsx("size-2 shrink-0 rounded-full", ok ? "bg-pos" : failed ? "bg-neg" : "bg-faint")} />
                <span className="num w-20 shrink-0 text-muted">{d.date}</span>
                <span className={clsx("min-w-0 flex-1 truncate", ok ? "text-faint" : "text-neg")} title={JSON.stringify(d.kinds)}>
                  {parts.join(" · ") || "connected"}
                </span>
              </div>
            );
          })}
        </div>
      ) : (
        <Empty>No observations logged.</Empty>
      )}
    </Card>
  );
}

/** Drawdowns under 0.05% read as flat, not red. */
export const ddTone = (v: number | null) => (v !== null && v < -0.0005 ? "text-neg" : "text-muted");

/** A forward test's numbers now: at live prices when the API priced it (`l.live`), else as
 * booked by its last run. The benchmark comparison stays live-vs-live or booked-vs-booked. */
export function current(l: Pick<LedgerHead, "live" | "benchmarks" | "equity_now" | "day_pnl" | "day_return" | "return">) {
  const lv = l.live;
  const b = l.benchmarks?.[0];
  const lb = lv && b ? lv.benchmarks.find((x) => x.symbol === b.symbol) : undefined;
  const both = !!(lv && lb && lv.return !== null);
  const ret = lv?.return ?? l.return;
  const bret = b ? (both ? lb!.return : b.return) : null;
  const own = both ? lv!.return : l.return;
  return {
    equity: lv?.equity ?? l.equity_now,
    change: lv ? lv.change : l.day_pnl,
    changePct: lv ? lv.change_pct : l.day_return,
    ret,
    bench: b && bret !== null ? { symbol: b.symbol, ret: bret, diff: own !== null ? own - bret : null } : null,
    tag: lv ? (lv.asof ? `live ${clock(lv.asof)}` : lv.symbols ? "ledger marks" : "all cash") : null,
    since: lv?.since ?? null,
  };
}

function vsBench(l: LedgerHead) {
  const b = current(l).bench;
  return b && b.diff !== null ? { symbol: b.symbol, diff: b.diff, ret: b.ret } : null;
}

function FreshDot({ h }: { h?: Health }) {
  if (!h) return null;
  return <span title={h.detail} className={clsx("inline-block size-1.5 rounded-full", h.status === "ok" ? "bg-pos" : h.status === "warn" ? "bg-warn" : "bg-neg")} />;
}

function LedgerTable({ ledgers, health }: { ledgers: LedgerHead[]; health: Health[] }) {
  const navigate = useNavigate();
  const groups: [string, LedgerHead[]][] = [
    ["Position books (held for days to months)", ledgers.filter((l) => l.style !== "intraday")],
    ["Intraday (flat every night)", ledgers.filter((l) => l.style === "intraday")],
  ];
  const fresh = Object.fromEntries(health.map((h) => [h.name, h]));
  const anyLive = ledgers.some((l) => l.live);
  const th ="whitespace-nowrap px-3 py-2 text-[11px] font-medium uppercase tracking-wider text-faint";
  return (
    <div className="-mx-4 overflow-x-auto sm:-mx-5">
      <table className="w-full min-w-[760px] border-collapse text-[13px]">
        <thead>
          <tr className="border-b border-line">
            <th className={clsx(th, "pl-4 text-left sm:pl-5")}>Strategy</th>
            <th className={clsx(th, "text-right")}>Equity</th>
            <th className={clsx(th, "text-right")} title={anyLive ? "Now vs each ledger's last booked equity (the date shown)" : undefined}>
              {anyLive ? "Today" : "Last day"}
            </th>
            <th className={clsx(th, "text-right")}>Total</th>
            <th className={clsx(th, "text-right")}>vs benchmark</th>
            <th className={clsx(th, "text-right")}>Max DD</th>
            <th className={clsx(th, "text-right")}>Open</th>
            <th className={clsx(th, "w-28")}>Equity</th>
            <th className={clsx(th, "pr-4 text-right sm:pr-5")}>Updated</th>
          </tr>
        </thead>
        {groups.map(([title, rows]) =>
          rows.length ? (
            <tbody key={title}>
              <tr>
                <td colSpan={9} className="bg-panel-2/60 px-4 py-1.5 text-[11px] font-semibold uppercase tracking-wider text-muted sm:px-5">
                  {title}
                </td>
              </tr>
              {rows.map((l) => {
                if (l.error)
                  return (
                    <tr key={l.name} className="border-b border-line/60">
                      <td colSpan={9} className="px-4 py-2 text-neg sm:px-5">
                        {l.name}: {l.error}
                      </td>
                    </tr>
                  );
                const v = vsBench(l);
                const c = current(l);
                return (
                  <tr key={l.name} onClick={() => navigate(`/live/${l.name}`)} className="cursor-pointer border-b border-line/60 last:border-0 hover:bg-hover">
                    <td className="py-2.5 pl-4 pr-3 sm:pl-5">
                      <Link to={`/live/${l.name}`} onClick={(e) => e.stopPropagation()} className="font-medium text-fg hover:text-accent">
                        {l.label}
                      </Link>
                      <div className="mt-0.5 flex items-center gap-1.5 text-[11px] text-faint">
                        <span>{l.broker}</span>
                        <span>·</span>
                        <span className="num">since {l.start}</span>
                      </div>
                    </td>
                    <td className="num px-3 text-right font-medium text-fg" title={l.live ? `Booked ${money(l.equity_now, { cents: true })} on ${l.end}` : undefined}>
                      {money(c.equity)}
                      {c.tag && <div className="text-[11px] font-normal text-faint">{c.tag}</div>}
                    </td>
                    <td className={clsx("num px-3 text-right", tone(c.change))}>
                      {money(c.change, { sign: true, cents: true })}
                      <div className="text-[11px]">
                        {pct(c.changePct, 2, true)}
                        {c.since && <span className="text-faint"> · vs {c.since.slice(5)}</span>}
                      </div>
                    </td>
                    <td className={clsx("num px-3 text-right font-medium", tone(c.ret))}>{pct(c.ret, 2, true)}</td>
                    <td className="num px-3 text-right">
                      {v ? (
                        <>
                          <span className={tone(v.diff)}>{pct(v.diff, 2, true)}</span>
                          <div className="text-[11px] text-faint">{v.symbol} {pct(v.ret, 2, true)}</div>
                        </>
                      ) : (
                        <span className="text-faint">cash</span>
                      )}
                    </td>
                    <td className={clsx("num px-3 text-right", ddTone(l.max_dd))}>{pct(l.max_dd)}</td>
                    <td className="num px-3 text-right text-muted">
                      {l.open_positions || "–"}
                      {l.pending > 0 && <div className="text-[11px] text-warn">{l.pending} pending</div>}
                    </td>
                    <td className="px-3">
                      <Sparkline points={l.equity} height={28} />
                    </td>
                    <td className="num whitespace-nowrap py-2.5 pl-3 pr-4 text-right text-xs text-muted sm:pr-5">
                      <span className="inline-flex items-center gap-1.5">
                        <FreshDot h={fresh[`${l.name} ledger`]} /> {l.end}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          ) : null,
        )}
      </table>
    </div>
  );
}

export function LivePage() {
  const q = useLiveSummary();
  return (
    <>
      <PageHeader
        title="Live & paper"
        sub="Every forward test under data/live, its holdings at live Alpaca prices (IEX in the session, official closes otherwise). Click one for positions, trades and fills. Read-only; refreshes every minute."
        right={
          <Button onClick={() => q.refetch()}>
            <RefreshCw className={clsx("size-3.5", q.isFetching && "animate-spin")} /> Refresh
          </Button>
        }
      />
      {q.isLoading ? (
        <Loading />
      ) : q.error ? (
        <ErrorState error={q.error} />
      ) : (
        <div className="space-y-4">
          {q.data!.kill_switch && (
            <Callout tone="bad">
              <div className="flex items-center gap-2 font-semibold">
                <OctagonX className="size-4" /> Kill switch is ON (data/live/KILL). No orders will be placed until it is removed.
              </div>
            </Callout>
          )}
          <Card>
            <CardTitle sub="Equity is each ledger's virtual account; last day = change since the previous ledger update">Forward tests</CardTitle>
            {q.data!.ledgers.length ? <LedgerTable ledgers={q.data!.ledgers} health={q.data!.health} /> : <Empty>No ledgers under data/live yet.</Empty>}
          </Card>
          <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
            <HealthCard items={q.data!.health} />
            <ObservationsCard obs={q.data!.observations} />
          </div>
        </div>
      )}
    </>
  );
}
