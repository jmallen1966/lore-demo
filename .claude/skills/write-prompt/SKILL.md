---
name: write-prompt
description: >-
  Installs or reviews one text a model will read: a system prompt, a job
  prompt, a tool's description or argument descriptions, a note put on a tool
  result, or a skill file. Use it whenever such a text is pasted in or looked
  at, even when the request only says "add a tool", "describe this argument" or
  "look at this prompt", since each of those is model-facing text.
---

# Write prompt

The agent reading this file is "the skill": it installs or reviews one text a model will read, for "you", the owner, who asked for the text and decides every change.

## Inputs

What you give the skill when you invoke it:

- The prompt text, pasted or as a file path.
- Which model will read it, since the guidance is Anthropic's and holds for Claude only; for another model say so and stop.

## How to work

Write replies and rewrites in plain English, in prose, a list or short statements as the matter needs, since the text is read by you and by a model and plain words serve both.

Push back on a suggestion of yours when the checks or the text argue against it, with the reason in a line, since agreement without a test is no review; you still decide.

Put one concept to you at a time, a section or one change, and wait for your answer, since you decide each one on its own.

Write each agreed change into the text's file as it is agreed, so the whole text as it stands is open beside the conversation and the diff against the committed file shows what moved.

## Step 1. Refresh the checks, then read

When the date at the foot of `references/guidance.md` is more than 30 days old, refresh the checks there and the samples in `references/exemplars.md` from Anthropic's prompting best practices page, named at the top of the guidance file, since the page changes and the checks are Anthropic's only while they match it.

Read one exemplar of the text's kind so rewrites sound like a good one, then read the text whole and count the words, since every word is read each time the text is used. Say what kind of text it is, since the kind sets which checks apply, and take your correction.

## Step 2. Optimize

Rewrite the whole text against the checks in `references/guidance.md` that apply to its kind, with what the text says it is for as the measure, changing a sentence only where a check calls for it, since a rewrite for taste alone gives you nothing to decide. Pass over the result until a pass changes nothing, since each pass sees what the last exposed and a fixed count would stop short or run on. Record each change with its check and the reason in a line, and hold them for step 3.

## Step 3. Walk

Go through the text top down, one section at a time. Show the section as it is and as it would be, and under it each change in this shape, so you can take or refuse it without rereading both texts:

```
Check <n>, <its name>: <why, in one line>

**As it is:** "<the sentence>"

**As it would be:** "<the rewrite>"
```

A change of yours in the walk takes the same shape, with your reason in place of the check. Show the section whole when it stands, so you see what the file now holds, and move on.

## Step 4. Judge

Start a separate agent with `references/judge-brief.md`, the text as it now stands in full, the kind, the model, the checks in `references/guidance.md` and the changes you refused in the walk with your reasons, and nothing else, so its reading cannot lean on the project or on the writer's defence. It returns its findings by section. Keep the whole report in a file beside the text, named `<the text's file name>-review-<UTC time as YYYYMMDDTHHMMSSZ>.md`, so your decision on each finding outlives the session and the commit can point to it.

## Step 5. Walk the faulted sections

Go through the sections the judge faulted as in step 3, with the judge's line as the why. Note a finding you refuse in the review file with your reason. When the walk is done, say in a line whether the skill would judge again and why; you decide.

## Step 6. Land

The file already holds the agreed text. Give the commit line in this shape, so the history shows what the text was changed to do and by how much; the commit is yours to make:

```
<your request in one sentence>. Checks <n, n> changed the text; <before> to <after> words.
```

Any evaluation the project runs on its prompts is yours to run, since it costs real model calls.
