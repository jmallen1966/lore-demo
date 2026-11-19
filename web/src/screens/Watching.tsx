// Watching the AI (#/watching), AI observability: how Lore watches its own AI, drawn bottom up like Architecture, each
// layer with what it does above and the technology below. From the bottom: the records Lore keeps about every AI job
// (the record of truth, in your environment); one AI run and what each level of it records; the telemetry Lore
// reports through OpenTelemetry (metadata only); and where it goes. Only Lore's own AI; what is recorded about the
// team's agents belongs on The agents Lore serves.
import { BoxMap, type MapBox } from "./BoxMap";
import { WithLearnMore } from "./Explain";

const GAP = 10, LW = 122, LEFT = 12, BH = 46, TIER = 8, LAYER = 28;
const START = LEFT + LW + 16;
const FULL = 928, RIGHT = START + FULL, WIDTH = RIGHT + 12;
const cols = (n: number) => (FULL - (n - 1) * GAP) / n;
const at = (n: number, i: number) => START + i * (cols(n) + GAP);
const span = (n: number, from: number, to: number) => at(n, to) + cols(n) - at(n, from);

// Rows, top to bottom.
const Y_DEST = 12;                                     // layer 4: where it goes
const Y_TELE = Y_DEST + BH + LAYER;                    // layer 3, upper tier: the signals
const Y_TELE_TECH = Y_TELE + BH + TIER;                // layer 3, lower tier: the Collector
const Y_RUN = Y_TELE_TECH + BH + LAYER;                // layer 2, upper tier: one AI run, level by level
const Y_RUN_TECH = Y_RUN + BH + TIER;                  // layer 2, lower tier: what runs it
const Y_REC = Y_RUN_TECH + BH + LAYER;                 // layer 1, upper tier: the records kept
const Y_REC_TECH = Y_REC + BH + TIER;                  // layer 1, lower tier: where they are kept
const HEIGHT = Y_REC_TECH + BH + 12;

const box = (b: Omit<MapBox, "h"> & { h?: number }): MapBox => ({ h: BH, ...b });

const BOXES: MapBox[] = [
  // Labels.
  box({ id: "l-dest", label: "Where it goes", x: LEFT, y: Y_DEST + 6, w: LW, h: BH - 12, kind: "label",
    text: "Where Lore's telemetry is looked at. Only metadata leaves your environment." }),
  box({ id: "l-tele", label: "Telemetry", x: LEFT, y: Y_TELE, w: LW, h: Y_TELE_TECH + BH - Y_TELE, kind: "label",
    text: "What Lore reports as its AI runs, through OpenTelemetry: names, counts, times, models and outcomes. Prompt and reply text never leaves; it stays in the lake. This is the live view." }),
  box({ id: "l-run", label: "One AI run", x: LEFT, y: Y_RUN, w: LW, h: Y_RUN_TECH + BH - Y_RUN, kind: "label",
    text: "How one piece of AI work runs, and what each level of it records as it goes." }),
  box({ id: "l-rec", label: "Records", x: LEFT, y: Y_REC, w: LW, h: Y_REC_TECH + BH - Y_REC, kind: "label",
    text: "What Lore keeps about every AI job, in your own environment. This is the record of truth." }),

  // Layer 4: where it goes.
  box({ id: "viewer", label: "Trace viewer", x: at(3, 0), y: Y_DEST, w: cols(3), kind: "outside",
    text: "Each run's trace, step by step, to look at while Lore is being built: on the Traces tab, or in the viewer itself.",
    eg: "E.g., Jaeger, which the Traces tab reads." }),
  box({ id: "splunk", label: "Splunk Observability Cloud", x: at(3, 1), y: Y_DEST, w: span(3, 1, 2), kind: "future",
    text: "Planned: traces in APM, and metrics in dashboards and detectors that alert on a cost spike or a run of failing calls. Until Lore is connected, the Collector's files stand in for it." }),

  // Layer 3: telemetry.
  box({ id: "traces", label: "Traces", x: at(3, 0), y: Y_TELE, w: cols(3),
    text: "One trace per run, with its steps, jobs and model calls nested inside: the time each took, whether a saved reply was used, tokens in and out, and any error. The model's own client adds a span for each call, with its status and request id." }),
  box({ id: "metrics", label: "Metrics", x: at(3, 1), y: Y_TELE, w: cols(3),
    text: "AI calls, tokens and time per call, saved replies used and retries, alongside the counts from the rest of Lore.",
    eg: "E.g., gen_ai.client.token.usage, gen_ai.client.operation.duration, lore.ai.jobs." }),
  box({ id: "logs", label: "Logs", x: at(3, 2), y: Y_TELE, w: cols(3),
    text: "Warnings worth a look, such as a pull that could not finish some tickets." }),
  box({ id: "collector", label: "OpenTelemetry Collector", x: START, y: Y_TELE_TECH, w: FULL, kind: "tech",
    text: "Receives everything Lore reports, drops any message content should it ever arrive, and sends it on. Today it writes to files, standing in for Splunk Observability Cloud, and sends traces to the trace viewer. Connecting to Splunk is the Collector's realm and token, not a change to Lore.",
    eg: "E.g., the Splunk Distribution of the OpenTelemetry Collector, which Lore uses." }),

  // Layer 2: one AI run.
  box({ id: "run", label: "Run", x: at(4, 0), y: Y_RUN, w: cols(4),
    text: "One piece of AI work, such as summarizing a group or building a runbook: one trace, start to finish." }),
  box({ id: "step", label: "Step", x: at(4, 1), y: Y_RUN, w: cols(4),
    text: "Each step of the run, in its fixed order, such as the gates, then the procedure, then the audit." }),
  box({ id: "job", label: "AI job", x: at(4, 2), y: Y_RUN, w: cols(4),
    text: "Each AI job within a step, and whether its saved reply was used or the model was called." }),
  box({ id: "call", label: "Model call", x: at(4, 3), y: Y_RUN, w: cols(4),
    text: "Each call to a model: which model, which route, tokens in and out, how long it took, why it stopped, and any error." }),
  box({ id: "framework", label: "AI framework", x: at(4, 0), y: Y_RUN_TECH, w: span(4, 0, 1), kind: "tech",
    text: "Runs each multi-step AI run as a graph, its steps in a fixed order that code sets; the AI never chooses its next step.",
    eg: "E.g., LangGraph, which Lore uses." }),
  box({ id: "gateway", label: "AI gateway", x: at(4, 2), y: Y_RUN_TECH, w: cols(4), kind: "tech",
    text: "Lore's own, and the one door to the models: the usage limit, saved replies, token counts and run records." }),
  box({ id: "route", label: "Model route", x: at(4, 3), y: Y_RUN_TECH, w: cols(4), kind: "tech",
    text: "How the model is reached, chosen by a setting. Each kind of job keeps the model chosen for it.",
    eg: "E.g., the Anthropic API (today), Amazon Bedrock." }),

  // Layer 1: records.
  box({ id: "inputs", label: "Inputs", x: at(6, 0), y: Y_REC, w: cols(6),
    text: "Each job's inputs get a stamp: a short code that changes if any input changes. When the stamp is unchanged, the earlier result is reused and the job isn't run again." }),
  box({ id: "instructions", label: "Instructions", x: at(6, 1), y: Y_REC, w: cols(6),
    text: "Each job follows written instructions. Every result records a stamp of the instructions it used, so you can tell if they changed." }),
  box({ id: "result", label: "Result", x: at(6, 2), y: Y_REC, w: cols(6),
    text: "Every result is kept, with the time it was made, the model that made it, and the route and trace it was made in. Each runbook build is a new version; earlier ones are never overwritten." }),
  box({ id: "checks", label: "Checks", x: at(6, 3), y: Y_REC, w: cols(6),
    text: "Code checks that guardrails are well-formed and that each runbook names no incident outside its group. The audit, itself an AI job, reports mismatches. What they find is shown, never fixed." }),
  box({ id: "signoff", label: "Sign-off", x: at(6, 4), y: Y_REC, w: cols(6), kind: "people",
    text: "A saved group records when it was chosen and which incidents were picked. Each guardrail stays a candidate until a person approves it. An expert validates each runbook in an interview." }),
  box({ id: "usage", label: "Usage and\nlimits", x: at(6, 5), y: Y_REC, w: cols(6),
    text: "One running count covers every AI call and how much text it read and wrote, up to a set limit. Once the limit is reached, Lore makes no more AI calls." }),
  box({ id: "lake", label: "Machine Data Lake", x: at(6, 0), y: Y_REC_TECH, w: span(6, 0, 4), kind: "tech",
    text: "Results, stamps, run records and sign-offs are kept here, in your own environment, named by time and never overwritten.",
    eg: "E.g., Amazon S3, Azure Blob Storage, a Splunk MDL." }),
  box({ id: "counter", label: "Usage\ncounter", x: at(6, 5), y: Y_REC_TECH, w: cols(6), kind: "tech",
    text: "A small database beside the lake, holding the running count of AI calls and text read and written." }),
];

const ARROWS = [
  // the trace viewer gets the traces; Splunk will get everything
  { d: `M${at(3, 0) + cols(3) / 2},${Y_TELE} V${Y_DEST + BH + 2}` },
  { d: `M${at(3, 1) + cols(3) / 2},${Y_TELE} V${Y_DEST + BH + 2}`, dashed: true },
  { d: `M${at(3, 2) + cols(3) / 2},${Y_TELE} V${Y_DEST + BH + 2}`, dashed: true },
  // every level of the run is reported
  ...[0, 1, 2, 3].map((i) => ({ d: `M${at(4, i) + cols(4) / 2},${Y_RUN} V${Y_TELE_TECH + BH + 2}` })),
  // the run reads its inputs and keeps its results
  { d: `M${at(4, 0) + span(4, 0, 2) / 2},${Y_RUN_TECH + BH + 2} V${Y_REC - 2}`, two: true },
];

const LEGEND = [
  { kind: "tech", label: "Technology" },
  { kind: "does", label: "What it does" },
  { kind: "future", label: "Planned" },
  { kind: "people", label: "A person decides" },
];

export default function WatchingScreen() {
  return (
    <WithLearnMore here="watching" title="Watching the AI"
      intro="AI observability: what Lore keeps about every job its AI does, and what it reports as it runs, so you can see what it was given, what it did, and who signed it off.">
    <div className="hiw">
      <BoxMap title="Watching the AI: records, one AI run, telemetry and where it goes" width={WIDTH} height={HEIGHT}
        boxes={BOXES} arrows={ARROWS} legend={LEGEND} />
    </div>
    </WithLearnMore>
  );
}
