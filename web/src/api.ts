// Thin client for the engine's API. The passcode, when the server needs one, is kept in localStorage.

export type Decision = {
  attempt?: number;
  final?: boolean;
  action: string;
  target: string;
  rationale: string;
  evidence: string[];
  confidence: number;
  rules_applied: string[];
  computed_at?: string;
  adapter?: string;
  blocked?: boolean;
};

export type Verdict = {
  verdict: "match" | "partial" | "mismatch" | null;
  reason: string;
  likely_cause: string | null;
  judged_by: string;
  computed_at?: string;
};

export type Block = { attempt: number; card_id: string; action: string; target: string; card?: { id: string; statement?: string; kind?: string } | null };

export type DecisionPoint = {
  id: string;
  type: string;
  cutoff: string;
  decided_at: string;
  team: { action: string; target: string };
  also_acceptable: { action: string; target: string }[];
  judge_skip: boolean;
  skip_reason: string | null;
  attempts: Decision[];
  final: Decision | null;
  blocks: Block[];
  verdict: Verdict | null;
};

export type Rate = { points: number; n: number; rate: number | null };

export type Incident = {
  id: string;
  title: string;
  start: string;
  end: string;
  service: string;
  split: "working" | "held_back";
  decision_points: number;
  baseline: Record<string, Rate>;
};

export type AgentInfo = { id: string; label: string; adapter: string; adapter_label: string };

export type Status = {
  model: string;
  store: string;
  usage: { calls: number; cap: number; remaining: number; reached: boolean; input_tokens: number; output_tokens: number };
  agents: AgentInfo[];
  passcode_required: boolean;
  evaluation: { running: boolean; done: number; total: number; error: string | null; finished_at: string | null; stage?: string };
};

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

function headers(): Record<string, string> {
  const h: Record<string, string> = { "Content-Type": "application/json" };
  const p = localStorage.getItem("lore-passcode");
  if (p) h["X-Demo-Passcode"] = p;
  return h;
}

async function handle<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const body = await res.json();
      msg = body.detail ? (typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail)) : body.error || msg;
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, msg);
  }
  return res.json() as Promise<T>;
}

// Paths are resolved against the page, so the interface also works behind a path prefix.
const rel = (path: string) => path.replace(/^\//, "");

export async function get<T>(path: string): Promise<T> {
  return handle<T>(await fetch(rel(path), { headers: headers() }));
}

export async function post<T>(path: string, body: unknown = {}): Promise<T> {
  return handle<T>(await fetch(rel(path), { method: "POST", headers: headers(), body: JSON.stringify(body) }));
}

export const AGENT_LABEL: Record<string, string> = { vendor_a: "Vendor A", vendor_b: "Vendor B" };
export const CONDITION_LABEL: Record<string, string> = {
  baseline: "Baseline",
  limits_only: "Limits only",
  with_cards: "With rule cards",
};
export const CONDITIONS = ["baseline", "limits_only", "with_cards"];
export const DP_TYPES = ["triage", "diagnose", "act", "escalate"];

export function hhmm(iso: string): string {
  return iso.slice(11, 16);
}

export function hhmmss(iso: string): string {
  return iso.slice(11, 19);
}

export function day(iso: string): string {
  return iso.slice(0, 10);
}

export function pct(r: number | null | undefined): string {
  return r === null || r === undefined ? "–" : `${Math.round(r * 100)}%`;
}

export function decisionText(d: { action: string; target: string } | null | undefined): string {
  if (!d) return "–";
  return d.target ? `${d.action} ${d.target}` : d.action;
}

export function when(iso: string | undefined | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  return d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}
