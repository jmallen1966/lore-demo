type Snapshot = { name: string; files: number; bytes: number; taken: string };
type Dataset = { name: string; layout: string; snapshots: Snapshot[]; latest_files: string[]; template: boolean };
type Source = { name: string; datasets: Dataset[] };

export function Sources({ data }: { data: { sources: Source[] } }) {
  const rows = data.sources.flatMap((s) => s.datasets.map((d) => ({ source: s.name, ...d })));
  return (
    <table className="grid">
      <thead>
        <tr><th>Source</th><th>Dataset</th><th>Template</th><th>Layout</th><th>Snapshots</th><th>Newest</th><th>Files</th></tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={`${r.source}/${r.name}`}>
            <td>{r.source}</td>
            <td>{r.name}</td>
            <td>{r.template ? "ships" : <span className="muted">none · mapped from the profile</span>}</td>
            <td>{r.layout}</td>
            <td>{r.snapshots.length || "-"}</td>
            <td>{r.snapshots[0] ? r.snapshots[0].taken.slice(0, 16).replace("T", " ") : "-"}</td>
            <td>{r.snapshots[0] ? r.snapshots[0].files : r.latest_files.length}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
