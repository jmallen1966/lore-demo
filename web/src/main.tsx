import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";
import { useStatus } from "./components";
import LakeScreen from "./screens/Lake";
import IngestScreen from "./screens/Ingest";
import TypesScreen from "./screens/Types";
import RunbookScreen from "./screens/Runbook";
import OverviewScreen from "./screens/Overview";
import HowItWorksScreen from "./screens/HowItWorks";
import ArchitectureScreen from "./screens/Architecture";
import AiAgentsScreen from "./screens/AiAgents";

export type Route = { screen: string; params: URLSearchParams; rest: string[] };

function parse(): Route {
  const h = window.location.hash.replace(/^#\/?/, "");
  const [path, query] = h.split("?");
  const parts = (path || "overview").split("/");
  return { screen: parts[0] || "overview", rest: parts.slice(1), params: new URLSearchParams(query || "") };
}

const MENU: [string, string][] = [
  ["lake", "Machine Data Lake"],
  ["ingest", "Ingest"],
  ["types", "Incident groups"],
  ["runbook", "Virtual runbook"],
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
  const body = route.screen === "lake" ? <LakeScreen route={route} /> : route.screen === "types" ? <TypesScreen /> : route.screen === "runbook" ? <RunbookScreen route={route} /> : route.screen === "ingest" ? <IngestScreen /> : route.screen === "how" ? <HowItWorksScreen /> : route.screen === "architecture" ? <ArchitectureScreen /> : route.screen === "ai" ? <AiAgentsScreen /> : <OverviewScreen />;
  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">Lore</div>
        <div className="sub">Your team's incident know-how, captured, checked and put to work.</div>
        <span className="spacer" />
        {status?.passcode_required && (
          <input placeholder="Passcode" type="password" value={pass} style={{ width: 110 }}
            onChange={(e) => { setPass(e.target.value); localStorage.setItem("lore-passcode", e.target.value); }} />
        )}
      </header>
      <nav className="tabs">
        <a href="#/overview" className={route.screen === "overview" ? "active" : ""}>Overview</a>
        <a href="#/how" className={route.screen === "how" ? "active" : ""}>How it works</a>
        <a href="#/architecture" className={route.screen === "architecture" ? "active" : ""}>Architecture</a>
        <a href="#/ai" className={route.screen === "ai" ? "active" : ""}>AI and agents</a>
        {MENU.map(([id, label], i) => (
          <a key={id} href={`#/${id}`} className={route.screen === id ? "active" : ""}>
            <span className="step">{i + 1}</span>{label}
          </a>
        ))}
      </nav>
      <div className="page">{body}</div>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
