# Prompting guidance

Anthropic's prompting best practices, reduced to ten checks: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices. Step 3 compares this file with the page each run.

1. **Clear and direct.** A colleague with no background could follow it. The exact output is spelled out: what to say, how long, in what form. A tool description says when the tool is the right call, what its result holds, and what is worth saying from it.
2. **The why is given.** Each rule carries its reason, so the model applies it sensibly in a case the rule did not foresee. A rule the code enforces is not stated.
3. **Examples.** Three to five, different enough to show the range, each in its own tag. A text whose output is parsed shows the shape with placeholders, not content. A tool description carries none; its arguments list the exact values where there are few.
4. **Structure with tags.** Instructions, context and input each in a consistently named tag whenever the text mixes rules with material the model must read. Short rules alone need none.
5. **A role.** One line in the system prompt saying who the model is, or what the job writes and for whom.
6. **Long material first, the question last.** Past about twenty thousand tokens of documents, the documents at the top and the ask at the bottom.
7. **Say what to do, not what to avoid.** A prohibition stays only where no positive form exists, and then with its reason.
8. **Ask for action explicitly.** A request for a change is a command, not a question about suggestions.
9. **No shouting.** Soften aggressive language such as "CRITICAL: You MUST", since it makes recent models over-use a tool. A calm statement of when the tool is the right call does better.
10. **Let it think, then check.** A broad nudge toward care over scripted steps. A closing request to verify helps most models; Claude Opus 5 verifies on its own and over-verifies when told to, so for it such a line is removed, not rewritten.

## Which checks apply

A system prompt or a job prompt: all ten. A tool description: 1, 2, 7, 8, 9, and 3 for its arguments. Steps or a note the model reads mid-run: 1, 2, 7. A one-line label: 1, 7, 9. Another kind: the nearest of these, named in the report.

## Last compared with the page

2026-12-21. Checks 1 to 10 as on the page, wording aside, after check 5 lost "first" and check 9 became soften rather than forbid, both at the owner's word that day. The page's agentic, capability and migration sections were read as a summary only. Headings seen: Model-specific guidance; General principles; Output and formatting; Tool use; Thinking and reasoning; Agentic systems; Capability-specific tips; Migration considerations; Next steps.
