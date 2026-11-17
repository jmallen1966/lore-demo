import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";
import { useStatus } from "./components";
import WalkScreen from "./screens/Walk";
import LakeScreen from "./screens/Lake";
import IngestScreen from "./screens/Ingest";
import TypesScreen from "./screens/Types";
import RunbookScreen from "./screens/Runbook";

export type Route = { screen: string; params: URLSearchParams; rest: string[] };

function parse(): Route {
  const h = window.location.hash.replace(/^#\/?/, "");
  const [path, query] = h.split("?");
  const parts = (path || "walk").split("/");
  return { screen: parts[0] || "walk", rest: parts.slice(1), params: new URLSearchParams(query || "") };
}

export function go(path: string) {
  window.location.hash = "#/" + path;
}

const MENU: [string, string][] = [
  ["lake", "Machine Data Lake"],
  ["ingest", "Ingest"],
  ["types", "Summarize"],
  ["runbook", "Virtual runbook"],
  ["walk", "Runbook walk"],
];

function App() {
  const [route, setRoute] = useState<Route>(parse());
  const status = useStatus(4000);
  useEffect(() => {
    const on = () => setRoute(parse());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  const [pass, setPass] = useState(localStorage.getItem("lore-passcode") || "");
  const [navOpen, setNavOpen] = useState(localStorage.getItem("lore-nav") !== "closed");
  const toggleNav = () => { localStorage.setItem("lore-nav", navOpen ? "closed" : "open"); setNavOpen(!navOpen); };

  const body = route.screen === "lake" ? <LakeScreen route={route} /> : route.screen === "ingest" ? <IngestScreen /> : route.screen === "types" ? <TypesScreen /> : route.screen === "runbook" ? <RunbookScreen route={route} /> : <WalkScreen />;
  return (
    <div className={`app ${navOpen ? "" : "navclosed"}`}>
      <nav className="nav">
        <button className="navtoggle" onClick={toggleNav} title={navOpen ? "Collapse the menu" : "Expand the menu"}>
          {navOpen ? "«" : "»"}</button>
        {navOpen ? <>
          <div className="brand">Lore</div>
          <div className="sub">Learn the team's practice from past incidents.</div>
        </> : <div className="brand small">L</div>}
        {MENU.map(([id, label], i) => (
          <a key={id} href={`#/${id}`} className={route.screen === id ? "active" : ""} title={label}>
            <span className="step">{i + 1}</span>{navOpen && label}
          </a>
        ))}
      </nav>
      <div className="main">
        <div className="topbar">
          <span className="spacer" />
          {status?.passcode_required && (
            <input placeholder="Passcode" type="password" value={pass} style={{ width: 110 }}
              onChange={(e) => { setPass(e.target.value); localStorage.setItem("lore-passcode", e.target.value); }} />
          )}
          {status && (
            <span className="usage" title={`${status.usage.input_tokens.toLocaleString()} input, ${status.usage.output_tokens.toLocaleString()} output tokens`}>
              {status.model} · {status.store} store · model calls {status.usage.calls.toLocaleString()} / {status.usage.cap.toLocaleString()}
              {status.usage.reached && <strong style={{ color: "var(--mismatch)" }}> · cap reached, no further calls</strong>}
            </span>
          )}
        </div>
        <div className="page">{body}</div>
      </div>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
