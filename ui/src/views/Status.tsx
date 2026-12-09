type Tool = { name: string; description: string; kind: string };
type ToolGroup = { group: string; tools: Tool[] };
export type StatusData = { connected: boolean; graph: string; entities: Record<string, number>; tools: ToolGroup[] };

export function Status({ data }: { data: StatusData }) {
  return (
    <div className="profile status">
      <p className="hint">Lore · {data.connected ? "connected" : "not connected"} · graph: {data.graph}</p>
      {data.tools.map((g) => (
        <details key={g.group} open>
          <summary><b>{g.group}</b> · {g.tools.length}</summary>
          <table className="grid">
            <tbody>
              {g.tools.map((t) => (
                <tr key={t.name}>
                  <td>{t.name}</td>
                  <td className="muted">{t.kind}</td>
                  <td>{t.description}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      ))}
    </div>
  );
}
