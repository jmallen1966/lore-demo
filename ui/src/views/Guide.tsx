// One of Lore's processes as a checklist: what starts it, the steps in order with who acts and where it stops, and
// what done looks like. With no process chosen, the processes Lore walks a person through.
export type GuideData = {
  processes: { process: string; when: string }[];
  guide: null | {
    process: string; when: string; ends: string;
    steps: { order: number; does: string; tool: string; by: string; when: string; stop: string }[];
  };
};

export function Guide({ data }: { data: GuideData }) {
  const g = data.guide;
  if (!g) {
    return (
      <div className="profile guide">
        <p className="hint">guides · what Lore walks you through, step by step · ask for one by name</p>
        <table className="grid">
          <thead><tr><th>Process</th><th>When</th></tr></thead>
          <tbody>{data.processes.map((p) => <tr key={p.process}><td>{p.process}</td><td>{p.when}</td></tr>)}</tbody>
        </table>
      </div>
    );
  }
  return (
    <div className="profile guide">
      <p className="hint">guide · {g.process}</p>
      <p><b>Starts when</b> {g.when}</p>
      <table className="grid">
        <thead><tr><th>Step</th><th>Who</th><th>Does</th><th>When</th><th>Stop</th></tr></thead>
        <tbody>
          {g.steps.map((s) => (
            <tr key={s.order}>
              <td>{s.order}</td>
              <td>{s.by}{s.tool ? <><br /><code>{s.tool}</code></> : <><br /><span className="muted">in the panel</span></>}</td>
              <td>{s.does}</td>
              <td>{s.when || <span className="muted">always</span>}</td>
              <td>{s.stop}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p><b>Done when</b> {g.ends}</p>
    </div>
  );
}
