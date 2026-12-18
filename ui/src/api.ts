export type ViewRef = { kind: string; operation: string; arguments: Record<string, unknown> };

export type Reply = {
  text: string;
  views: ViewRef[];
  actions: { id: string; operation: string; title: string; preview: Record<string, unknown>; expires_at: string }[];
  trace: Record<string, unknown>[];
};

const assistant = import.meta.env.BASE_URL + "api";
const ops = import.meta.env.BASE_URL + "ops";

// The signed-in user's token. Development only: the stub's tokens are the test users' names.
export const DEV_USERS = ["dev-viewer", "dev-editor", "dev-reviewer", "dev-admin"] as const;
export type DevUser = (typeof DEV_USERS)[number];

export type SignInInfo = { mode: "stub" } | { mode: "entra"; tenant: string; client_id: string };
export async function signInInfo(): Promise<SignInInfo> {
  const r = await fetch(`${assistant}/sign-in`);
  if (!r.ok) throw new Error(`sign-in: ${r.status}`);
  return (await r.json()) as SignInInfo;
}

function headers(token: string) {
  return { "Content-Type": "application/json", "X-Lore-Token": token };
}

export type Step = { tool: string; status: "started" | "done"; ms?: number; error?: boolean };

/** Sends a message and reads the assistant's stream: each tool step as it starts and ends, then the reply. */
/** Reads a stream of server-sent events until the reply: every other event goes to `onEvent`, an error event
 *  throws, and a stream that ends without a reply is an error. */
async function streamed<T>(r: Response, who: string, onEvent: (event: Record<string, unknown>) => void): Promise<T> {
  if (!r.ok || !r.body) throw new Error(`${who}: ${r.status} ${r.statusText}`);
  const reader = r.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    let at;
    while ((at = buffer.indexOf("\n\n")) >= 0) {
      const frame = buffer.slice(0, at);
      buffer = buffer.slice(at + 2);
      const line = frame.split("\n").find((l) => l.startsWith("data: "));
      if (!line) continue;
      const event = JSON.parse(line.slice(6));
      if (event.event === "reply") return event as T;
      if (event.event === "error") throw new Error(event.message);
      onEvent(event);
    }
  }
  throw new Error(`${who}: the stream ended without a reply`);
}

export async function sendMessage(conversationId: string, text: string, token: string,
                                  onStep: (step: Step) => void): Promise<Reply> {
  const r = await fetch(`${assistant}/conversations/${encodeURIComponent(conversationId)}/messages`, {
    method: "POST",
    headers: headers(token),
    body: JSON.stringify({ text }),
  });
  return streamed<Reply>(r, "assistant", (e) => { if (e.event === "step") onStep(e as unknown as Step); });
}

/** Sends the person's words to the replay-load assistant about one incident's load, as the signed-in user: the
 *  assistant's own tool loop with its own prompt, so the reply has the same shape as the assistant's. */
export async function sendLoadMessage(number: string, text: string, token: string, onStep: (step: Step) => void): Promise<Reply> {
  const r = await fetch(`${assistant}/loads/${encodeURIComponent(number)}/messages`, {
    method: "POST",
    headers: headers(token),
    body: JSON.stringify({ text }),
  });
  return streamed<Reply>(r, "replay assistant", (e) => { if (e.event === "step") onStep(e as unknown as Step); });
}

/** The mapping model's answer to a turn in the chat while a mapping is on the canvas: its words, and when it
 *  changed the rules, the new version's state. */
export type MappingReply = { text: string; version: string; problems: number; open_questions: number; previewed: boolean;
  changed: boolean; model_calls: number };

/** Sends the person's words to the mapping model about one dataset, as the signed-in user, and follows the stages
 *  (reading, thinking, checking, fixing, previewing) until the reply. */
export async function sendMappingMessage(source: string, dataset: string, text: string, token: string,
                                         onStage: (stage: string) => void): Promise<MappingReply> {
  const r = await fetch(`${assistant}/mappings/${encodeURIComponent(source)}/${encodeURIComponent(dataset)}/messages`, {
    method: "POST",
    headers: headers(token),
    body: JSON.stringify({ text }),
  });
  return streamed<MappingReply>(r, "mapping", (e) => { if (e.event === "stage") onStage(String(e.stage)); });
}

export type ReplayJob = { job: string; total: number; done: number; failed: { number: string; why: string }[]; running: boolean };

/** Asks the assistant service to write the replays of these incidents as the signed-in user, and follows the job
 * until it ends; one replay is a single model call of a minute or two. */
export type ReplayAsk = { number?: string; numbers?: string[]; all?: boolean; rerun?: boolean };
export async function writeReplays(ask: ReplayAsk, token: string, onProgress?: (job: ReplayJob) => void): Promise<ReplayJob> {
  const r = await fetch(`${assistant}/replays`, { method: "POST", headers: headers(token), body: JSON.stringify(ask) });
  if (!r.ok) {
    const body = await r.json().catch(() => ({}));
    throw new Error(body.detail ?? `replay: ${r.status} ${r.statusText}`);
  }
  let job = (await r.json()) as ReplayJob;
  while (job.running) {
    await new Promise((resolve) => setTimeout(resolve, 3000));
    const s = await fetch(`${assistant}/replays/${encodeURIComponent(job.job)}`, { headers: headers(token) });
    if (!s.ok) throw new Error(`replay: ${s.status} ${s.statusText}`);
    job = (await s.json()) as ReplayJob;
    onProgress?.(job);
  }
  return job;
}

export type MappingResult = { version: string; template: boolean; problems: number; open_questions: number; previewed: boolean; model_calls: number;
  text: string };     // the mapping model's opening words about the mapping
export type MappingJob = { job: string; source: string; dataset: string; stage: string; running: boolean; failed: string;
  result: MappingResult | null };
export type MappingAsk = { source: string; dataset: string; snapshot?: string };

/** Asks the assistant service to map a dataset as the signed-in user, and follows the job until it ends: the
 * template copied and checked by code, the mapping model called for what code cannot decide, the preview made, and
 * the model's opening words about what it did. */
export async function writeMapping(ask: MappingAsk, token: string, onProgress?: (job: MappingJob) => void): Promise<MappingJob> {
  const r = await fetch(`${assistant}/mappings`, { method: "POST", headers: headers(token), body: JSON.stringify(ask) });
  if (!r.ok) {
    const body = await r.json().catch(() => ({}));
    throw new Error(body.detail ?? `mapping: ${r.status} ${r.statusText}`);
  }
  let job = (await r.json()) as MappingJob;
  onProgress?.(job);
  while (job.running) {
    await new Promise((resolve) => setTimeout(resolve, 2000));
    const s = await fetch(`${assistant}/mappings/${encodeURIComponent(job.job)}`, { headers: headers(token) });
    if (!s.ok) throw new Error(`mapping: ${s.status} ${s.statusText}`);
    job = (await s.json()) as MappingJob;
    onProgress?.(job);
  }
  return job;
}

export type JudgeResult = { type: string; kind: string; pairs?: number; findings?: number; judged?: Record<string, number>; unanswered?: number;
  refused?: Record<string, number>; model_calls: number; passes?: JudgeResult[] };
export type JudgeJob = { job: string; type: string; stage: string; running: boolean; failed: string; result: JudgeResult | null };
export type JudgeAsk = { type?: string; kind?: string };
export type Judge = (ask: JudgeAsk, onProgress?: (job: JudgeJob) => void) => Promise<JudgeJob>;

/** Asks the assistant service to judge the pairs the match rules put together that nobody has judged, as the
 * signed-in user via the assistant, and follows the pass until it ends: each judgement lands as a proposal that waits
 * on a reviewer. Runs after a load and when asked for on the decisions list or the candidates. */
export async function judgePairs(ask: JudgeAsk, token: string, onProgress?: (job: JudgeJob) => void): Promise<JudgeJob> {
  const r = await fetch(`${assistant}/judgements`, { method: "POST", headers: headers(token), body: JSON.stringify(ask) });
  if (!r.ok) {
    const body = await r.json().catch(() => ({}));
    throw new Error(body.detail ?? `judging: ${r.status} ${r.statusText}`);
  }
  let job = (await r.json()) as JudgeJob;
  onProgress?.(job);
  while (job.running) {
    await new Promise((resolve) => setTimeout(resolve, 2000));
    const s = await fetch(`${assistant}/judgements/${encodeURIComponent(job.job)}`, { headers: headers(token) });
    if (!s.ok) throw new Error(`judging: ${s.status} ${s.statusText}`);
    job = (await s.json()) as JudgeJob;
    onProgress?.(job);
  }
  return job;
}

/** Runs a registered operation as the signed-in user: how the canvas resolves a view reference. */
export async function runOperation(ref: ViewRef, token: string): Promise<unknown> {
  const r = await fetch(`${ops}/operations/${encodeURIComponent(ref.operation)}`, {
    method: "POST",
    headers: headers(token),
    body: JSON.stringify({ arguments: ref.arguments }),
  });
  const body = await r.json();
  if (!r.ok) throw new Error(body.message ?? `${r.status} ${r.statusText}`);
  return body;
}
