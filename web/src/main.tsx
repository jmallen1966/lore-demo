import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";
import { useStatus } from "./components";
import LakeScreen from "./screens/Lake";
import IngestScreen from "./screens/Ingest";
import { CaptureScreen, ConnectScreen } from "./screens/VirtualRunbook";
import OverviewScreen from "./screens/Overview";
import HowItWorksScreen from "./screens/HowItWorks";
import ArchitectureScreen from "./screens/Architecture";
import AiAgentsScreen from "./screens/AiAgents";
import AgentsScreen from "./screens/Agents";
import WatchingScreen from "./screens/Watching";
import DeliverablesScreen from "./screens/Deliverables";
import WhoUsesScreen from "./screens/WhoUses";
import MeasuresScreen from "./screens/Measures";
import TrustScreen from "./screens/Trust";
import TracesScreen from "./screens/Traces";
import ExpertsScreen from "./screens/Experts";

export type Route = { screen: string; params: URLSearchParams; rest: string[] };

function parse(): Route {
  const h = window.location.hash.replace(/^#\/?/, "");
  const [path, query] = h.split("?");
  const parts = (path || "overview").split("/");
  return { screen: parts[0] || "overview", rest: parts.slice(1), params: new URLSearchParams(query || "") };
}

const MENU: [string, string][] = [
  ["lake", "Machine Data Lake"],
  ["replay", "Replay"],
  ["connect", "Connect and capture"],
  ["experts", "Ask the experts"],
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
  const body = route.screen === "lake" ? <LakeScreen route={route} /> : route.screen === "capture" || (["playbooks", "runbook"].includes(route.screen) && route.rest[0]) ? <CaptureScreen route={route} />
    : ["connect", "playbooks", "runbook", "types"].includes(route.screen) ? <ConnectScreen /> : route.screen === "replay" || route.screen === "ingest" ? <IngestScreen /> : route.screen === "how" ? <HowItWorksScreen /> : route.screen === "architecture" ? <ArchitectureScreen /> : route.screen === "ai" ? <AiAgentsScreen /> : route.screen === "agents" ? <AgentsScreen /> : route.screen === "watching" ? <WatchingScreen /> : route.screen === "get" ? <DeliverablesScreen /> : route.screen === "who" ? <WhoUsesScreen /> : route.screen === "better" ? <MeasuresScreen /> : route.screen === "trust" ? <TrustScreen /> : route.screen === "traces" ? <TracesScreen /> : route.screen === "experts" ? <ExpertsScreen route={route} /> : <OverviewScreen />;
  return (
    <div className="app">
      <nav className="tabs">
        <a href="#/overview" className={["overview", "how", "architecture", "ai", "get", "who", "better", "trust", "agents", "watching"].includes(route.screen) ? "active" : ""}>Overview</a>
        {MENU.map(([id, label], i) => (
          <a key={id} href={`#/${id}`} className={route.screen === id || (id === "connect" && ["capture", "playbooks", "runbook", "types"].includes(route.screen)) || (id === "replay" && route.screen === "ingest") ? "active" : ""}>
            <span className="step">{i + 1}</span>{label}
          </a>
        ))}
        <a href="#/traces" className={route.screen === "traces" ? "active" : ""}>Traces</a>
        <a href="#/overview" className="tabbrand" title="Overview"><strong>Lore</strong><span>Your experts' know-how, captured, checked and on every shift.</span></a>
        {status?.passcode_required && (
          <input className="tabpass" placeholder="Passcode" type="password" value={pass}
            onChange={(e) => { setPass(e.target.value); localStorage.setItem("lore-passcode", e.target.value); }} />
        )}
      </nav>
      <div className="page">{body}</div>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
