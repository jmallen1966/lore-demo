// The trust table: per entity type, the sources in order of trust, most trusted first, the one place the order is
// set (2026-12-17, after the owner found the preview's per-approval choice showed a wrong order with no good way to
// change it). An administrator moves a source earlier or later in its row here; each move is recorded as the person,
// in one click: the write is confirm tier, so it lands as a pending action that the same click commits.
import { useState } from "react";

export type TrustData = { rows: { type: string; sources: string[] }[] };
type Act = (operation: string, args: Record<string, unknown>, said?: string) => Promise<void>;
type Load = (operation: string, args: Record<string, unknown>) => Promise<unknown>;

export function Trust({ data, act, load }: { data: TrustData; act?: Act; load?: Load }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const editable = !!(act && load);
  const move = async (type: string, sources: string[], from: number, to: number) => {
    if (!act || !load || to < 0 || to >= sources.length) return;
    const next = [...sources];
    next.splice(to, 0, ...next.splice(from, 1));
    setBusy(type); setProblem(null);
    try {
      const pending = await load("admin_update_trust", { type, sources: next }) as { pending_action?: string };
      if (!pending.pending_action) throw new Error("the change was not recorded as a pending action");
      await act("review_approve_action", { action_id: pending.pending_action },
                `I set the trust order of ${type} to ${next.join(", then ")} in the panel.`);
    }
    catch (e) { setProblem(String((e as Error).message ?? e)); }
    finally { setBusy(null); }
  };
  return (
    <div className="profile trust">
      <p className="hint">which source wins a field, per type · a person's correction always comes first</p>
      {problem && <p className="hint error">{problem}</p>}
      <table className="grid">
        <thead><tr><th>Type</th><th>Trusted sources, most trusted first</th></tr></thead>
        <tbody>
          {data.rows.map((r) => (
            <tr key={r.type}>
              <td>{r.type}</td>
              <td>
                {r.sources.length === 0 ? <span className="muted">none set · the first source to give a field keeps it</span>
                  : r.sources.map((s, i) => (
                    <span key={s} className="trust-pill">
                      {editable && r.sources.length > 1 && (
                        <button type="button" className="nudge" disabled={busy === r.type || i === 0} title="More trusted"
                                onClick={() => move(r.type, r.sources, i, i - 1)}>◀</button>
                      )}
                      {s}
                      {editable && r.sources.length > 1 && (
                        <button type="button" className="nudge" disabled={busy === r.type || i === r.sources.length - 1} title="Less trusted"
                                onClick={() => move(r.type, r.sources, i, i + 1)}>▶</button>
                      )}
                    </span>
                  ))}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
