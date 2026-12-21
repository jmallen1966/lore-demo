---
name: write-prompt
description: >-
  Writes one new text a model will read in this repo and judges it against
  docs/prompt-checklist.md before it lands: the assistant's system prompt, a job
  prompt (replay, mapping), a tool's description or its argument descriptions, the
  assistant's steps on a guide page, a note the loop puts on a tool result, or a
  group map line. Use it whenever such a text is to be written or a pasted one
  installed, even when the request only says "add a tool", "describe this
  argument", "a line for the result", or "here is the prompt", because every one
  of those produces model-facing text and the repo's rule is that none lands
  unchecked. It refreshes the checklist against its source page, places the text
  by the "What goes where" rule, drafts from the owner's intent or installs the
  owner's words as given, reads the text back as behaviour for the owner to
  confirm it does what they meant, has an agent that did not write the text judge
  it check by check and name what could go, and then makes changes one at a time
  with the owner's yes. It also reviews one text already in the repo when the
  owner names it; the audit of every text in the repo is a job of its own.
---

# Write prompt

One text per run, from intent, pasted words or a file already in the repo to a judged text ready to land, with the owner deciding every change. The repo's rule (CLAUDE.md, "Conventions") is that every text a model reads is checked against `docs/prompt-checklist.md` before it lands and the commit message names the checks that changed it. This skill is how that happens every time rather than from memory.

Prompts are the owner's words. A text the owner pastes is installed as given and critiqued only in the judge's report, never rewritten on the way in. A text drafted from intent is the owner's to accept, change or refuse. Nothing lands on a draft alone.

## Inputs

Ask for what is missing before writing; a guess here costs a round of rework later.

- **Kind.** One of: system prompt, job prompt, tool description, argument descriptions, guide steps, result note, group map line. The kind decides which checks apply and where the text lives (table below).
- **Target model.** The model that will read it, from `.env.example`: the assistant runs on `LORE_ASSISTANT_MODEL`, the replay on `LORE_REPLAY_MODEL`, the mapping job on `LORE_MAPPING_MODEL`. The checklist reduces Anthropic's guidance, so it applies to the Claude family. For a model outside it, say the checklist does not cover that model and stop; judging against the wrong page would give a confident report that means nothing.
- **Source.** One of: the owner's intent, the owner's pasted words, or a text already in the repo to review.
- **The intent.** What the text has to make the model do, for whom, and in which cases. Asked for with every source, pasted and existing included, because step 4 reads the text back against it; for an existing text the intent is what the owner expects of it today, not what its author meant.
- **The owner's text.** Pasted words, when the source is a paste.
- **Where it goes, or is.** The file, or the tool name for a description. For a new tool the description file is named after the tool.

| Kind | Lives in | Checks |
|---|---|---|
| System prompt | `app/assistant/prompts/system.md` | all ten |
| Job prompt | `app/assistant/prompts/<job>.md` | all ten, 6 measured on the eval |
| Tool description | `app/core/services/descriptions/<tool>.md` | 1, 2, 7, 8, 9 |
| Argument descriptions | the `description=` of each Field on the tool's arguments model, in its service module under `app/core/services/` | 1, 3 (exact values where few), 7, 9 |
| Guide steps (the assistant's face) | the job's `steps` in `app/core/guides/__init__.py` | 1, 2, 7, 8 |
| Result note (`<lore>` tag) | the lines `app/assistant/loop.py` writes into the tag | 1, 2, 7 |
| Group map line | `GROUPS` in `app/core/registry/roles.py` | 1, 7, 9 |

## Step 1. Place the text

Place the text before writing a word. The system prompt is read on every call, so a sentence belongs there only when no tool owns it and the code cannot decide it; a sentence that names a tool goes on that tool, a mechanism goes in the result, a sequence is a guide, and anything the dispatcher enforces is not written at all.

Apply the test to the intent, and to each sentence of a pasted or existing text. When part of it belongs elsewhere, say which sentences and where in a line, and ask whether to split before going on. A text in the wrong place fails before its wording is read, so this comes first.

## Step 2. Refresh the checklist

The checklist is the judge; the page it cites is where the guidance comes from. Fetch the page named in the first paragraph of `docs/prompt-checklist.md` and compare it to the ten checks, reading for a check the page has dropped, added or reversed, not for rewording.

- **No change.** Say so in a line and go on.
- **The guidance changed.** Report the difference as a proposed edit to the checklist, with the page's words beside the check's, and wait for the owner's decision. The judgement of this run's text still uses the checklist as it is, so the two decisions stay apart.
- **The fetch fails.** Say the refresh was skipped and judge against the checklist as it is; nothing in the run depends on the network silently.

The checklist's last section records the date it was last checked and the page's heading list, so a run can tell a new difference from one the owner already refused. When that section is missing, propose adding it as part of the refresh. Do not edit the checklist yourself; it is the owner's standard and every change to it goes through them.

## Step 3. Build the text

**Pasted words.** Install as given, in the file for the kind. Change nothing, not spelling, not order. Any objection waits for the judge's report, where the owner sees it beside the check it comes from.

**An existing text.** Read it from the file for the kind, whole, and change nothing. The run goes on from here exactly as for a paste: the text is read back, judged and remediated, and lands in the same file.

**From intent.** Read two sibling texts of the same kind first, so the draft sounds like the repo rather than like a generic prompt: for a tool description, two descriptions of tools in the same group; for a job prompt, the other job prompt; for a result note, the notes already in the loop. Then draft one text, writing to the checks for the kind as you go:

- The first sentence says when the tool is the right call, or who the model is, or what the job writes and for whom (checks 1 and 5).
- Each rule carries its reason in the same sentence, so the model applies it in a case the rule did not foresee (check 2). A rule the code enforces is left out.
- Instructions say what to do; a prohibition stays only where no positive form exists, and then with its reason (check 7).
- Requests for action are commands: "propose it", "read it first", "say so in a line" (check 8).
- Calm prose, no capitals and no emphasis words; they make the model over-use a tool (check 9).
- For arguments with few values, the exact values are listed (check 3).

Write for the owner's voice, which across this repo is plain sentences, each with a verb, one subject per paragraph, no headings inside a description.

## Step 4. Read it back as behaviour

Before the wording is judged, check that the text does what the owner meant. From the text alone, and in the owner's terms rather than the text's, write what the model will do in each case the intent names, then two further lines: the cases the intent names that the text does not decide, and the behaviour the text produces that the intent did not ask for. Show that and wait; the owner says whether it is the functionality they expect.

A gap in a draft is fixed in the text now, since a report on the wording of a text that does the wrong thing is a report the owner cannot use. A gap in a pasted or existing text is shown and the owner decides whether the words change; they are theirs. The step is repeated after step 7 only when a change there was more than wording.

## Step 5. Judge

The judge is a subagent that did not write the text, so the report is a reading rather than a defence. Start it with the brief in `references/judge-brief.md`, giving it the kind, the target model, the text in full, the path of the checklist and the "Applying it" subset for the kind. It returns the report in the fixed shape below. Read it once for anything that misreads the checklist's recorded differences (a deliberate difference is not a failure), and pass it to the owner otherwise unchanged.

```
Text: <kind>, <path or tool name>, for <model>
Checklist refresh: <unchanged | difference proposed | skipped>
Placement: <stays | sentences to move, with where>

Check 1, clear and direct: pass
Check 2, the why is given: fail
  "<the sentence>"
  The rule has no reason. Positive form: "<a rewrite that carries one>"
Check 7, say what to do: pass, with one note
  "<the sentence>" is a prohibition with its reason; the checklist allows it.
...

Shorter: <n> cuts proposed
  "<the sentence>"
  Says what "<the other sentence>" already says. Cut it.
  "<the sentence>"
  Shorter form: "<the same rule and reason in fewer words>"

Commit line: checks 2, 7 changed the text.
```

One entry per applicable check, every failing or noted sentence quoted, the suggested rewrite in the positive form. A check the kind does not apply to is not listed. The Shorter entry is not a check and never fails the text: it quotes each sentence that repeats another, restates what the code enforces or can be said in fewer words with its reason kept, and gives the shorter form.

## Step 6. Remediate with the owner

Show the report. Then take the failing checks one at a time: say the check, show the sentence as it is and as it would be, and wait. After each accepted change, show the whole text again, since a change in one sentence shifts the weight of the others and the owner judges the text, not the diff. A change the owner refuses is recorded in the report with their reason, so the sentence that stays has its reason beside it as the checklist asks.

## Step 7. Shorten

Once the checks are settled, take the report's Shorter entry one cut at a time in the same way: the sentence as it is, the cut or the shorter form, wait, then the whole text again. The shortening comes after the checks because a cut is judged against them: a cut never removes a rule's reason, an exact value, the role sentence or a recorded difference, and a sentence another place owns is moved there rather than dropped. The system prompt is read on every call and a tool description on every turn its tool is listed, so a word that carries nothing there costs on every call; a job prompt is read once per job, so its cuts are worth less and a cut that risks the shape the parser reads is left. Read the text once more at the end for anything the judge did not see that two accepted cuts together have made redundant.

When the owner is done, write the final text to its file and give the commit line. The eval gate is the owner's to run and is not part of this skill; `make eval` costs real model calls, so it runs only when they ask.

## What this skill leaves alone

- The repo's texts as a whole. Judging all of them is an audit over thirty-odd files and a job of its own; this skill reviews one named text per run.
- The dispatcher's rules, roles, tiers and exposure. They are code, and the prompt does not restate them.
- The threshold of a match rule, a list budget, a tool name. Schema and registry data, not prompt text.
