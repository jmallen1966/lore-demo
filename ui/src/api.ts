export type ViewRef = { kind: string; operation: string; arguments: Record<string, unknown> };

export type Reply = {
  text: string;
  views: ViewRef[];
  actions: { ref: string; label: string }[];
  trace: Record<string, unknown>[];
};

// The signed-in user's token. Development only: the stub's tokens are the test users' names.
export const DEV_USERS = ["dev-viewer", "dev-editor", "dev-reviewer", "dev-admin"] as const;
export type DevUser = (typeof DEV_USERS)[number];

/** Whether the page runs inside the desktop window rather than a browser. */
export const DESKTOP = typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;

/** What the desktop window remembers from its sign-in: where the server is and who the person is. */
export type SignIn = { server: string; user: string };
const SIGN_IN = "lore.sign_in";
export function rememberedSignIn(): SignIn | null {
  try { const v = localStorage.getItem(SIGN_IN); return v ? (JSON.parse(v) as SignIn) : null; } catch { return null; }
}
export function rememberSignIn(s: SignIn | null) {
  try { s ? localStorage.setItem(SIGN_IN, JSON.stringify(s)) : localStorage.removeItem(SIGN_IN); } catch { /* blocked storage */ }
}

// In the browser the panel's calls are relative and a proxy routes them; the desktop window calls the server
// address it was given, under the same /lore-ui/ paths the front door serves.
function root(): string {
  if (!DESKTOP) return import.meta.env.BASE_URL;
  const server = rememberedSignIn()?.server || "";
  return server.replace(/\/+$/, "") + "/lore-ui/";
}
const assistant = () => root() + "api";
const ops = () => root() + "ops";

function headers(token: string) {
  return { "Content-Type": "application/json", "X-Lore-Token": token };
}

export type Step = { tool: string; status: "started" | "done"; ms?: number; error?: boolean };

/** Sends a message and reads the assistant's stream: each tool step as it starts and ends, then the reply. */
export async function sendMessage(conversationId: string, text: string, token: string,
                                  onStep: (step: Step) => void): Promise<Reply> {
  const r = await fetch(`${assistant()}/conversations/${encodeURIComponent(conversationId)}/messages`, {
    method: "POST",
    headers: headers(token),
    body: JSON.stringify({ text }),
  });
  if (!r.ok || !r.body) throw new Error(`assistant: ${r.status} ${r.statusText}`);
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
      if (event.event === "step") onStep(event as Step);
      else if (event.event === "reply") return event as Reply;
      else if (event.event === "error") throw new Error(event.message);
    }
  }
  throw new Error("assistant: the stream ended without a reply");
}

/** Runs a registered operation as the signed-in user: how the canvas resolves a view reference. */
export async function runOperation(ref: ViewRef, token: string): Promise<unknown> {
  const r = await fetch(`${ops()}/operations/${encodeURIComponent(ref.operation)}`, {
    method: "POST",
    headers: headers(token),
    body: JSON.stringify({ arguments: ref.arguments }),
  });
  const body = await r.json();
  if (!r.ok) throw new Error(body.message ?? `${r.status} ${r.statusText}`);
  return body;
}
