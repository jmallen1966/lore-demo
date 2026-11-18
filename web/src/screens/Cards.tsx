// A row of cards, always on screen, with the chosen card's parts on the sheet below, and anything extra under them.
// Used by the under-the-hood pages.
import { useState } from "react";
import type { LucideIcon } from "lucide-react";

export type Card = { id: string; icon: LucideIcon; name: string; line: string; parts: [string, string][] };

export function Cards({ label, cards, extra }: { label: string; cards: Card[]; extra?: Record<string, React.ReactNode> }) {
  const [pick, setPick] = useState(cards[0].id);
  const chosen = cards.find((c) => c.id === pick) || cards[0];
  const at = ((cards.indexOf(chosen) + 0.5) * 100) / cards.length;
  return (
    <>
      <div className="dtiles" role="tablist" aria-label={label} style={{ gridTemplateColumns: `repeat(${cards.length}, minmax(0, 1fr))` }}>
        {cards.map((c) => {
          const Icon = c.icon;
          const on = c.id === chosen.id;
          return (
            <button key={c.id} role="tab" aria-selected={on} className={"dtile" + (on ? " on" : "")} onClick={() => setPick(c.id)}>
              <span className="wlmakeicon"><Icon size={26} strokeWidth={1.75} aria-hidden="true" /></span>
              <strong>{c.name}</strong>
              <span className="dtilewhat">{c.line}</span>
            </button>
          );
        })}
      </div>
      <div role="tabpanel" className="dlvex dlvsheet" style={{ ["--at" as string]: `${at}%` }}>
        <div className="whosheet" style={{ gridTemplateColumns: `repeat(${chosen.parts.length}, minmax(0, 1fr))` }}>
          {chosen.parts.map(([h, p]) => <div key={h}><div className="dlvsub">{h}</div><p>{p}</p></div>)}
        </div>
        {extra?.[chosen.id]}
      </div>
    </>
  );
}
