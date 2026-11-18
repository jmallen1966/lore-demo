// AI and agents: the two AIs readers mix up, kept apart. First the AI inside Lore (what each job produces), then the
// team's AI assistants, which Lore holds to the playbook and guardrails (still to come): one diagram of a proposed
// step's path, where the guardrail check lets it through or blocks it.
import { WithLearnMore } from "./Explain";

const JOBS: [string, string][] = [
  ["Note how each incident started", "A fingerprint of how it started, used to find incidents that started the same way"],
  ["Summarize each incident", "A summary, linked to its records"],
  ["Name each group", "A short name and a one-line description"],
  ["Write each group's brief", "A document of what its incidents show together"],
  ["Draft each group's guardrails", "What never to do and what needs approval first, each for a person to approve"],
  ["Write each group's playbook", "What to check, how to find the cause, what to do"],
  ["Audit each group's guardrails and playbook", "Where each line came from, what's unknown, and who to ask"],
];

// Moved here from the Overview, which now shows only their names.
const MEASURES: [string, string][] = [
  ["AI assistants proven on real incidents", "Their actions are checked against what your team really did."],
  ["AI assistants you can trust", "Guardrails block the moves your team would never make."],
  ["More automation, safely", "As an AI assistant proves itself, it handles more of each incident."],
];

const KEEPS: [string, string][] = [
  ["Live briefing", "At each moment of an incident, the assistant gets the steps that fit that moment and the guardrails it must follow."],
  ["Guardrail check", "Every step the assistant proposes is checked before it reaches your team's tools. The check is ordinary software, not AI, so a step a guardrail forbids, or one that lacks the approval it needs, is blocked, however the assistant reasoned."],
  ["Testing on past incidents", "Before it's trusted on a live incident, the assistant works through real past incidents, and its actions are checked against what your team really did."],
];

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
        aria-label="The path of one proposed step: the live briefing gives the AI assistant the steps and guardrails for this moment; the assistant's proposed step goes to the guardrail check, which also holds the approved guardrails from the virtual runbook; an allowed step reaches your team's tools; a blocked step goes back to the assistant with the guardrail that stopped it.">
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
        <text x={142} y={128} className="dg-arrowlabel">steps and guardrails</text>
        <text x={142} y={143} className="dg-arrowlabel">for this moment</text>

        <Box x={30} y={180} w={200} h={56} name="AI assistant" />
        <path d="M230,208 H396" className="dg-line dg-loop" markerEnd="url(#ai-arrow)" />
        <text x={313} y={199} textAnchor="middle" className="dg-arrowlabel">proposed step</text>

        <Box x={400} y={30} w={200} h={56} name="Virtual runbook" accent />
        <text x={500} y={20} textAnchor="middle" className="dg-accent">guardrails approved by a person</text>
        <path d="M500,86 V176" className="dg-line dg-loop" markerEnd="url(#ai-arrow)" />
        <text x={512} y={136} className="dg-arrowlabel">approved guardrails</text>

        <Box x={400} y={180} w={200} h={56} name="Guardrail check" future />
        <path d="M600,208 H756" className="dg-line dg-loop" markerEnd="url(#ai-arrow)" />
        <text x={678} y={199} textAnchor="middle" className="dg-arrowlabel">allowed step</text>
        <Box x={760} y={180} w={210} h={56} name="Your team's tools" />

        <path d="M500,236 V286 H130 V240" className="ai-blocked" markerEnd="url(#ai-arrow-block)" />
        <text x={315} y={278} textAnchor="middle" className="ai-blockedlabel">blocked step, and the guardrail that stopped it</text>
      </svg>
      <figcaption className="arkey"><span className="arkeydash" /> still to come <span className="arkeypurple" /> where people decide</figcaption>
    </figure>
  );
}

export default function AiAgentsScreen() {
  return (
    <WithLearnMore here="ai" title="How you'll know it's working"
      intro="Measured in recovery time, in trust you can test, and in know-how that stays when people leave.">
    <div className="hiw">
      <p className="ailead">Two different AIs: the one inside Lore, which reads and writes, and your team's AI assistants, which Lore keeps in check.</p>

      <section className="arsec">
        <h2>The AI inside Lore</h2>
        <p className="ailead">Lore uses AI to read the records and write what people review. It never changes anything in your team's
          tools, and nothing it writes takes effect until a person approves it.</p>
        <table className="aijobs">
          <caption>What Lore's AI does</caption>
          <thead><tr><th>Job</th><th>What it produces</th></tr></thead>
          <tbody>{JOBS.map(([j, o]) => <tr key={j}><td>{j}</td><td>{o}</td></tr>)}</tbody>
        </table>
        <p className="ainote">Each job gets the AI model that suits it: smaller, faster ones for simple work, the strongest for the hard
          writing. The choices change as models improve.</p>
      </section>

      <section className="arsec">
        <h2>Your team's AI assistants <span className="artag aitag">still to come</span></h2>
        <p className="ailead">AI assistants that help your team during incidents are often called agents. Lore holds them to the playbook
          and guardrails your team approved: they get the right step at each moment, and pass the guardrails before acting.</p>
        <StepPath />
        <dl className="aikeeps">
          {KEEPS.map(([t, d]) => <div key={t}><dt>{t}</dt><dd>{d}</dd></div>)}
        </dl>
        <h3 className="aisub">How you'll know it's working</h3>
        <dl className="aikeeps">{MEASURES.map(([t, d]) => <div key={t}><dt>{t}</dt><dd>{d}</dd></div>)}</dl>
        <div className="aitrust"><strong>How trust grows</strong>
          <p>As an assistant proves itself, your team can hand it more of each incident, a little at a time, and the guardrails still
            apply to every step.</p></div>
      </section>
    </div>
    </WithLearnMore>
  );
}
