import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";
import { useStatus } from "./components";
import Incidents from "./screens/Incidents";
import Replay from "./screens/Replay";
import Cards from "./screens/Cards";
import Evaluate from "./screens/Evaluate";
import Limits from "./screens/Limits";
import Scorecard from "./screens/Scorecard";
import Extractor from "./screens/Extractor";
import WalkScreen from "./screens/Walk";

export type Route = { screen: string; params: URLSearchParams; rest: string[] };

function parse(): Route {
  const h = window.location.hash.replace(/^#\/?/, "");
  const [path, query] = h.split("?");
  const parts = (path || "incidents").split("/");
  return { screen: parts[0] || "incidents", rest: parts.slice(1), params: new URLSearchParams(query || "") };
}

export function go(path: string) {
  window.location.hash = "#/" + path;
}

const MENU: [string, string][] = [
  ["walk", "Runbook walk"],
  ["extractor", "Extractor"],
  ["incidents", "Incidents"],
  ["replay", "Replay"],
  ["cards", "Cards"],
  ["evaluate", "Evaluate"],
  ["limits", "Limits"],
  ["scorecard", "Scorecard"],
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

  let body;
  switch (route.screen) {
    case "replay": body = <Replay route={route} status={status} />; break;
    case "cards": body = <Cards />; break;
    case "evaluate": body = <Evaluate status={status} />; break;
    case "limits": body = <Limits />; break;
    case "scorecard": body = <Scorecard />; break;
    case "extractor": body = <Extractor />; break;
    case "walk": body = <WalkScreen />; break;
    default: body = <Incidents />;
  }
  return (
    <div className="app">
      <nav className="nav">
        <div className="brand">Lore</div>
        <div className="sub">Learn the team's rules. Test and limit SRE agents.</div>
        {MENU.map(([id, label], i) => (
          <a key={id} href={`#/${id}`} className={route.screen === id ? "active" : ""}>
            <span className="step">{i + 1}</span>{label}
          </a>
        ))}
        <div className="foot">
          <div className="synthetic" style={{ display: "inline-block", marginBottom: 6 }}>Synthetic data</div>
          <div>Agents: Vendor A, Vendor B (fictional stand-ins built on Claude).</div>
        </div>
      </nav>
      <div className="main">
        <div className="topbar">
          <span className="synthetic">Synthetic data</span>
          <span className="muted">Every incident, message and metric here is invented.</span>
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
