import { useQuery } from "@tanstack/react-query";

export type Point = { t: number; v: number };
export type Table = { columns: string[]; rows: unknown[][]; total: number };
export type Status =
  | "core"
  | "candidate"
  | "running"
  | "inconclusive"
  | "idea"
  | "reference"
  | "dead";

export type StudySummary = {
  id: string;
  slug: string;
  parent: string | null;
  name: string;
  kind: string;
  status: Status;
  verdict: string;
  tags: string[];
  start: string;
  end: string;
  updated: string;
  children?: string[];
};

export type Artifact = {
  ref: string;
  label: string;
  role: string;
  suffix: string;
  bytes: number | null;
};

export type Study = Omit<StudySummary, "children"> & {
  description: string;
  code: string[];
  report: { ref: string; markdown: string } | null;
  docs: { ref: string; name: string; title: string }[];
  artifacts: Artifact[];
  children: StudySummary[];
};

export type Doc = { ref: string; title: string; markdown: string; study: string | null };

export type RunRow = {
  run_id: string;
  name: string;
  strategy: string | null;
  created: string;
  start: string;
  end: string;
  holdings: boolean;
  CAGR?: number | null;
  Sharpe?: number | null;
  "max DD"?: number | null;
  trades?: number;
};

export type Stats = Record<string, number | null>;

export type RunDetail = {
  run_id: string;
  meta: {
    name?: string;
    strategy?: string;
    created?: string;
    start?: string;
    end?: string;
    git_commit?: string;
    git_dirty?: boolean;
    caveats?: string[];
    params?: Record<string, unknown>;
    benchmark?: string;
    oos_start?: string;
    costs_description?: string;
    chart?: string;
    how_it_works?: string;
  };
  stats: Stats;
  trade_stats: Stats;
  equity: Point[];
  benchmark: Point[];
  drawdown: Point[];
  monthly: { months: string[]; rows: { year: number; values: (number | null)[]; total: number | null }[] };
  rolling_sharpe: Record<string, Point[]>;
  daily_hist: { edges: number[]; counts: number[] };
  drawdowns: Table;
  holdings: boolean;
  trades: number;
  costs?: { gross: Point[]; net: Point[]; by_year: Table; avg_per_trade: number };
  split?: Table;
};

export type TradesPayload = {
  trades: Table;
  dimensions: Record<string, Table>;
  streaks: {
    lengths: number[];
    win: number[];
    loss: number[];
    worst_loss_streak_pnl: number | null;
  } | null;
};

export type Candle = { t: number; o: number; h: number; l: number; c: number; v?: number };

export type TradeBars = {
  candles: Candle[];
  intraday: boolean;
  entry?: { t: number; px: number };
  exit?: { t: number; px: number };
  stop?: number | null;
  win?: boolean;
  exit_reason?: string;
};

export type HoldingsPayload = {
  name: string;
  strategy: string;
  how_it_works: string;
  caveats: string[];
  calendar: string[];
  date: string;
  equity_t: number;
  since_start: number;
  drawdown_t: number;
  cash_weight: number;
  positions: Table;
  distinct: number;
  rebalances: string[];
  ranking: {
    formation: string;
    traded_on: string | null;
    changes: { bought: string[]; sold: string[]; kept: string[] };
    table: Table;
  } | null;
};

export type Timeline = {
  equity: Point[];
  benchmark: Point[];
  periods: { ticker: string; start: string; end: string }[];
};

export type Health = { name: string; status: "ok" | "warn" | "bad"; detail: string; last: string | null };

export type Benchmark = { symbol: string; return: number; points?: Point[] };

/** One forward test's headline numbers (/api/live/summary). */
export type LedgerHead = {
  name: string;
  label: string;
  broker: string;
  style: "intraday" | "position";
  kind: string;
  about: string;
  pair: string | null;
  error?: string;
  start: string | null;
  end: string | null;
  days: number;
  start_equity: number | null;
  equity_now: number | null;
  return: number | null;
  day_pnl: number | null;
  day_return: number | null;
  max_dd: number | null;
  cash: number | null;
  open_positions: number;
  pending: number;
  equity: Point[];
  benchmarks: Benchmark[];
  account?: string | null; // Alpaca paper account behind the ledger
  live?: LiveNow | null; // null when live quotes are off (no Alpaca keys, HT_LIVE_QUOTES=0)
};

/** The ledger now: booked cash and holdings at live Alpaca prices (dashboard/live_quotes.py). */
export type LiveNow = {
  equity: number;
  change: number; // vs the last booked equity row (`since`)
  change_pct: number | null;
  return: number | null;
  since: string;
  asof: string | null; // newest live price used (New York ISO time); null when nothing is priced live
  sources: string[];
  live_symbols: number;
  symbols: number;
  benchmarks: { symbol: string; return: number }[];
};

export type Position = {
  symbol: string;
  unit: "shares" | "contracts";
  qty: number;
  avg_cost: number | null;
  last: number | null;
  mark_date: string | null;
  mark_source: string | null;
  mark_time?: string | null;
  mark_live?: boolean;
  value: number | null;
  cost: number | null;
  unrealized: number | null;
  unrealized_pct: number | null;
  weight: number | null;
  opened: string | null;
  reconciled: boolean;
};

export type PendingOrder = { symbol: string; quantity: number; ref_price: number | null; asof: string };

/** One forward test in full (/api/live/ledgers/{name}). */
export type LedgerDetail = Omit<LedgerHead, "pending" | "benchmarks"> & {
  benchmarks: (Benchmark & { points: Point[] })[];
  daily_pnl: Point[];
  drawdown: Point[];
  positions: Position[];
  pending: PendingOrder[];
  closed: Table | null; // closed positions, one row per flat-to-flat position (live_view.closed_positions)
  totals: { realized: number; realized_pct: number | null; unrealized: number | null; invested: number; unpriced: string[] };
  trades: Table | null;
  trade_stats?: {
    trades: number;
    win_rate: number;
    net: number;
    avg: number;
    avg_R: number | null;
    avg_entry_slip_c: number | null;
    overnight: number;
  };
  pair_trades: Table | null;
  pair_fills: Table | null;
  pair_label?: string;
  fills: Table | null;
  commissions: { actual: number; modeled: number; orders: number } | null;
  ideas?: Table | null; // retired journal follower: every idea and what happened to it
  trading_days: string[];
};

export type LiveSummary = {
  ledgers: LedgerHead[];
  health: Health[];
  observations: {
    days: { date: string; kinds: Record<string, number> }[];
    last_connection: Record<string, unknown> | null;
  };
  kill_switch: boolean;
};

export type DayFill = { t: number; qty: number; price: number; broker: string };
export type LedgerDay = {
  date: string;
  symbol: string | null;
  symbols: string[];
  candles: Candle[];
  fills: DayFill[];
  plan: {
    ticker: string;
    side: number;
    level: number;
    stop_px: number;
    qty: number;
    relvol?: number;
    or_high?: number | null;
    or_low?: number | null;
    decision?: string | null;
  } | null;
  bands: { name: string; points: Point[] }[];
  checks: Table | null;
};

export type OrbMeta = { widths: { label: string; name: string }[]; top_n: number[]; rules: string };
export type OrbDays = { dates: string[]; traded: { date: string; R: number }[] };
export type OrbDay = {
  date: string;
  candidates: Table | null;
  summary: {
    candidates: number;
    top: number;
    broke_out: number;
    day_R: number;
    day_net: number;
    capital: number;
  } | null;
};
export type OrbChart = {
  ticker: string;
  rank: number;
  relvol: number;
  side: number;
  taken: boolean;
  candles: Candle[];
  or_end: number;
  path: {
    or_high: number;
    or_low: number;
    level: number;
    triggered: boolean;
    entry_time?: number;
    entry_px?: number;
    stop_px?: number;
    exit_time?: number;
    exit_px?: number;
    exit_reason?: string;
    same_minute_stop?: boolean;
  } | null;
  sizing: {
    shares: number;
    "position $": number;
    "gross $": number;
    "costs $": number;
    "net $": number;
    "risk $": number;
    R: number;
    capital: number;
  } | null;
};

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

export async function get<T>(path: string): Promise<T> {
  const res = await fetch(path);
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail ?? body.error ?? detail;
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, String(detail));
  }
  return res.json() as Promise<T>;
}

const q = (params: Record<string, string | number | undefined | null>) => {
  const s = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "") s.set(k, String(v));
  return s.toString();
};

export const useStudies = () =>
  useQuery({
    queryKey: ["studies"],
    queryFn: () => get<{ statuses: Status[]; studies: StudySummary[]; problems: string[] }>("/api/studies"),
  });
export const useStudy = (slug: string) =>
  useQuery({ queryKey: ["study", slug], queryFn: () => get<Study>(`/api/studies/${slug}`) });
export const useDoc = (ref: string | null) =>
  useQuery({
    queryKey: ["doc", ref],
    queryFn: () => get<Doc>(`/api/doc?${q({ ref })}`),
    enabled: !!ref,
  });
export const usePapers = () => useQuery({ queryKey: ["papers"], queryFn: () => get<Table>("/api/papers") });
export const useFileTable = (ref: string | null) =>
  useQuery({
    queryKey: ["table", ref],
    queryFn: () => get<Table>(`/api/files/table?${q({ ref })}`),
    enabled: !!ref,
  });
export const useFileEquity = (ref: string | null) =>
  useQuery({
    queryKey: ["equity", ref],
    queryFn: () => get<{ series: { name: string; points: Point[] }[]; total: number }>(`/api/files/equity?${q({ ref })}`),
    enabled: !!ref,
    retry: false,
  });
export const rawUrl = (ref: string) => `/api/files/raw?${q({ ref })}`;

export const useRuns = () =>
  useQuery({ queryKey: ["runs"], queryFn: () => get<{ runs: RunRow[] }>("/api/backtests") });
export const useRun = (id: string) =>
  useQuery({ queryKey: ["run", id], queryFn: () => get<RunDetail>(`/api/backtests/${encodeURIComponent(id)}`) });
export const useTrades = (id: string, enabled = true) =>
  useQuery({
    queryKey: ["trades", id],
    queryFn: () => get<TradesPayload>(`/api/backtests/${encodeURIComponent(id)}/trades`),
    enabled,
  });
export const useTradeBars = (id: string, i: number | null) =>
  useQuery({
    queryKey: ["tradebars", id, i],
    queryFn: () => get<TradeBars>(`/api/backtests/${encodeURIComponent(id)}/trades/${i}/bars`),
    enabled: i !== null,
  });
export const useCompare = (ids: string[]) =>
  useQuery({
    queryKey: ["compare", ids],
    queryFn: () =>
      get<{ runs: { run_id: string; name: string; growth: Point[]; stats: Stats }[] }>(
        `/api/backtests/compare?${q({ ids: ids.join(",") })}`,
      ),
    enabled: ids.length > 0,
  });
export const useHoldings = (id: string, date: string | null, enabled = true) =>
  useQuery({
    queryKey: ["holdings", id, date],
    queryFn: () => get<HoldingsPayload>(`/api/backtests/${encodeURIComponent(id)}/holdings?${q({ date })}`),
    enabled,
    placeholderData: (prev) => prev,
  });
export const useTimeline = (id: string, enabled = true) =>
  useQuery({
    queryKey: ["timeline", id],
    queryFn: () => get<Timeline>(`/api/backtests/${encodeURIComponent(id)}/holdings/timeline`),
    enabled,
  });

export const useLiveSummary = () =>
  useQuery({ queryKey: ["live"], queryFn: () => get<LiveSummary>("/api/live/summary"), refetchInterval: 60_000 });
export const useLedger = (name: string) =>
  useQuery({
    queryKey: ["ledger", name],
    queryFn: () => get<LedgerDetail>(`/api/live/ledgers/${encodeURIComponent(name)}`),
    refetchInterval: 60_000,
  });
export const useLedgerDay = (name: string, date: string | null, symbol: string | null) =>
  useQuery({
    queryKey: ["ledgerday", name, date, symbol],
    queryFn: () => get<LedgerDay>(`/api/live/ledgers/${encodeURIComponent(name)}/day?${q({ date, symbol })}`),
    enabled: !!date,
    placeholderData: (prev) => prev,
  });

export type HealthCheck = { health: Health[]; checked_at: string };
/** Runs every check now, with a live read-only IB Gateway connection (takes a few seconds). */
export const runHealthCheck = () => get<HealthCheck>("/api/live/check");

export const useOrbMeta = () => useQuery({ queryKey: ["orbmeta"], queryFn: () => get<OrbMeta>("/api/orb/meta") });
export const useOrbDays = (width: string | undefined, topN: number) =>
  useQuery({
    queryKey: ["orbdays", width, topN],
    queryFn: () => get<OrbDays>(`/api/orb/days?${q({ width, top_n: topN })}`),
    enabled: !!width,
  });
export const useOrbDay = (width: string | undefined, date: string | null, topN: number, slip: number) =>
  useQuery({
    queryKey: ["orbday", width, date, topN, slip],
    queryFn: () => get<OrbDay>(`/api/orb/day?${q({ width, date, top_n: topN, slip })}`),
    enabled: !!width && !!date,
    placeholderData: (prev) => prev,
  });
export const useOrbChart = (
  width: string | undefined,
  date: string | null,
  ticker: string | null,
  topN: number,
  slip: number,
) =>
  useQuery({
    queryKey: ["orbchart", width, date, ticker, topN, slip],
    queryFn: () => get<OrbChart>(`/api/orb/chart?${q({ width, date, ticker, top_n: topN, slip })}`),
    enabled: !!width && !!date && !!ticker,
  });

/** Rows of a Table as objects keyed by column. */
export function records<T = Record<string, unknown>>(t: Table | null | undefined): T[] {
  if (!t) return [];
  return t.rows.map((r) => Object.fromEntries(t.columns.map((c, i) => [c, r[i]])) as T);
}

export type JournalForecastStat = {
  horizon: number;
  group: string;
  n: number;
  hit_rate: number | null;
  always_up_hit_rate: number | null;
  mean_edge_pct: number | null;
  t_nonoverlap: number | null;
  n_nonoverlap: number;
};
export type JournalSummary = {
  updated: string;
  forecasts: JournalForecastStat[];
  by_confidence: { confidence: number; n: number; hit_rate: number }[];
  ideas: {
    opened: number;
    open: number;
    closed: number;
    pnl: number;
    win_rate: number | null;
    paired: number;
    pnl_paired: number;
    mirror_pnl_paired: number;
    t_vs_mirror: number | null;
  };
};
export type JournalDayRow = {
  date: string;
  complete: boolean;
  regime?: "risk_on" | "neutral" | "risk_off";
  bias?: string;
  thesis?: string;
  invalidation?: string;
  debate_winner?: "bull" | "bear" | "split";
  opened?: number;
  proposed?: number;
  problems?: string[];
};
export type JournalPayload = {
  exists: boolean;
  summary: JournalSummary | null;
  days: JournalDayRow[];
  positions: Table;
  forecasts: Table | null;
  equity: Point[];
};
export type JournalResolution = {
  n: number;
  idea: Record<string, unknown> & { underlying: string; structure: string; thesis: string; invalidation: string; confidence: number };
  status: "opened" | "rejected";
  reason: string;
  id: string | null;
  mirror?: string;
};
export type JournalDay = {
  date: string;
  record: {
    decided_at: string;
    prompt_sha: string;
    models: Record<string, string>;
    decision: {
      regime: string;
      bias: string;
      thesis: string;
      invalidation: string;
      debate_winner: string;
      forecasts: { ticker: string; horizon_days: number; direction: string; benchmark: string; confidence: number }[];
      close_ids: string[];
    };
    problems: string[];
    resolution: JournalResolution[];
  } | null;
  packet: string | null;
  reports: Record<string, string>;
  prompts: Record<string, string>; // exact prompt each role received (raw/<role>.prompt.md)
  meta: Record<
    string,
    {
      model: string;
      tools: string[];
      started: string;
      finished: string;
      cost_usd: number | null;
      turns: number | null;
      effort: string | null;
      web_searches: number | null;
    }
  >;
};

// Journal v2 (agents/journal_v2.py): two models forecast independently, the vote calls only when they agree.
export type V2Call = { direction: "up" | "down"; p_up: number };
export type V2Vote = { direction: "up" | "down" | "none"; p_up: number | null; by_model: Record<string, V2Call> };
export type V2Stat = {
  segment?: string; // prompt_sha: each prompt or model change starts a new test segment
  segment_start?: string;
  source: string; // astra | claude | vote
  horizon: number;
  days: number;
  calls: number;
  scored: number;
  hit_rate?: number;
  always_up?: number;
  always_down?: number;
  brier?: number | null;
  brier_always_54?: number;
  yesterday_direction?: number | null;
  v1_same_calls?: number | null;
};
export type V2DayRow = {
  date: string;
  complete: boolean;
  prompt_sha?: string;
  vote?: Record<string, V2Vote>; // key "QQQ_1" etc.
  errors?: string[];
  problems?: string[];
};
export type V2Trade = { name: string; label: string; start: number; equity: number | null; date: string | null; days: number };
export type JournalV2Payload = {
  exists: boolean;
  summary: { updated: string; rows: V2Stat[] } | null;
  days: V2DayRow[];
  trades: V2Trade[];
  forecasts: Table | null;
};
export type V2Decision = {
  bull_case: string;
  bear_case: string;
  forecasts: { ticker: string; horizon_days: number; p_up: number; direction: "up" | "down" }[];
  key_drivers: string[];
  would_change_mind: string;
};
export type V2CallMeta = {
  model: string;
  effort: string | null;
  web: boolean | null;
  started: string | null;
  finished: string | null;
  input_tokens: number | null;
  cached_input_tokens: number | null;
  output_tokens: number | null;
  web_searches: number | null;
  turns: number | null;
  cost_usd: number | null;
};
export type JournalV2Day = {
  date: string;
  record: {
    decided_at: string;
    prompt_sha: string;
    analyst: [string, string];
    forecasters: Record<string, [string, string, boolean]>; // source -> (model, effort, web)
    calls: Record<string, V2Decision | null>;
    errors: Record<string, string>;
    problems: Record<string, string[]>;
    vote: Record<string, V2Vote>;
  } | null;
  packet: string | null;
  tomorrow: string | null;
  reports: Record<string, string>;
  prompts: Record<string, string>; // exact prompt each role received (raw/<role>.prompt.md)
  meta: Record<string, V2CallMeta>;
};

export const useJournal = () => useQuery({ queryKey: ["journal"], queryFn: () => get<JournalPayload>("/api/journal") });
export const useJournalV2 = () => useQuery({ queryKey: ["journalv2"], queryFn: () => get<JournalV2Payload>("/api/journal_v2") });
export const useJournalV2Day = (day: string | null) =>
  useQuery({ queryKey: ["journalv2day", day], queryFn: () => get<JournalV2Day>(`/api/journal_v2/${day}`), enabled: !!day });
export const useJournalDay = (day: string | null) =>
  useQuery({ queryKey: ["journalday", day], queryFn: () => get<JournalDay>(`/api/journal/${day}`), enabled: !!day });
