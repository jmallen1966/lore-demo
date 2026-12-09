// The source templates shipped with Lore, one collapsed row each, opening into the full template in place:
// the mapping view, checked against the lake's newest profile of that dataset.
import { useState } from "react";
import { MappingDraft, DraftData } from "./MappingDraft";

type Summary = { source: string; dataset: string; description: string; targets: string[]; relationships: number };
export type TemplatesData = { templates: Summary[] };
type Load = (operation: string, args: Record<string, unknown>) => Promise<unknown>;

function Folded({ t, load }: { t: Summary; load?: Load }) {
  const [draft, setDraft] = useState<DraftData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const toggle = async (e: React.SyntheticEvent<HTMLDetailsElement>) => {
    if (!(e.currentTarget as HTMLDetailsElement).open || draft || !load) return;
    try { setDraft((await load("mapping_get_source_template", { source: t.source, dataset: t.dataset })) as DraftData); }
    catch (x) { setError(String((x as Error).message ?? x)); }
  };
  return (
    <details className="fold-card" onToggle={toggle}>
      <summary className="fold-line">
        <b>{t.source} / {t.dataset}</b>
        <span className="muted"> · {t.targets.join(", ")} · {t.relationships} relationship rule{t.relationships === 1 ? "" : "s"}</span>
        <div className="muted small">{t.description}</div>
      </summary>
      {error && <p className="hint error">{error}</p>}
      {!draft && !error && <p className="hint">…</p>}
      {draft && <MappingDraft data={draft} />}
    </details>
  );
}

export function Templates({ data, load }: { data: TemplatesData; load?: Load }) {
  return (
    <div className="profile templates">
      <p className="hint">source templates · {data.templates.length} shipped with Lore · the standard shape of a source system, the base of its mapping</p>
      {data.templates.map((t) => <Folded key={`${t.source}/${t.dataset}`} t={t} load={load} />)}
    </div>
  );
}
