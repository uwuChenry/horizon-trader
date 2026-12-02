import clsx from "clsx";
import { Minus, TrendingDown, TrendingUp } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Markdown } from "../components/Markdown";
import { Callout, Card, CardTitle, DataTable, Empty, ErrorState, Kpi, KpiRow, Loading, PageHeader, Segmented, Select, Tabs } from "../components/ui";
import {
  useJournalV2,
  useJournalV2Day,
  type JournalV2Day,
  type JournalV2Payload,
  type Table,
  type V2CallMeta,
  type V2DayRow,
  type V2Stat,
} from "../lib/api";
import { compact, fixed, money, pct, tone } from "../lib/format";
import { columnOptions, FilterBar, filterTable, hitStats, HORIZONS, JournalVersion, type Horizon } from "./Journal";

const BASE = "research/journal_v2/README.md";
const KEYS = ["SPY_1", "QQQ_1", "SPY_5", "QQQ_5", "SPY_20", "QQQ_20"];
const SOURCES = ["astra", "claude"];

const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

/** "gpt-6.2-astra" -> "GPT-6.2 Astra", "claude-opus-5-5" -> "Claude Opus 5.5" */
function modelName(id?: string | null) {
  if (!id) return "";
  const p = id.split("-");
  if (p[0] === "gpt") return `GPT-${p[1]} ${p.slice(2).map(cap).join(" ")}`;
  if (p[0] === "claude") return `Claude ${cap(p[1])} ${p.slice(2).join(".")}`;
  return id;
}

function Dir({ d, p }: { d: string; p?: number | null }) {
  const Icon = d === "up" ? TrendingUp : d === "down" ? TrendingDown : Minus;
  return (
    <span className={clsx("inline-flex items-center gap-1.5", d === "up" ? "text-pos" : d === "down" ? "text-neg" : "text-faint")}>
      <Icon className="size-3.5" />
      <span className="font-medium">{d === "none" ? "no call" : d}</span>
      {p != null && <span className="num text-muted">{fixed(p, Number.isInteger(p) ? 0 : 1)}%</span>}
    </span>
  );
}

function usageLine(m: V2CallMeta) {
  const bits = [m.effort ? `${m.model} (${m.effort})` : m.model];
  bits.push(m.web ? `web search${m.web_searches != null ? `: ${m.web_searches} searches` : ""}` : "no tools");
  if (m.turns) bits.push(`${m.turns} turns`);
  if (m.started && m.finished) bits.push(`${m.started.slice(11, 16)}–${m.finished.slice(11, 16)} ET`);
  if (m.input_tokens != null) {
    const cached = m.cached_input_tokens && m.input_tokens ? ` (${pct(m.cached_input_tokens / m.input_tokens, 0)} cached)` : "";
    bits.push(`${compact(m.input_tokens)} tokens in${cached} · ${compact(m.output_tokens)} out`);
  }
  if (m.cost_usd != null) bits.push(`$${m.cost_usd.toFixed(2)}`);
  return bits.join(" · ");
}

/** Scorecard rows of the current test segment (the latest day's prompt_sha). */
function segmentRows(data: JournalV2Payload) {
  const seg = data.days.find((d) => d.complete)?.prompt_sha;
  const rows = (data.summary?.rows ?? []).filter((r) => !r.segment || r.segment === seg);
  return { seg, rows, get: (src: string, h: number) => rows.find((r) => r.source === src && r.horizon === h) };
}

function Scorecard({ data }: { data: JournalV2Payload }) {
  const { seg, get } = segmentRows(data);
  const v = get("vote", 1);
  const a = get("astra", 1);
  const c = get("claude", 1);
  const days = data.days.filter((d) => d.complete && d.prompt_sha === seg).length;
  const best = v?.scored ? Math.max(v.always_up ?? 0, v.always_down ?? 0) : null;
  const possible = (v?.days ?? 0) * 2; // SPY and QQQ each day
  const hit = (s: V2Stat | undefined, label: string) => (
    <Kpi
      label={label}
      value={s?.scored ? pct(s.hit_rate, 0) : "–"}
      sub={s?.scored ? `always-up ${pct(s.always_up, 0)} · n=${s.scored}` : "scored after the next close"}
      tone={s?.scored && s.hit_rate != null ? tone(s.hit_rate - Math.max(s.always_up ?? 0, s.always_down ?? 0)) : undefined}
    />
  );
  return (
    <KpiRow>
      <Kpi label="Days in segment" value={days} sub={seg ? `prompt ${seg}` : undefined} hint="A prompt or model change starts a new test segment; the decision clock counts the current one." />
      <Kpi
        label="Vote 1-day hit"
        value={v?.scored ? pct(v.hit_rate, 0) : "–"}
        sub={v?.scored ? `better baseline ${pct(best, 0)} · n=${v.scored}` : "scored after the next close"}
        tone={v?.scored && v.hit_rate != null && best != null ? tone(v.hit_rate - best) : undefined}
      />
      <Kpi
        label="Vote 1-day Brier"
        value={v?.brier != null ? fixed(v.brier, 3) : "–"}
        sub={v?.brier != null ? `constant 54%: ${fixed(v.brier_always_54, 3)}` : "lower is better"}
        tone={v?.brier != null && v.brier_always_54 != null ? tone(v.brier_always_54 - v.brier) : undefined}
      />
      <Kpi label="Vote coverage" value={possible ? pct(v!.calls / possible, 0) : "–"} sub={possible ? `${v!.calls} of ${possible} 1-day calls` : undefined} hint="Share of SPY/QQQ 1-day forecasts where both models agreed" />
      {hit(a, "Astra 1-day hit")}
      {hit(c, "Claude 1-day hit")}
      {data.trades.map((t) => (
        <Link key={t.name} to={`/live/${t.name}`} className="block transition-opacity hover:opacity-80">
          <Kpi
            label={`Trade: ${t.label}`}
            value={money(t.equity)}
            sub={t.equity != null ? `${money(t.equity - t.start, { sign: true })} vs ${money(t.start)} · ${t.days}d` : "no fills yet"}
            tone={t.equity != null ? tone(t.equity - t.start) : undefined}
          />
        </Link>
      ))}
    </KpiRow>
  );
}

const ROLE_LABEL: Record<string, string> = {
  packet: "Market packet",
  tomorrow: "Tomorrow facts",
  market: "Market analyst",
  news: "News analyst",
  earnings: "Earnings analyst",
  recap: "Recap (11-25 only)",
  forecaster_astra: "Astra forecast",
  forecaster_claude: "Claude forecast",
};

const ROLE_INPUT: Record<string, string> = {
  packet: "Built by code (agents/market.py, shared with v1), not a model. Every analyst and both forecasters get it verbatim.",
  tomorrow: "Built by code (agents/tomorrow.py): today's path so far, the next session's calendar and next-day base rates. Every analyst and both forecasters get it verbatim.",
  market: "Gets the packet and the tomorrow facts. No tools.",
  news: "Gets the packet and the tomorrow facts and searches the web itself. From amendment 11 it also writes the closing-bell story, adding only what the packet lacks.",
  earnings: "Gets the packet and the tomorrow facts and searches the web itself.",
  recap: "Only on the first day: the previous close and today so far. Merged into the news analyst by amendment 11.",
  forecaster_astra: "Gets the packet, the tomorrow facts and every analyst report, plus its own web search. Never sees the other model's answer. Answers in a JSON schema.",
  forecaster_claude: "Gets the packet, the tomorrow facts and every analyst report, plus its own web search. Never sees the other model's answer. Answers in a JSON schema.",
};

function VoteCard({ data }: { data: JournalV2Day }) {
  const rec = data.record!;
  const codex = Object.values(data.meta).filter((m) => m.model?.startsWith("gpt"));
  const tokIn = codex.reduce((s, m) => s + (m.input_tokens ?? 0), 0);
  const tokCached = codex.reduce((s, m) => s + (m.cached_input_tokens ?? 0), 0);
  const tokOut = codex.reduce((s, m) => s + (m.output_tokens ?? 0), 0);
  const claudeCost = Object.values(data.meta).reduce((s, m) => s + (m.cost_usd ?? 0), 0);
  const [am, ae] = rec.analyst;
  return (
    <Card>
      <CardTitle sub="Close today → close after N trading days. The vote calls only when both models agree; its p_up is their mean.">The vote</CardTitle>
      <div className="overflow-x-auto">
        <table className="w-full text-[13px]">
          <thead>
            <tr className="border-b border-line text-left text-[11px] uppercase tracking-wider text-faint">
              <th className="py-2 pr-3 font-medium">Forecast</th>
              {SOURCES.map((s) => (
                <th key={s} className="py-2 pr-3 font-medium">
                  {modelName(rec.forecasters[s]?.[0])} <span className="normal-case text-faint">({rec.forecasters[s]?.[1]})</span>
                </th>
              ))}
              <th className="py-2 font-medium">Vote</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {KEYS.filter((k) => rec.vote[k]).map((k) => {
              const v = rec.vote[k];
              const [t, h] = k.split("_");
              return (
                <tr key={k}>
                  <td className="num py-2 pr-3 text-fg">
                    <span className="font-semibold">{t}</span> <span className="text-muted">{h}d</span>
                  </td>
                  {SOURCES.map((s) => (
                    <td key={s} className="py-2 pr-3">
                      {v.by_model[s] ? <Dir d={v.by_model[s].direction} p={v.by_model[s].p_up} /> : <span className="text-faint">missing</span>}
                    </td>
                  ))}
                  <td className="py-2">
                    <Dir d={v.direction} p={v.p_up} />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="mt-4 text-[11px] leading-relaxed text-faint">
        Decided {rec.decided_at.replace("T", " ")} · prompt {rec.prompt_sha} · analysts {am} ({ae}) · Codex {compact(tokIn)} tokens in
        {tokIn ? ` (${pct(tokCached / tokIn, 0)} cached)` : ""}, {compact(tokOut)} out
        {claudeCost > 0 && ` · Claude $${claudeCost.toFixed(2)}`}
      </div>
    </Card>
  );
}

function ForecasterCard({ src, data }: { src: string; data: JournalV2Day }) {
  const rec = data.record!;
  const call = rec.calls[src];
  const m = data.meta[`forecaster_${src}`];
  const [model, effort] = rec.forecasters[src] ?? [src, ""];
  return (
    <Card>
      <CardTitle sub={m ? usageLine(m) : undefined}>
        {modelName(model)} <span className="font-normal text-muted">({effort})</span>
      </CardTitle>
      {!call ? (
        <Callout tone="bad">No forecast: {rec.errors[src] ?? "the call failed"}</Callout>
      ) : (
        <div className="space-y-3 text-[13px] leading-relaxed">
          {(rec.problems[src] ?? []).length > 0 && <Callout tone="warn">{rec.problems[src].join("; ")}</Callout>}
          <div>
            <div className="mb-0.5 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-pos">
              <TrendingUp className="size-3.5" /> Bull case
            </div>
            <p className="text-fg">{call.bull_case}</p>
          </div>
          <div>
            <div className="mb-0.5 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-neg">
              <TrendingDown className="size-3.5" /> Bear case
            </div>
            <p className="text-fg">{call.bear_case}</p>
          </div>
          <div>
            <div className="mb-0.5 text-[11px] font-semibold uppercase tracking-wider text-faint">Key drivers</div>
            <ul className="list-disc space-y-0.5 pl-5 text-muted">
              {call.key_drivers.map((d, i) => (
                <li key={i}>{d}</li>
              ))}
            </ul>
          </div>
          <div>
            <div className="mb-0.5 text-[11px] font-semibold uppercase tracking-wider text-faint">Would change its mind</div>
            <p className="text-muted">{call.would_change_mind}</p>
          </div>
        </div>
      )}
    </Card>
  );
}

function DayView({ day }: { day: string }) {
  const { data, isLoading, error } = useJournalV2Day(day);
  const [role, setRole] = useState("news");
  const [view, setView] = useState<"answer" | "prompt">("answer");
  if (isLoading) return <Loading />;
  if (error || !data) return <ErrorState error={error} />;
  const rec = data.record;
  if (!rec)
    return <Callout tone="warn">This day's run didn't finish: {Object.keys(data.reports).length} analyst reports saved, no vote. The 15:15 trade stays flat on such a day.</Callout>;
  const prompts = data.prompts;
  const answers: Record<string, string> = {
    ...(data.packet ? { packet: data.packet } : {}),
    ...(data.tomorrow ? { tomorrow: data.tomorrow } : {}),
    ...data.reports,
  };
  for (const s of SOURCES) {
    const call = rec.calls[s];
    if (call) answers[`forecaster_${s}`] = "```json\n" + JSON.stringify(call, null, 2) + "\n```";
  }
  const roles = Object.keys(ROLE_LABEL).filter((r) => r in answers || r in prompts);
  const shown = roles.includes(role) ? role : roles[0];
  const mode = shown in prompts ? view : "answer";
  const text = mode === "prompt" ? prompts[shown] : (answers[shown] ?? "(no answer: the call failed)");
  const m = data.meta[shown];
  const errors = Object.entries(rec.errors);
  return (
    <div className="space-y-4">
      {errors.length > 0 && (
        <Callout tone="warn">
          {errors.map(([k, e]) => (
            <div key={k}>
              <b>{k}</b>: {e}
            </div>
          ))}
        </Callout>
      )}
      <VoteCard data={data} />
      <div className="grid gap-4 lg:grid-cols-2">
        {SOURCES.map((s) => (
          <ForecasterCard key={s} src={s} data={data} />
        ))}
      </div>
      <Card>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-[13px] font-semibold tracking-tight text-fg">What each role saw and said</h3>
          <div className="hidden sm:block">
            <Segmented size="sm" value={shown} onChange={setRole} options={roles.map((r) => ({ value: r, label: ROLE_LABEL[r] }))} />
          </div>
          <Select className="sm:hidden" value={shown} onChange={setRole} options={roles.map((r) => ({ value: r, label: ROLE_LABEL[r] }))} />
        </div>
        <div className="mb-3 flex flex-wrap items-center gap-x-3 gap-y-2">
          <p className="min-w-0 flex-1 text-[13px] text-muted">{ROLE_INPUT[shown]}</p>
          {shown in prompts && (
            <Segmented
              size="sm"
              value={mode}
              onChange={setView}
              options={[
                { value: "answer", label: "Answer" },
                { value: "prompt", label: "Prompt it received" },
              ]}
            />
          )}
        </div>
        {m && (
          <div className="mb-3 text-[11px] text-faint">
            {usageLine(m)}
            {mode === "prompt" && ` · prompt ${Math.round(text.length / 1000)}k characters, verbatim from raw/${shown}.prompt.md`}
          </div>
        )}
        <Markdown text={text} base={BASE} />
      </Card>
    </div>
  );
}

function History({ days, onPick }: { days: V2DayRow[]; onPick: (d: string) => void }) {
  return (
    <Card pad={false}>
      <div className="divide-y divide-line">
        {days.map((d) => {
          const votes = d.vote ?? {};
          const agreed = KEYS.filter((k) => votes[k] && votes[k].direction !== "none").length;
          return (
            <button key={d.date} onClick={() => onPick(d.date)} className="flex w-full flex-wrap items-center gap-x-5 gap-y-1 px-4 py-3 text-left transition-colors hover:bg-panel-2 sm:px-5">
              <span className="num w-24 shrink-0 text-[13px] text-muted">{d.date}</span>
              {d.complete ? (
                <>
                  {["SPY_1", "QQQ_1"].map((k) => (
                    <span key={k} className="flex items-center gap-2 text-[13px]">
                      <span className="num text-muted">{k.replace("_", " ")}d</span>
                      {votes[k] ? <Dir d={votes[k].direction} p={votes[k].p_up} /> : <span className="text-faint">–</span>}
                    </span>
                  ))}
                  <span className="text-xs text-faint">
                    agreed on {agreed} of {KEYS.length} · prompt {d.prompt_sha}
                  </span>
                  {(d.errors?.length || d.problems?.length) ? <span className="text-xs text-warn">{[...(d.errors ?? []), ...(d.problems ?? [])].join(", ")}</span> : null}
                </>
              ) : (
                <span className="text-[13px] text-warn">incomplete run: no vote</span>
              )}
            </button>
          );
        })}
      </div>
    </Card>
  );
}

const STAT_COLS = ["segment", "segment_start", "source", "horizon", "days", "calls", "scored", "hit_rate", "always_up", "always_down", "brier", "brier_always_54", "yesterday_direction", "v1_same_calls"] as const;

const SOURCE_LABEL: Record<string, string> = { vote: "Vote", astra: "Astra", claude: "Claude" };

function ScoreTab({ data }: { data: JournalV2Payload }) {
  const [horizon, setHorizon] = useState<Horizon>("all");
  const [ticker, setTicker] = useState("all");
  const [source, setSource] = useState("all");
  const rows = (data.summary?.rows ?? []).filter((r) => (horizon === "all" || r.horizon === horizon) && (source === "all" || r.source === source));
  const t: Table = { columns: [...STAT_COLS], rows: rows.map((r) => STAT_COLS.map((c) => (r as Record<string, unknown>)[c] ?? null)), total: rows.length };
  const rate = (v: unknown) => pct(v, 0);
  const shown = useMemo(
    () => (data.forecasts ? filterTable(data.forecasts, { horizon_days: horizon, ticker, source }) : null),
    [data.forecasts, horizon, ticker, source],
  );
  const sub = shown && hitStats(shown, (get) => (get("ret") == null ? null : Number(get("ret"))));
  return (
    <div className="space-y-4">
      <FilterBar stats={sub ?? null}>
        <Segmented size="sm" value={horizon} onChange={setHorizon} options={HORIZONS} />
        <Segmented size="sm" value={ticker} onChange={setTicker} options={columnOptions(data.forecasts, "ticker")} />
        <Segmented size="sm" value={source} onChange={setSource} options={columnOptions(data.forecasts, "source", (v) => SOURCE_LABEL[v] ?? v)} />
      </FilterBar>
      <Card>
        <CardTitle sub="Per test segment (prompt_sha), model and horizon, scored on exactly the calls made, pooled over SPY and QQQ (the line above has the ticker filter, all segments). Baselines: always-up, always-down, same direction as today, v1 on the same day and ticker; Brier vs a constant 54%. KILL at 120 run days, PASS needs ~400 vote calls.">
          Scorecard
        </CardTitle>
        {rows.length ? (
          <DataTable
            dense
            maxHeight={null}
            data={t}
            rowClass={(r) => (r.source === "vote" ? "font-medium" : undefined)}
            columns={[
              { key: "segment", label: "Segment" },
              { key: "segment_start", label: "From" },
              { key: "source", label: "Source" },
              { key: "horizon", label: "Horizon", render: (v) => `${v}d` },
              { key: "days", label: "Days", align: "right" },
              { key: "calls", label: "Calls", align: "right" },
              { key: "scored", label: "Scored", align: "right" },
              { key: "hit_rate", label: "Hit", align: "right", render: rate },
              { key: "always_up", label: "Always-up", align: "right", render: rate },
              { key: "always_down", label: "Always-down", align: "right", render: rate },
              { key: "brier", label: "Brier", align: "right", render: (v) => fixed(v, 3) },
              { key: "brier_always_54", label: "Brier 54%", align: "right", render: (v) => fixed(v, 3) },
              { key: "yesterday_direction", label: "Same as today", align: "right", render: rate },
              { key: "v1_same_calls", label: "v1 same calls", align: "right", render: rate },
            ]}
          />
        ) : (
          <Empty>Nothing scored in this filter yet.</Empty>
        )}
      </Card>
      {shown && (
        <Card>
          <CardTitle sub={`${shown.total} of ${data.forecasts!.total} forecasts (each model and the vote); outcome columns fill in once the horizon has passed`}>Forecasts</CardTitle>
          <DataTable
            dense
            data={shown}
            rowClass={(r) => (r.source === "vote" ? "font-medium" : "text-muted")}
            columns={[
              { key: "date", label: "Date" },
              { key: "ticker", label: "Ticker" },
              { key: "horizon_days", label: "Days", align: "right" },
              { key: "source", label: "Source" },
              { key: "direction", label: "Call", render: (v) => <Dir d={String(v)} /> },
              { key: "p_up", label: "p_up", align: "right", render: (v) => (v == null ? "–" : `${fixed(v, Number.isInteger(v) ? 0 : 1)}%`) },
              { key: "exit_date", label: "Scored on" },
              { key: "ret", label: "Return", align: "right", render: (v) => <span className={tone(v)}>{pct(v, 2, true)}</span> },
              { key: "hit", label: "Hit", align: "right", render: (v) => (v == null ? "" : v ? "✓" : "✗") },
              { key: "prompt_sha", label: "Segment", className: "num text-xs" },
            ]}
          />
        </Card>
      )}
    </div>
  );
}

type Tab = "day" | "scorecard" | "history";

export function JournalV2Page() {
  const { data, isLoading, error } = useJournalV2();
  const [tab, setTab] = useState<Tab>("day");
  const [day, setDay] = useState<string | null>(null);
  useEffect(() => {
    if (!day && data?.days.length) setDay(data.days[0].date);
  }, [data, day]);
  if (isLoading) return <Loading />;
  if (error || !data) return <ErrorState error={error} />;
  return (
    <div>
      <PageHeader
        eyebrow="Forward test · the trade is Alpaca paper"
        title="Forecast journal v2"
        sub={
          <>
            Each trading day at 14:30 ET, three analysts (market, news, earnings) report, then GPT-6.2 Astra and Claude Opus 5.5 each forecast SPY and QQQ
            on their own, with their own web search. The vote calls a direction only when both agree, and the 15:15 journal trade takes its QQQ 1-day
            call.{" "}
            <Link className="text-accent hover:underline" to="/research/journal_v2">
              Protocol and pass/fail rules
            </Link>
          </>
        }
        right={
          <>
            <JournalVersion value="v2" />
            {data.days.length > 0 && tab === "day" && <Select value={day ?? ""} onChange={setDay} options={data.days.map((d) => ({ value: d.date, label: d.date }))} />}
          </>
        }
      />
      {!data.days.length ? (
        <Card>
          <Empty>
            No v2 day yet. The job runs weekdays at 14:30 ET (<code className="num">uv run python -m horizon_trader.ops.jobs journal_v2</code>).
          </Empty>
        </Card>
      ) : (
        <div className="space-y-5">
          <Scorecard data={data} />
          <Tabs
            value={tab}
            onChange={setTab}
            tabs={[
              { value: "day", label: "Day" },
              { value: "scorecard", label: "Scorecard" },
              { value: "history", label: "History" },
            ]}
          />
          {tab === "day" && day && <DayView day={day} />}
          {tab === "scorecard" && <ScoreTab data={data} />}
          {tab === "history" && (
            <History
              days={data.days}
              onPick={(d) => {
                setDay(d);
                setTab("day");
              }}
            />
          )}
        </div>
      )}
    </div>
  );
}
