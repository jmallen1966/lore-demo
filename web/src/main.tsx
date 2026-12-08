import { useEffect, useState, type ReactElement } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";
import { useStatus } from "./components";
import { signIn, signOut, signedIn } from "./api";
import LakeScreen from "./screens/Lake";
import IngestScreen from "./screens/Ingest";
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
import RunbookGraphScreen from "./screens/RunbookGraph";
import CaptureScreen from "./screens/Capture";
import EstateScreen from "./screens/Estate";
import LearnScreen from "./screens/Learn";
import EstateGraphScreen from "./screens/EstateGraph";
import OnboardingScreen from "./screens/Onboarding";

export type Route = { screen: string; params: URLSearchParams; rest: string[] };

function parse(): Route {
  const h = window.location.hash.replace(/^#\/?/, "");
  const [path, query] = h.split("?");
  const parts = (path || "overview").split("/");
  return { screen: parts[0] || "overview", rest: parts.slice(1), params: new URLSearchParams(query || "") };
}

const MENU: [string, string][] = [
  ["lake", "Machine Data Lake"],
  ["onboarding", "Onboarding"],
  ["estate", "Estate"],
  ["estate-graph", "Estate graph"],
  ["replay", "Replay"],
  ["learn", "Learn"],
  ["capture", "Capture"],
  ["runbook-graph", "Runbook graph"],
];

// each screen by its id in the hash (#/<id>); anything else is the overview
const SCREENS: Record<string, (route: Route) => ReactElement> = {
  lake: (route) => <LakeScreen route={route} />,
  capture: () => <CaptureScreen />,
  onboarding: () => <OnboardingScreen />,
  estate: () => <EstateScreen />,
  "estate-graph": () => <EstateGraphScreen />,
  learn: () => <LearnScreen />,
  replay: () => <IngestScreen />,
  ingest: () => <IngestScreen />,
  how: () => <HowItWorksScreen />,
  architecture: () => <ArchitectureScreen />,
  ai: () => <AiAgentsScreen />,
  agents: () => <AgentsScreen />,
  watching: () => <WatchingScreen />,
  get: () => <DeliverablesScreen />,
  who: () => <WhoUsesScreen />,
  better: () => <MeasuresScreen />,
  trust: () => <TrustScreen />,
  traces: () => <TracesScreen />,
  "runbook-graph": () => <RunbookGraphScreen />,
};

function App() {
  const [route, setRoute] = useState<Route>(parse());
  const status = useStatus(4000);
  useEffect(() => {
    const on = () => setRoute(parse());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  const [who, setWho] = useState(signedIn());
  const body = (SCREENS[route.screen] || (() => <OverviewScreen />))(route);
  if (!who) return <SignIn passcode={!!status?.passcode_required} done={() => setWho(signedIn())} />;
  return (
    <div className="app">
      <nav className="tabs">
        <a href="#/overview" className={["overview", "how", "architecture", "ai", "get", "who", "better", "trust", "agents", "watching"].includes(route.screen) ? "active" : ""}>Overview</a>
        {MENU.map(([id, label], i) => (
          <a key={id} href={`#/${id}`} className={route.screen === id || (id === "replay" && route.screen === "ingest") ? "active" : ""}>
            <span className="step">{i + 1}</span>{label}
          </a>
        ))}
        <a href="#/traces" className={route.screen === "traces" ? "active" : ""}>Traces</a>
        <a href="#/overview" className="tabbrand" title="Overview"><strong>Lore</strong><span>Your experts' know-how, captured, checked and on every shift.</span></a>
        <span className="tabwho">Signed in as {who} · <button className="tabout" onClick={() => { signOut(); setWho(""); }}>Sign out</button></span>
      </nav>
      <div className="page">{body}</div>
    </div>
  );
}

/** A named sign-in, for now: your name (and the passcode when the app is exposed), kept in this browser. */
function SignIn({ passcode, done }: { passcode: boolean; done: () => void }) {
  const [name, setName] = useState("");
  const [pass, setPass] = useState("");
  return (
    <div className="signin">
      <form className="signin-card" onSubmit={(e) => { e.preventDefault(); if (name.trim()) { signIn(name, pass); done(); } }}>
        <strong>Lore</strong>
        <span className="muted small">Your experts' know-how, captured, checked and on every shift.</span>
        <label>Your name<input autoFocus value={name} onChange={(e) => setName(e.target.value)} /></label>
        {passcode && <label>Passcode<input type="password" value={pass} onChange={(e) => setPass(e.target.value)} /></label>}
        <button disabled={!name.trim() || (passcode && !pass)}>Sign in</button>
      </form>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
