// Watching the AI (#/watching), AI observability: what Lore records about its own AI, as the path of one AI job in
// clickable boxes (inputs, instructions, model, result, checks, sign-off), with usage and limits alongside. Only Lore's
// own AI; what is recorded about the team's agents belongs on The agents Lore serves.
import { BoxMap, type MapBox } from "./BoxMap";
import { WithLearnMore } from "./Explain";

const Y = 70, W = 130, H = 70, STEP = 162;
const xs = (i: number) => 18 + i * STEP;

const BOXES: MapBox[] = [
  { id: "inputs", label: "Inputs", x: xs(0), y: Y, w: W, h: H,
    text: "Each job's inputs get a stamp: a short code that changes if any input changes. When the stamp is unchanged, the earlier result is reused and the job isn't run again." },
  { id: "instructions", label: "Instructions", x: xs(1), y: Y, w: W, h: H,
    text: "Each job follows written instructions. Every result records a stamp of the instructions it used, so you can tell if they changed." },
  { id: "model", label: "Model", x: xs(2), y: Y, w: W, h: H,
    text: "Each job is one call to the AI service, using the kind of model chosen for that job. Every result records which model answered it." },
  { id: "result", label: "Result", x: xs(3), y: Y, w: W, h: H,
    text: "Every result is kept, with the time it was made. Each runbook build is a new version; earlier ones are never overwritten." },
  { id: "checks", label: "Checks", x: xs(4), y: Y, w: W, h: H,
    text: "Code checks that guardrails are well-formed and that each runbook names no incident outside its group. The audit, itself an AI job, reports mismatches. What they find is shown, never fixed." },
  { id: "signoff", label: "Sign-off", x: xs(5), y: Y, w: W, h: H, kind: "people",
    text: "A saved group records when it was chosen and which incidents were picked. Each guardrail stays a candidate until a person approves it. An expert validates each runbook in an interview." },
  { id: "usage", label: "Usage and limits", x: xs(0), y: 200, w: xs(5) + W - xs(0), h: 56, kind: "outside",
    text: "One running count covers every AI call and how much text it read and wrote, up to a set limit. Once the limit is reached, Lore makes no more AI calls." },
];

const ARROWS = [0, 1, 2, 3, 4].map((i) => ({ d: `M${xs(i) + W},${Y + H / 2} H${xs(i + 1) - 2}` }));

export default function WatchingScreen() {
  return (
    <WithLearnMore here="watching" title="Watching the AI"
      intro="AI observability: what Lore records about every job its AI does, so you can see what it was given, what it did, and who signed it off.">
    <div className="hiw">
      <BoxMap title="Watching the AI: the path of one AI job" width={1000} height={276} boxes={BOXES} arrows={ARROWS} />
    </div>
    </WithLearnMore>
  );
}
