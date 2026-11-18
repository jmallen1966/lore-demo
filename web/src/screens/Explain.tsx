import { useState } from "react";

// The explanation pages (Overview, How it works, Architecture, AI and agents) share one Learn more panel down their
// left side: the Overview's sections by their exact titles, each opening its detail page. It collapses to a thin
// strip, and stays as the viewer left it.

// The Overview's sections and the page each opens; the Overview's section titles link to the same pages.
export const LEARN: [string, string][] = [
  ["What Lore does", "how"],
  ["What you get", "get"],
  ["Who uses it", "who"],
  ["What gets better", "better"],
  ["Why trust it", "trust"],
];
// The technical pages, listed in the panel as their own group under the sections.
export const UNDER_THE_HOOD: [string, string][] = [
  ["Architecture", "architecture"],
  ["The AI Lore uses", "ai"],
  ["Watching the AI", "watching"],
  ["The agents Lore serves", "agents"],
];
export const learnTarget = (title: string) => LEARN.find(([t]) => t === title)?.[1] || "overview";

const KEY = "lore-learnmore";
const kept = () => { try { return localStorage.getItem(KEY) === "closed"; } catch { return false; } };

export function LearnMore({ here }: { here: string }) {
  const [closed, setClosed] = useState(kept);
  const toggle = () => {
    const next = !closed;
    setClosed(next);
    try { localStorage.setItem(KEY, next ? "closed" : "open"); } catch { /* not kept */ }
  };
  if (closed) {
    return <button className="lmstrip" onClick={toggle} title="Show Learn more" aria-label="Show Learn more">»</button>;
  }
  return (
    <nav className="ovpanel" aria-label="Learn more">
      <div className="lmhead">
        <h2>Learn more</h2>
        <button className="lmtoggle" onClick={toggle} title="Hide Learn more" aria-label="Hide Learn more">«</button>
      </div>
      <ul>
        <li><a href="#/overview" className={here === "overview" ? "here" : ""}>Overview</a></li>
        {LEARN.map(([t, id]) => <li key={t}><a href={`#/${id}`} className={here === id ? "here" : ""}>{t}</a></li>)}
      </ul>
      <h3 className="lmgroup">Under the hood</h3>
      <ul>
        {UNDER_THE_HOOD.map(([t, id]) => <li key={t}><a href={`#/${id}`} className={here === id ? "here" : ""}>{t}</a></li>)}
      </ul>
    </nav>
  );
}

// An explanation page, laid out like the Overview: its title and introduction across the top, then the Learn more
// panel on the left and the page on the right, the panel level with the content.
export function WithLearnMore({ here, title, intro, children }: { here: string; title: string; intro: string; children: React.ReactNode }) {
  return (
    <div className="ov">
      <header className="ovhero">
        <h1 className="exh1">{title}</h1>
        <p className="ovproblem">{intro}</p>
      </header>
      <div className="ovwithpanel"><LearnMore here={here} /><div className="ovmain">{children}</div></div>
    </div>
  );
}
