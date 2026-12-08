// The agents Lore serves (#/agents): your team's AI assistants, and what Lore gives them, as four cards. Choosing one
// shows what is asked, what Lore gives back, and the limit; the guardrail check's card also shows the path of one
// proposed step.
import { BookOpen, History, MessageSquare, TrafficCone } from "lucide-react";
import { Cards, type Card } from "./Cards";
import { WithLearnMore } from "./Explain";


function Box({ x, y, w, h, name, future, accent }: { x: number; y: number; w: number; h: number; name: string; future?: boolean; accent?: boolean }) {
  return (
    <g>
      <rect x={x} y={y} width={w} height={h} className={"dg-box" + (future ? " dg-future" : "") + (accent ? " dg-accentbox" : "")} />
      <text x={x + w / 2} y={y + h / 2 + 5} textAnchor="middle" className="dg-label">{name}</text>
    </g>
  );
}

function StepPath() {
  return (
    <figure className="hiwfig">
      <svg viewBox="0 0 1000 310" role="img" className="hiwsvg aisvg"
        aria-label="The path of one proposed step: the live briefing gives the AI assistant the runbook's steps and the rules for this moment; the assistant's proposed step goes to the guardrail check, which also holds the rules a person confirmed on the estate; an allowed step reaches your team's tools; a blocked step goes back to the assistant with the rule that stopped it.">
        <defs>
          <marker id="ai-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M0,0 L10,5 L0,10 z" className="dg-head" />
          </marker>
          <marker id="ai-arrow-block" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M0,0 L10,5 L0,10 z" className="ai-blockhead" />
          </marker>
        </defs>
        <Box x={30} y={30} w={200} h={56} name="Live briefing" future />
        <path d="M130,86 V176" className="dg-line dg-loop" markerEnd="url(#ai-arrow)" />
        <text x={142} y={128} className="dg-arrowlabel">steps, caveats and rules</text>
        <text x={142} y={143} className="dg-arrowlabel">for this moment</text>

        <Box x={30} y={180} w={200} h={56} name="AI assistant" />
        <path d="M230,208 H396" className="dg-line dg-loop" markerEnd="url(#ai-arrow)" />
        <text x={313} y={199} textAnchor="middle" className="dg-arrowlabel">proposed step</text>

        <Box x={400} y={30} w={200} h={56} name="The estate" accent />
        <text x={500} y={20} textAnchor="middle" className="dg-accent">rules confirmed by a person</text>
        <path d="M500,86 V176" className="dg-line dg-loop" markerEnd="url(#ai-arrow)" />
        <text x={512} y={136} className="dg-arrowlabel">confirmed rules</text>

        <Box x={400} y={180} w={200} h={56} name="Guardrail check" future />
        <path d="M600,208 H756" className="dg-line dg-loop" markerEnd="url(#ai-arrow)" />
        <text x={678} y={199} textAnchor="middle" className="dg-arrowlabel">allowed step</text>
        <Box x={760} y={180} w={210} h={56} name="Your team's tools" />

        <path d="M500,236 V286 H130 V240" className="ai-blocked" markerEnd="url(#ai-arrow-block)" />
        <text x={315} y={278} textAnchor="middle" className="ai-blockedlabel">blocked step, and the rule that stopped it</text>
      </svg>
      <figcaption className="arkey"><span className="arkeydash" /> still to come <span className="arkeypurple" /> where people decide</figcaption>
    </figure>
  );
}


const SERVES: Card[] = [
  { id: "briefing", icon: MessageSquare, name: "Live briefing", line: "The current step, with the caveats and rules that apply, at each decision.",
    parts: [["The agent asks", "Where am I in this incident, and what applies now?"],
            ["Lore gives back", "The runbook for the signal that fired, the step it is on, and the caveats and rules on that action, read off the estate as it stands."],
            ["The limit", "It gets only what a person has confirmed, never what is still suggested. The briefing guides; the guardrail check is what blocks."]] },
  { id: "check", icon: TrafficCone, name: "Guardrail check", line: "Allowed or blocked, before the agent acts.",
    parts: [["The agent asks", "May I take this step?"],
            ["Lore gives back", "Allowed or blocked, with the rule behind the answer; and whether this action may be taken without asking, by how far a person has moved it up the trust ladder: suggest, approve, tell, auto."],
            ["The limit", "Ordinary software answers, not AI, so the agent can't argue its way past it. Only a person changing a rule, or moving an action on the ladder, changes the answer."]] },
  { id: "testing", icon: History, name: "Testing on past incidents", line: "Played back through past incidents, its choices set beside your team's.",
    parts: [["Your team asks", "How would this agent have handled this past incident?"],
            ["Lore gives back", "Each of its choices, set beside what your team actually did, and how often they matched."],
            ["The limit", "Its choices are compared, never carried out, and Lore only reads from your team's tools."]] },
  { id: "access", icon: BookOpen, name: "Read access", line: "Your team's runbooks and estate, with the evidence behind them, to look up.",
    parts: [["The agent asks", "How does this team handle this kind of incident, and who owns what?"],
            ["Lore gives back", "The runbook, the estate around it, and the incidents and decisions behind every step and fact."],
            ["The limit", "Agents can't change any of it; only people confirm."]] },
];

export default function AgentsScreen() {
  return (
    <WithLearnMore here="agents" title="The agents Lore serves"
      intro="Your team's AI assistants, or agents: what Lore gives them, and where it stops them.">
    <div className="hiw">
      <p className="ailead">These are your team's AI assistants, not Lore's own AI: see <a href="#/ai">The AI Lore uses</a>.</p>
      <Cards label="The agents Lore serves" cards={SERVES} extra={{ check: <div className="agpath"><StepPath /></div> }} />
    </div>
    </WithLearnMore>
  );
}
