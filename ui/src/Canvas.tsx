export function Canvas({ title }: { title: string | null }) {
  return (
    <main className="canvas">
      <header className="panel-head">{title ?? "Canvas"}</header>
      <div className="canvas-body">
        {title === null && <p className="hint">Views the assistant brings back appear here.</p>}
      </div>
    </main>
  );
}
