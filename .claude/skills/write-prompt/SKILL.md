---
name: write-prompt
description: >-
  Installs or reviews one text a model will read: a system prompt, a job
  prompt, a tool's description or argument descriptions, a note put on a tool
  result, or a skill file. Use it whenever such a text is pasted in or looked
  at, even when the request only says "add a tool", "describe this argument" or
  "look at this prompt", since each of those is a text a model will read.
---

# Write prompt

An agent reads this file. In this file that agent is "the skill". It installs or reviews one text a model will read. "You" is the owner, who asked for the text and decides every change.

## Inputs

The skill works from these:

- The text, which you give it when you run it, pasted or as a file path.
- The checks in `references/guidance.md`, each with the samples that illustrate it.
- When the text is one part of what the model reads, the other parts, as file paths in the order the model reads them. The skill reads them beside the text and changes nothing in them, since each part is reviewed in its own run.

## How to work

Read the checks first and understand them, then hold everything the skill writes to them, replies and rewrites alike. The checks say what a text a reader can follow looks like, and you and a model both read what the skill writes.

When you suggest a change and the checks or the text argue against it, say so, with the reason in a line. Agreement without a test is no review.

Put one thing to you at a time, a section or one change, and wait for your answer. You decide each one on its own.

Write each change into the text's file as soon as it is agreed. A pasted text has no file yet, so first ask where it belongs and save it there. Then the whole text as it stands is open beside the conversation, and the diff against the committed file shows what moved.

## Step 1. Agree what the text is supposed to do

Read the text whole, and the other parts with it. Say what kind of text it is and take your correction, since some checks speak of one kind.

Then say what the text is supposed to do: one sentence on its purpose, and a list of what it tells the model to do. Where there are other parts, the list holds what the text adds to them, since the model reads the parts too. Take your corrections until you agree it. Every rewrite that follows is measured against this, so it is settled once, here.

## Step 2. Redraft

Rewrite the text so it does what the agreed purpose says, with the checks in hand: each sentence is written to meet them, in the register of the samples. Keep the names of tools, files and anything else the model will meet exactly as they are, since the model finds them by name. Read each sentence against the other parts as well, since the model reads them as one text: where a part already says it, or says otherwise, the change shows in the walk with the part named, so you decide which text moves. Hold the redraft aside for step 3. You first see it in the walk, so you never read a rewrite without the check or purpose item that drove it.

## Step 3. Run the checks

Go through the redraft, with the other parts beside it, and rewrite each sentence that fails one of the checks. Leave a sentence alone when no check faults it, since every change shown in the walk must carry a check or a purpose item as its reason. Read the result again and repeat until a reading changes nothing, since each reading can show a fault the last one hid. Write down each change with its check and the reason in one line, and keep the list for the walk.

## Step 4. Walk

Go through the text top down, one section at a time. Show the section as it is and as it would be, and under it each change in this shape, so you can take or refuse it without rereading both texts:

```
Check <n>, <its name>: <why, in one line>

**As it is:** "<the sentence>"

**As it would be:** "<the rewrite>"
```

A change can come from the redraft in step 2 rather than from a check. Label it "Purpose" in place of "Check <n>". As its why, name the item in the purpose list it serves, or give the reason in a line. A change you ask for in the walk takes the same shape, with your reason as the why. When the section is agreed, show it whole as the file now holds it, so you read the saved result once before the next section, then move on.

## Step 5. Judge

Start a separate agent and give it these, and nothing else, so its reading cannot lean on the project or on the writer's defence:

- `references/judge-brief.md`.
- The text as it now stands, in full, and before it the other parts in the model's order, each marked as the brief says, so the judge reads what the model reads and faults only the text.
- The kind.

It returns its findings by section. Save the whole report under `docs/prompt-reviews/`, named `<the text's file name>-review-<UTC time as YYYYMMDDTHHMMSSZ>.md`, so your decision on each finding outlives the session and the commit can point to it.

## Step 6. Walk the faulted sections

Walk the sections the judge faulted as in step 4, with the judge's line as the why. When you refuse a finding, add a line under it in the review file in this shape: `Refused: <your reason>`. When the walk is done, say in a line whether the skill would judge again and why, so you can decide whether step 5 runs again before the final read.

## Step 7. Final read

Show the whole text as the file now holds it, so you read it once end to end before it is committed. Take any change as in step 4, and show the text again until you say it stands.

## Step 8. Land

The commit is yours to make. Count the words in the committed text and in the text as it now stands, the other parts left out since the skill did not touch them, and give the commit line in this shape, so the history shows what the text was changed to do and by how much:

```
<your request in one sentence>. Redrafted for the agreed purpose; checks <n, n> changed the text; <before> to <after> words.
```

Any evaluation the project runs on its prompts is yours to run, since it costs real model calls.
