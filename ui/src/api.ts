export type Reply = {
  text: string;
  views: { kind: string; id: string }[];
  actions: { ref: string; label: string }[];
  trace: Record<string, unknown>[];
};

const base = import.meta.env.BASE_URL + "api";

// The signed-in user's token. Development only: the stub's tokens are the test users' names.
export const DEV_USERS = ["dev-viewer", "dev-editor", "dev-reviewer", "dev-admin"] as const;
export type DevUser = (typeof DEV_USERS)[number];

export async function sendMessage(conversationId: string, text: string, token: string): Promise<Reply> {
  const r = await fetch(`${base}/conversations/${encodeURIComponent(conversationId)}/messages`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
    body: JSON.stringify({ text }),
  });
  if (!r.ok) throw new Error(`assistant: ${r.status} ${r.statusText}`);
  return r.json();
}
