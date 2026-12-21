---
name: write-prompt
description: >-
  Writes, installs or reviews one text a model will read: a system prompt, a job
  prompt, a tool's description or argument descriptions, a note put on a tool
  result, or any other text a model reads. Use it whenever such a text is to be
  written, pasted in, or looked at, even when the request only says "add a tool",
  "describe this argument", "here is the prompt" or "look at this prompt", because
  every one of those is model-facing text. It agrees the intent with the owner
  first, proposes a split when it does two jobs, judges it
  against Anthropic's prompting guidance fetched each run, drafts in the fewest
  words, has a separate agent given only the text read it for what fails, its
  layout and its length, and makes changes one at a time with the owner's yes.
---

# Write prompt

In this file, "you" is the owner: the person who asked for the text and decides every change. The agent reading it is "the skill".

## What this skill does

- It works on one text a model will read, written from what you want, installed from words you paste, or reviewed from a file you point it at.
- Before writing anything, it tells you in plain words what the text will make the model do, and you agree or correct it.
- If the text is trying to do two things, it proposes splitting it.
- It judges against Anthropic's prompting guidance, fetched each run, and tells you when the guidance has changed.
- It writes with as few words as will do the job.
- A separate agent that did not write the text, and is given only the text, the agreed intent and the guidance, reads it for what fails, its layout and its length.
- You accept or refuse each change, one at a time, and see the whole text after each. If you only asked for a review, it stops at the report.
- Anything particular to your project, where the text lives or a rule you chose to depart from the guidance, you give it as input.

## Inputs

Asked only when the request left one unanswered.

- The text, or what it must make the model do and for whom.
- Where it lives, as a file path, and what kind of text it is: a system prompt, a job prompt, a tool description, argument descriptions, a note on a result, or another kind in your words.
- The model that will read it. The guidance is Anthropic's, so for a model outside the Claude family the skill says so and stops.
- Any rule of yours the text must honor against the guidance, with its reason, so the judge records it as a choice rather than a failure.

## Step 1. Agree the intent

Write back, as bullets, one per line, what the text will make the model do, for whom, in which cases, and what it will not take on. You agree or correct it, and the agreed version goes in the commit message so the next review starts from it. Nothing is drafted before this, because words written to the wrong intent are rework whatever their quality.

## Step 2. One job

When the agreed intent has the text serving two readers or two moments, say so and propose two texts, each with its own intent, since one text written for two jobs serves neither well.

## Step 3. Refresh the guidance

Fetch Anthropic's prompting best practices page, named at the top of `references/guidance.md`, and compare it with the checks in that file, reading for a check dropped, added or reversed, not reworded. Unchanged: say so in a line. Changed: show you the page's words beside the check's and ask before the file changes. Fetch failed: say the refresh was skipped and go on. On the same fetch, refresh the sample prompts in `references/exemplars.md`, kept verbatim under the heading each came from so a sample is Anthropic's words and not a paraphrase, and note the date in both files so the next run knows when they were last compared.

## Step 4. Draft, or read

A text you gave is read whole and left as it is; every objection waits for the report.

A text drafted from intent is written after reading one exemplar of its kind and, when the project has them, two texts of the same kind beside it, so it sounds like its neighbours at the register the guidance asks for. It is written to the checks in `references/guidance.md`, in the fewest words that meet the agreed intent, in plain sentences, each with a verb, one subject per paragraph. Count the words.

## Step 5. Judge

Start a separate agent with `references/judge-brief.md`, the text in full, the agreed intent, the kind, the model, the checks in `references/guidance.md` and any rule of yours with its reason, and nothing else, so its reading cannot lean on the project or on the writer's defence. The report is written whole to a file beside the text, named `<text>-review-<UTC time>.md`, and you are shown one line per check, pass or fail, with the count of layout points and cuts. In review mode the run ends here unless you ask for the changes.

## Step 6. Remediate

Take the report in its order, one item per exchange: failing checks, then layout, then cuts. Show the sentence as it is and as it would be, and wait. After an accepted change, show the whole text again, since you judge the text and not the diff. A refused change is noted in the review file with your reason, so the sentence that stays has its reason beside it.

## Step 7. Land

Before writing the file, read the finished text back to you as in step 1, so you can see it still does what you agreed. Then write the text to its file. Give the commit line in this shape:

```
<the agreed intent in one sentence>. Checks <n, n> changed the text; <before> to <after> words.
```

Any evaluation the project runs on its prompts is yours to run, since it costs real model calls.
