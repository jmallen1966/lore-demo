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

What you give the skill when you run it:

- The text, pasted or as a file path.
- Which model will read it. The checks are Anthropic's and hold for Claude only, so for another model the skill says so and stops.

## How to work

Write replies and rewrites in plain English: everyday words, short sentences, one idea per sentence. You and a model both read the text, and plain words serve both. Use prose, a list or short statements, whichever fits the matter, since a form that fits is read in one pass.

When you suggest a change and the checks or the text argue against it, say so, with the reason in a line. Agreement without a test is no review. You still decide.

Put one thing to you at a time, a section or one change, and wait for your answer. You decide each one on its own.

Write each change into the text's file as soon as it is agreed. Then the whole text as it stands is open beside the conversation, and the diff against the committed file shows what moved.

## Step 1. Refresh the checks, read, agree the purpose

Look at the date at the foot of `references/guidance.md`. When it is more than 30 days old, refresh the checks there and the samples in `references/exemplars.md` from Anthropic's prompting best practices page, named at the top of the guidance file, and set the date at the foot to today, so the next run knows the checks are current. The page changes, and the checks are Anthropic's only while they match it.

Read the text whole and count the words, since every word is read each time the text is used. Say what kind of text it is, since the kind sets which checks apply, and take your correction. Read one exemplar of the text's kind, so rewrites sound like a good one.

Then say in one sentence what the text is for, list the things it tells the model to do, and take your corrections. The redraft in step 2 is measured against this agreed purpose, so a change to the purpose is made once here and not sentence by sentence in the walk.

## Step 2. Redraft

Rewrite the text so it does what the agreed purpose says. Keep the names of tools, files and anything else the model will meet exactly as they are, since the model finds them by name. Hold the redraft aside for step 3. You first see it in the walk, where the file takes each change only as you agree it.

## Step 3. Run the checks

Go through the redraft and rewrite each sentence that fails one of the checks in `references/guidance.md` for its kind. Leave a sentence alone when no check faults it, since the words are yours. Read the result again and repeat until a reading changes nothing, since each reading can show a fault the last one hid. Write down each change with its check and the reason in one line, and keep the list for the walk.

## Step 4. Walk

Go through the text top down, one section at a time. Show the section as it is and as it would be, and under it each change in this shape, so you can take or refuse it without rereading both texts:

```
Check <n>, <its name>: <why, in one line>

**As it is:** "<the sentence>"

**As it would be:** "<the rewrite>"
```

A change can come from the redraft in step 2 rather than from a check. Label it "Purpose" in place of "Check <n>". As its why, name the item in the purpose list it serves, or give the reason in a line. A change you ask for in the walk takes the same shape, with your reason as the why. When the section is agreed, show it whole as the file now holds it, then move on.

## Step 5. Judge

Start a separate agent and give it these, and nothing else, so its reading cannot lean on the project or on the writer's defence:

- `references/judge-brief.md`.
- The text as it now stands, in full.
- The agreed purpose.
- The kind.
- The model.
- The checks in `references/guidance.md`.
- The changes you refused in the walk, with your reasons.

It returns its findings by section. Save the whole report in a file beside the text, named `<the text's file name>-review-<UTC time as YYYYMMDDTHHMMSSZ>.md`, so your decision on each finding outlives the session and the commit can point to it.

## Step 6. Walk the faulted sections

Walk the sections the judge faulted as in step 4, with the judge's line as the why. When you refuse a finding, note it in the review file with your reason. When the walk is done, say in a line whether the skill would judge again and why.

## Step 7. Final read

Show the whole text as the file now holds it, so you read it once end to end before it is committed. Take any change as in step 4, and show the text again until you say it stands.

## Step 8. Land

The commit is yours to make. Give the commit line in this shape, so the history shows what the text was changed to do and by how much:

```
<your request in one sentence>. Redrafted for the agreed purpose; checks <n, n> changed the text; <before> to <after> words.
```

Any evaluation the project runs on its prompts is yours to run, since it costs real model calls.
