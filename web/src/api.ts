// Thin client for the engine's API. The passcode, when the server needs one, is kept in localStorage.

export type Status = {
  model: string;
  store: string;
  usage: { calls: number; cap: number; remaining: number; reached: boolean; input_tokens: number; output_tokens: number };
  passcode_required: boolean;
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
