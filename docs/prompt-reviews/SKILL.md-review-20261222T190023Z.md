Text: a skill file, .claude/skills/write-prompt/SKILL.md
For: installs or reviews one text a model will read, in one file or assembled from several, with the owner deciding every change
Checks passed everywhere: 1, 3, 7, 8, 9, 11, 12, 13, 14, 15, 19

## Write prompt
Check 18, No duplicate
  "It installs or reviews one text a model will read, which may be assembled from several files, its parts."
  The front-matter description already says this, so the rule is stated twice. Positive form: "An agent reads this file. In this file that agent is "the skill". "You" is the owner, who asked for the text and decides every change."

## How to work
Check 2, The colleague test
  "Read the checks first and understand them, then hold everything the skill writes to them, replies and rewrites alike."
  "Hold ... to them" reads as keep or as measure against, and a colleague has to guess which. Positive form: "Read the checks first and understand them, then measure everything the skill writes against them, replies and rewrites alike."
Check 16, noted
  "Read the checks first and understand them, then hold everything the skill writes to them, replies and rewrites alike."
  The checks say what a text a reader can follow looks like, and you and a model both read what the skill writes.
Check 10, Say what to do, not what not to do
  "Agreement without a test is no review."
  Says what a review is not. Positive form: "A review tests each change against the checks and the text."

## Step 1. Agree what the text is supposed to do
Check 4, Steps as lists
  "Then say what the text is supposed to do: one sentence on its purpose, and a list of what it tells the model to do."
  Step 1 asks for four things in running prose (the kind, the purpose sentence, the list, a line per part), and each must be present and agreed. Positive form: "Then say what the text is supposed to do, as: one sentence on its purpose; a list of what it tells the model to do; where the text has parts, a line on what each part carries, since a sentence that fits two parts has to land in one."

## Step 2. Redraft
Check 2, The colleague test
  "Rewrite the text so it does what the agreed purpose says, with the checks in hand: each sentence is written to meet them, in the register of the samples."
  A sentence changed here for a check has no record, since step 3 writes down only its own changes and step 4 labels a redraft change "Purpose", so the walk cannot name the check that drove it. Positive form: "Rewrite the text so it does what the agreed purpose says, in the register of the samples, and write down each sentence a check changed here with its check, so the walk can label it."
Check 10, Say what to do, not what not to do
  "You first see it in the walk, so you never read a rewrite without the check or purpose item that drove it."
  A double negative where the positive is shorter. Positive form: "You first see it in the walk, so every rewrite you read comes with the check or purpose item that drove it."

## Step 3. Run the checks
Check 16, noted
  "Read the result again and repeat until a reading changes nothing, since each reading can show a fault the last one hid."
  Each reading can show a fault the last one hid.
Check 18, No duplicate
  "Leave a sentence alone when no check faults it, since every change shown in the walk must carry a check or a purpose item as its reason."
  The rule that every walk change carries its check or purpose item is already in step 2. Positive form: "Leave a sentence alone when no check faults it, since a change without a reason is one you cannot weigh."

## Step 4. Walk
Check 18, No duplicate
  "Go through the text top down, one section at a time."
  "One section at a time" is already set in How to work ("Put one thing to you at a time, a section or one change"). Positive form: "Go through the text top down."

## Step 5. Judge
Check 2, The colleague test
  "Ask once the walk is done whether this step runs, since by then you have read every change and can weigh a second reading against its model call."
  "Ask once" reads as "ask one time" until the reason clause corrects it. Positive form: "When the walk is done, ask whether this step runs, since by then you have read every change and can weigh a second reading against its model call."

## Step 8. Land
Check 5, Context and motivation
  "The commit is yours to make."
  The only ownership line in the text without a reason, while the evaluation line beside it has one. Positive form: "The commit is yours to make, since what lands in the history is your decision."
Check 6, Examples
  "With parts, the count is one per part the run changed, its file name first: `common.md 242 to 230 words; panel.md 180 to 164`."
  One example, outside `<example>` tags, where the check asks for three to five in tags that show the range. Positive form: "With parts, the count is one per part the run changed, its file name first, as in <examples><example>panel.md 180 to 164 words</example><example>common.md 242 to 230 words; panel.md 180 to 164</example><example>common.md 242 to 230 words; channel.md 96 to 90; panel.md 180 to 164</example></examples>"
  Refused: the line is a format shape, like the commit-line shape above it and the Refused shape in step 6, and three examples of one fixed shape would add words without showing a range.
Check 17, Self-check
  "Any evaluation the project runs on its prompts is yours to run, since it costs real model calls."
  The text ends without asking the skill to verify its result; the line is absent only when the model in use verifies on its own. Positive form: "Before you give the commit line, check the word counts against the files and the checks named against the walk, so the history line says what happened."
