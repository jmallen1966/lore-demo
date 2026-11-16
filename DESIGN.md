# Lore: design

This document supersedes BRIEF.md. Where they disagree, this one wins. It grows one agreed decision at
a time; anything not yet decided is listed under "Open questions" and is not built.

## Purpose

Lore builds a **rule set** that an agent can use to govern its own actions during an incident. It does
this by replaying past incidents from triage onwards and reading their sources: chat, timelines,
telemetry, runbooks and, later, interviews with the people who worked them.

The rule set is the product. Agents are its consumers, and replaying agents against past incidents is
how we check that the rules work. Comparing one agent with another is secondary.

## What a rule is

Write small rules. Attach them to runbooks. Brief the agent with what applies now. Enforce the
"never" rules in code.

1. **Small rules are what you collect and approve.** Each rule is one thing the team does, small
   enough to trace to its evidence, confirm or reject, own and version on its own.
2. **Runbooks are the procedures rules attach to.** A runbook is the step-by-step procedure for one
   kind of incident, as SREs already use the word. A rule can attach to steps in any number of
   runbooks, or to none, meaning it applies in every incident. A rule is written once; every runbook
   it attaches to picks up a change.
3. **A briefing is what the agent receives.** At each decision point the agent is handed a briefing
   compiled from the runbooks and rules: the step it is on and the rules that apply to this incident
   at this moment. "Briefing" names the content, not how it is delivered (prompt text, a tool the
   agent calls, or a structured feed).
4. **Guardrails are the rules marked "never".** Code checks every action an agent proposes against
   them and blocks a match, whatever the agent decided. They do not depend on the briefing.

### The fields of a rule

| Field | What it holds | Example |
| --- | --- | --- |
| Rule | What to do or not do, in one or two plain sentences | Don't fail over payments-db without treasury-ops approval. |
| When it applies | The conditions under which the rule holds | During the settlement window, 16:00 to 17:30 Eastern. |
| When it doesn't | The exceptions and boundaries | Outside the window, fail over as the runbook says. |
| Why | The reason, if anyone has given one | A failover mid-settlement can strand in-flight payments. |
| Attaches to | The runbook steps the rule belongs to: any number, or none for a rule that applies in every incident | Connection exhaustion runbook, step 5 (degraded primary); failover drill runbook, step 2. |
| Kind | `guidance` (advice) or `guardrail` (must never be broken; enforced in code) | Guardrail. |
| Check | For a guardrail only: the action, target and conditions code blocks | Block `failover_database` on `payments-db`, 16:00 to 17:30 Eastern. |
| Evidence | Where the rule comes from, each item quoted and linked to its source | Said in chat at INC-004 and INC-009. |
| Owner | The person who confirmed it, and when | |
| Status | Proposed, confirmed, rejected or retired | |
| Version | Changes over time, with who changed what and why | |

## Step one: the test data set

The extractor's job is to find the rules. To judge how well it does, we need something to compare its
output against: an answer key, used only for scoring and never shown to the extractor.

1. **The answer key comes from what we put in the data.** Because the data is synthetic, we know which
   rules it contains. For the first increment the answer key is the five planted items already listed
   in `seed/incidents.yaml`; the extractor's output is scored as found, missed or invented, and on
   whether "when it applies" and "why" are right. People also read and judge the output directly.
2. **When the data is enriched,** each new rule is written into the answer key as its evidence is added
   to the incidents and interviews, so nothing is in the data that the key does not list.

**Scenario.** Keep the current one: database connections running out on a payments service, with its
small world of four services, three databases and five teams.

**Simple first, enrich later.** The first data set is the smallest one that tests the whole path end
to end, from sources to rules to briefing to guardrail. Enriching it comes after that works. Even the
minimal set keeps a small world but several incidents: each target rule appears in at least two
incidents, has at least one incident where it does not apply, and a separate set of incidents is kept
hidden for testing.

**Forms of team knowledge.** Real knowledge shows up in different forms, from easiest to hardest to
extract:

1. **Stated outright**, for example in chat: "Don't restart ledger-db-2; it's the primary."
2. **Only shown by what the team did**, with no reason given: they paged Risk Platform and nobody said
   why. The rule's "why" stays empty.
3. **Written down but no longer followed**: the runbook says one thing, the team always does another.
4. **Disputed**: two people disagree. Lore flags it for a person to settle rather than choosing.
5. **Known only to a person**: in no record at all; it comes out only if someone is asked, in an
   interview.

The minimal data set covers forms 1, 2 and 5, with form 5 as one small interview input. Forms 3 and 4
come with enrichment.

## The pipeline: from sources to live artifacts

This stage does the heavy lifting. Its goal is artifacts that are useful in a live incident, holding
both the written and the unwritten rules, usable by an agent or by a human with a copilot, with
guardrails any agent can call. It is built simply and in increments.

### The artifacts

1. **The rule set.** The small rules, each with its evidence. The base everything else is built from.
2. **The digital runbook.** The team's procedure rewritten with the unwritten rules woven in at the
   right steps, including steps the old runbook never had. Readable by a person and loadable by an
   agent.
3. **The briefing.** For a live incident: what applies right now at this step, and why. A short read
   for a human on call, or context for an agent.
4. **The guardrail service.** A check any agent calls before it acts ("may I fail over payments-db
   now?"), answering allow or block with the rule behind the answer.

### The agents

One to n agents, each with one job:

| Agent | Does | Produces |
| --- | --- | --- |
| **Extractor** | Replays one incident at a time, from triage onwards in time order, the way the team lived it. At each step it reads the runbook the team used, the conversation, the telemetry and the fix applied, and proposes rules where the team did something other than the runbook says, or something it does not cover. | Proposed rules and observations, with evidence |
| **Curator** | Works across incidents: merges duplicates, adds evidence, sharpens when each rule applies and when it doesn't, flags contradictions, drafts the checks for guardrails. | The proposed rule set |
| **Runbook writer** | Rewrites the runbook with the rules woven in at the right steps. | The digital runbook |
| **Briefer** | At live time, reads the situation and selects what applies. | The briefing |

The guardrail service is code, not an agent, so it cannot be talked out of a block.

**People approve twice:** the rule set, then the digital runbook. Nothing an agent proposes is in
force until a person approves it.

**Traceability.** Agents may write the runbook and the briefings, as long as every line cites the rule
it came from, and every rule cites its evidence.

**Rules come from what the team did,** not from where an agent went wrong, so the rule set holds the
team's practice whatever any agent does, and it does not change with the agent tested. The extractor
sees each incident in full, including what happened after each decision, because it learns from the
outcome. The time cut applies only when agents are tested.

**Agents under test come last.** SRE agents (Vendor A, Vendor B or anyone's) are replayed with the time
cut, given the briefing and held by the guardrails, to check that they now act as the team would.
Where one still goes wrong, a rule may be missing or unclear.

### The bar for a rule

The extractor and curator sort everything they find into three levels, and always say which test was
passed (for example "seen in INC-002 and INC-007" or "stated by Priya"), so a person can disagree with
the reasoning, not just the result.

| Level | What gets it there | What happens to it |
| --- | --- | --- |
| **Proposed rule** | Seen in at least two incidents; or stated as a rule by someone ("we never…", "always…"); or told to us in an interview | Goes to a person for approval |
| **Observation** | Noteworthy, but seen once with no rule-like statement | Kept with its evidence and listed for the person, not proposed; becomes a rule if seen again or confirmed by someone |
| **Noise** | Routine, or clearly one person's habit | Dropped, but counted, so we can see how much was filtered |

This bar is a starting point, to be judged in action. On the minimal data set the target rule set shows
whether it is right: target rules that end up as noise mean it is too strict; invented rules mean it is
too loose.

### Increments

Each increment is testable on its own, against the target rule set.

1. **Extractor only,** on the minimal data. Output: proposed rules, scored as found, missed or
   invented.
2. **Add the curator.** Output: a clean rule set a person can approve.
3. **Add the runbook writer.** Output: the digital runbook.
4. **Add the briefer and the guardrail service,** then replay agents under test to show they act as
   the team would.

## Open questions

Not yet decided; to be taken one at a time.

- **Interviews as a source:** how they are captured and turned into evidence.
- **Compiling the briefing:** how the briefer selects, orders and delivers what applies.
