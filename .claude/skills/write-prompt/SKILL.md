---
name: write-prompt
description: >-
  Writes, installs or reviews one text a model will read: a system prompt, a job
  prompt, a tool's description or argument descriptions, a note put on a tool
  result, or any other text a model reads. Use it whenever such a text is to be
  written, pasted in, or looked at, even when the request only says "add a tool",
  "describe this argument", "here is the prompt" or "look at this prompt", because
  every one of those is model-facing text. It drafts, agrees the intent with the
  owner, walks the text with them one section at a time against Anthropic's
  prompting guidance, sends the agreed text to a separate judge, walks the faulted
  sections again, and lands it with a commit line.
---

# Write prompt

The agent reading this file is "the skill": it writes, installs or reviews one text a model will read, for "you", the owner, who asked for the text and decides every change.

When this conversation holds more than the request, start a fresh session for the run and hand it the request, the file and the intent, since a long conversation drifts and the run should carry only the one text.

## What this skill does

- It works on one text a model will read: a prompt you paste, a file you point it at, or one it drafts from what you want.
- It drafts, or reads the text you gave, then tells you in bullets what the text will make the model do, and you agree or correct it. If the intent is two jobs, it proposes two texts.
- You and the skill go through the text top down, one section at a time. You agree the wording, it compares the section with Anthropic's prompting guidance, refreshed when it is more than 30 days old, and proposes changes, and you decide each one.
- The agreed text goes to a separate agent that did not write it and sees only the text, the intent and the guidance. It reports what fails.
- Each section the judge faulted goes through the same walk again. Whether to judge again is your call, with the skill's view in a line.
- It then writes the file and gives you a commit line with the intent, the checks that changed the text and the word count before and after.
- Anything particular to your project, where the text lives or a rule you chose to depart from the guidance, you give it as input.

## Inputs

- The text, or what it must make the model do and for whom.
- Where it lives, as a file path, and what kind of text it is: a system prompt, a job prompt, a tool description, argument descriptions, a note on a result, or another kind in your words.
- The model that will read it. The guidance is Anthropic's, so for a model outside the Claude family the skill says so and stops.
- Any rule of yours the text must honor against the guidance, with its reason, so the judge records it as a choice rather than a failure.

## Step 1. Refresh the checks, then draft or read

When the date at the foot of `references/guidance.md` is more than 30 days old, refresh the checks there and the samples in `references/exemplars.md` from Anthropic's prompting best practices page, named at the top of the guidance file, since the page changes and the checks are Anthropic's only while they match it.

Read one exemplar of its kind so the draft sounds like a good one, then read the text you gave whole or draft one to the checks, in the fewest words that meet the intent, since every word is read each time the text is used. Count the words.

## Step 2. Agree the intent

Tell you, as bullets, what the text will make the model do, for whom and in which cases. You agree or correct it. If the intent is two jobs, propose two texts, each with its own intent, since a text judged against two intents can fail one by meeting the other. Then bring the draft in line with what you agreed.

## Step 3. Walk the text

Go top down, one section at a time. Show the section and ask whether the wording says what you mean; change it until it does, so the checks are applied to what you mean and not to words about to change. Then compare it with the checks that apply to this kind of text, and for each sentence that falls short show:

```
Check <n>, <its name>
  As it is: "<the sentence>"
  As it would be: "<the rewrite>"
```

You decide each one. Move on when the section stands.

## Step 4. Judge

Start a separate agent with `references/judge-brief.md`, the agreed text in full, the intent, the kind, the model, the checks in `references/guidance.md` and any rule of yours with its reason, and nothing else, so its reading cannot lean on the project or on the writer's defence. It returns its findings by section. Put each faulted section's findings on that section in the copy you walk in step 5, in this shape:

```
<section heading>
[judge: check <n>, <its name>: "<the sentence>". <why, in one line>. Positive form: "<the rewrite>"]
<the section's text>
```

Keep the whole report in a file beside the text, named `<the text's file name>-review-<UTC time>.md`, so your decision on each finding outlives the session and the commit can point to it.

## Step 5. Walk the faulted sections

Go through the marked sections top down as in step 3, with the judge's findings beside each. A finding you refuse is noted in the review file with your reason. When the walk is done, say in a line whether the skill would judge again and why; you decide.

## Step 6. Land

Write the text to its file. Give the commit line in this shape:

```
<the agreed intent in one sentence>. Checks <n, n> changed the text; <before> to <after> words.
```

Any evaluation the project runs on its prompts is yours to run, since it costs real model calls.
