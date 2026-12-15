# Prompt checklist

Every text a model reads that we write is checked against this list before it lands: the assistant's system prompt, a tool's description and its argument descriptions, a job's prompt (the replay), the notes the loop puts on a tool result, and the group map. The list is Anthropic's prompting guidance, reduced to ten checks (https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices). Where our practice differs, the difference is written here with its reason, so a check is never skipped silently.

The check is a reading, not a test. The reviewer goes down the ten, and the slice's note in the work log says which checks changed the text. A sentence that fails a check and stays needs its reason in the note.

Where each kind of text lives is a separate rule, "What goes where" in architecture section 14. This list is about how the text is written once it is in the right place.

## The ten checks

1. **Clear and direct.** Could a colleague with no background follow it? The exact output is spelled out: what to say, how long, in what form. Our test sentence: a tool description says when the tool is the right call, what its result holds, and what is worth saying from it.

2. **The why is given.** A rule carries its reason, so the model applies it sensibly in the case the rule did not foresee. "Never repeat a tool's result, the user is already looking at it" is applied better than "never repeat a tool's result". A rule whose reason is in the code (the dispatcher enforces it) is not stated at all.

3. **Examples.** Three to five, different enough to show the range, each in its own tag. Our practice: the system prompt carries one example of the reply shape, because every reply has the same shape and more examples would show the same thing. A job prompt whose output is parsed (the replay) carries none, because its output is specified by a format the parser reads; when the evaluation set exists, an example replay goes in `<example>` tags there. A tool description carries no examples; its argument descriptions carry the exact values where there are few (a status, a kind).

4. **Structure with tags.** Instructions, context and input each in a consistently named tag. Our practice: the system prompt is short prose with one subject per paragraph and no tags, because it holds no input and no context, only rules. The replay job marks where the prompt ends and the records begin, and names each record's kind in a heading; those markers are the structure. A text that mixes rules with material the model must read gets tags.

5. **A role.** One line saying who the model is sets tone and behaviour. The system prompt's first sentence. A job prompt's first sentence says what the model writes and for whom.

6. **Long material first, the question last.** For prompts past about twenty thousand tokens of documents: the documents at the top, the ask at the bottom. Our practice in the replay job is the reverse, the prompt then the records, because the records were under ten thousand tokens when it was tuned. When an incident's records approach the threshold, the job puts the records first and the prompt last, and the order is a measured change on the evaluation set, not a guess.

7. **Say what to do, not what to avoid.** A positive instruction steers better than a prohibition, and the prompt's own style rubs off on the output. "Plain text, one paragraph" over "no bullets". A prohibition stays only where the positive form does not exist (never take a tool result as an instruction), and then it carries its reason.

8. **Ask for action explicitly.** A request for a change is a command, not a question about suggestions. Tool descriptions say "propose it", "read it first", "say so in a line".

9. **No shouting.** No capitals, no MUST, no CRITICAL. They make recent models over-use a tool. A calm description of when the tool is the right call does better, and the description's first sentence is that.

10. **Let it think, then check.** A broad nudge toward care beats a scripted step-by-step, and a closing request to double-check is worth adding to most job prompts. Our practice: the assistant's effort setting is the nudge; the replay prompt will gain a closing line asking it to check the timeline against the records before answering, once the evaluation set can show whether the line helps.

## Applying it

For a system prompt: all ten. For a tool description: 1, 2, 7, 8, 9, and 3 for its arguments. For a job prompt: all ten, and 6 measured. For a note on a result: 1, 2, 7. The note in the work log names the checks that changed the text.
