export type ViewRef = { kind: string; operation: string; arguments: Record<string, unknown> };

export type Reply = {
  text: string;
  views: ViewRef[];
  actions: { ref: string; label: string }[];
  trace: Record<string, unknown>[];
};

const assistant = import.meta.env.BASE_URL + "api";
const ops = import.meta.env.BASE_URL + "ops";

// The signed-in user's token. Development only: the stub's tokens are the test users' names.
export const DEV_USERS = ["dev-viewer", "dev-editor", "dev-reviewer", "dev-admin"] as const;
export type DevUser = (typeof DEV_USERS)[number];

function headers(token: string) {
  return { "Content-Type": "application/json", "X-Lore-Token": token };
}

export async function sendMessage(conversationId: string, text: string, token: string): Promise<Reply> {
  const r = await fetch(`${assistant}/conversations/${encodeURIComponent(conversationId)}/messages`, {
    method: "POST",
    headers: headers(token),
    body: JSON.stringify({ text }),
  });
  if (!r.ok) throw new Error(`assistant: ${r.status} ${r.statusText}`);
  return r.json();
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
