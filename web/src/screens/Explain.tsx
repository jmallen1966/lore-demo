// The explanation pages (How it works, Architecture, AI and agents) are reached from the Overview, not the tab bar.
// Each opens with a short path back to the Overview and links to the other two.

export const EXPLAINERS: { id: string; title: string; text: string }[] = [
  { id: "how", title: "How it works", text: "The journey from your team's records to a virtual runbook." },
  { id: "architecture", title: "Architecture", text: "What Lore is built from, where your data lives, and how it stays safe." },
  { id: "ai", title: "AI and agents", text: "The AI inside Lore, and how it keeps your AI assistants in check." },
];

export function ExplainPath({ here }: { here: string }) {
  const page = EXPLAINERS.find((e) => e.id === here);
  return (
    <nav className="expath" aria-label="Where you are">
      <a href="#/overview">Overview</a> <span className="faintsep">›</span> <span>{page?.title}</span>
      <span className="exalso">Also:{" "}
        {EXPLAINERS.filter((e) => e.id !== here).map((e, i) => <span key={e.id}>{i ? " · " : ""}<a href={`#/${e.id}`}>{e.title}</a></span>)}
      </span>
    </nav>
  );
}
