export type Reply = {
  text: string;
  views: { kind: string; id: string }[];
  actions: { ref: string; label: string }[];
  trace: Record<string, unknown>[];
};

const base = import.meta.env.BASE_URL + "api";

export async function sendMessage(conversationId: string, text: string): Promise<Reply> {
  const r = await fetch(`${base}/conversations/${encodeURIComponent(conversationId)}/messages`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });
  if (!r.ok) throw new Error(`assistant: ${r.status} ${r.statusText}`);
  return r.json();
}
