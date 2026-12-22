# Prompting guidance

Anthropic's prompting best practices, shortened to checks a model can run against a text. The page: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices. This file is kept by hand from the page; the date at the foot says when it was last compared. Each check names the practice, says what it asks of the text, gives the page's own reason where the page gives one, and names the model or situation where the page ties it to one. A check for a model or situation the text is not for passes.

## General principles

1. **Be clear and direct.** The text gives clear, explicit instructions, and asks outright for anything beyond what the task strictly requires. Reason: the more precisely you explain what you want, the better the result.
2. **The colleague test.** A colleague with minimal context could follow the text. Reason: if they would be confused, Claude will be too.
3. **Output format and constraints.** The text is specific about the output format and the constraints it wants.
4. **Steps as lists.** Where the order or completeness of steps matters, the text gives them as numbered or bulleted steps.
5. **Context and motivation.** The text says why a behaviour matters. Reason: it gives Claude more information about your goals, and Claude can generalise from the explanation.
6. **Examples: relevant, diverse, structured.** Examples mirror the use case, vary enough to show the range, and sit in `<example>` tags, several inside `<examples>`. Reason: examples improve accuracy and consistency.
7. **Three to five examples.** The text carries three to five examples. Reason: for best results.
8. **XML tags.** Each content type sits in its own tag, such as `<instructions>`, `<context>`, `<input>`, with consistent, descriptive names, nested where the content has a hierarchy. Reason: tags help Claude parse complex prompts unambiguously.
9. **A role.** The system prompt sets a role. Reason: it focuses Claude's behaviour and tone for your use case, and even a single sentence makes a difference.
10. **Long data at the top.** With about twenty thousand tokens or more of documents, the documents sit near the top, above the query, instructions and examples. Reason: this improves performance across all models, and a query at the end can improve response quality by up to 30 percent, especially with complex multidocument inputs.
11. **Documents with metadata tags.** Each of several documents sits in a `<document>` tag with `<document_content>` and `<source>` subtags. Reason: for clarity.
12. **Ground in quotes.** For a long-document task, the text asks Claude to quote the relevant parts first. Reason: it helps Claude focus on the relevant content and ignore the rest.
13. **Identity.** Where Claude must identify itself, the system prompt says it is Claude, created by Anthropic, and names the current model.
14. **Model string.** Where the app specifies a model string, the text names the model and its exact model ID.

## Output and formatting

15. **Summary after tool use.** Where visibility matters, the text asks for a quick summary after tool-use tasks. Reason: the latest models are less verbose and might skip detailed summaries for efficiency unless prompted otherwise.
16. **Conciseness on Claude Opus 5.** The text asks explicitly for conciseness. Reason: lowering effort does not reliably shorten its responses. Claude Opus 5.
17. **Progress updates on Claude Fable 5.1.** The text holds no instruction that holds updates back, and asks for them explicitly. Reason: it tends to write few progress updates during long tool-calling turns. Claude Fable 5.1.
18. **Progress updates on Claude Fable 5.2.** The text asks for an opening line and for regular updates. Reason: it sometimes writes few progress updates during long runs of tool calls and might make its first tool call without saying what it is about to do. Claude Fable 5.2.
19. **Say what to do, not what not to do.** Instead of "Do not use markdown in your response", the text says what the response should be, such as "composed of smoothly flowing prose paragraphs".
20. **XML format indicators.** Where the output has parts, the text asks for them in named tags, such as "Write the prose sections of your response in `<smoothly_flowing_prose_paragraphs>` tags."
21. **Match prompt style to the output.** The text's own formatting matches the formatting wanted in the output. Reason: the prompt's formatting may influence Claude's, and removing Markdown from the prompt can reduce Markdown in the output.
22. **Detailed formatting guidance.** Where Markdown and other formatting must be controlled, the text gives explicit guidance, as in the page's sample.
23. **Strict formatting can suppress structure.** A strict formatting prompt is weighed against the model. Reason: depending on the model, a prompt that strict can suppress structure the content needs.
24. **Formatting on Claude Fable 5.1.** The strict formatting prompt is removed or shortened to a brief rule. Reason: it already formats sparingly. Claude Fable 5.1.
25. **Formatting on Claude Sonnet 5.6.** Where lists are wanted, the text carries no rule against them. Reason: it follows formatting instructions very closely. Claude Sonnet 5.6.
26. **Plain-text math.** Where plain text is preferred, the text asks for it, as in the page's sample. Reason: the latest models default to LaTeX for mathematical expressions, equations and technical explanations.
27. **Document creation.** A request for a presentation or visual document asks for design elements, visual hierarchy and animations where appropriate. Reason: the latest models usually produce usable output on the first try.
28. **Structure first, not prefill.** Where output must match a structure, the text asks the model to conform to it first. Reason: newer models can reliably match complex schemas when told to, especially with retries. Replaces prefilled responses.
29. **No preamble, by instruction.** Where a preamble is unwanted, the text says so directly, such as "Respond directly without preamble", or asks for output in XML tags. Replaces prefilled responses.
30. **Refusals, by clear prompting.** Where bad refusals are a concern, the user message prompts clearly. Reason: Claude is much better at appropriate refusals now. Replaces prefilled responses.
31. **Continuations in the user message.** A continuation goes in the user message with the interrupted text, such as "Your previous response was interrupted and ended with `[previous_response]`. Continue from where you left off." Replaces prefilled responses.
32. **Reminders in the user turn.** In long conversations, role and context reminders are injected into the user turn. Replaces prefilled responses.

## Tool use

33. **Explicit action.** A request for a change is a command, "Change this function to improve its performance", not a question such as "Can you suggest some changes". Reason: the latest models are trained for precise instruction following and benefit from explicit direction to use specific tools.
34. **Default to action.** Where Claude should implement changes by default, the system prompt says so, as in the page's `<default_to_action>` block.
35. **Conservative action.** Where Claude should hesitate before changes, the system prompt says so, as in the page's `<do_not_act_before_instructions>` block.
36. **Soften aggressive tool language.** "Use this tool when..." in place of "CRITICAL: You MUST use this tool when...". Reason: these models are more responsive to the system prompt than previous models and might now overtrigger. Claude Opus 4.5 and Opus 4.6.
37. **Parallel tool calls.** Where more parallel calls are wanted, the text carries the page's `<use_parallel_tool_calls>` block. Reason: the models already run parallel calls, and the block can raise this to about 100 percent or set the aggression level.
38. **Sequential execution.** Where less parallelism is wanted, the text asks for sequential execution with brief pauses. Reason: to ensure stability.
39. **Parallel calls in long loops on Claude Fable 5.1.** The parallel-calls instruction goes as a turn-scoped system message after each round of tool results. Claude Fable 5.1, long agent loops.

## Thinking and reasoning

40. **Targeted over blanket defaults.** "Use [tool] when it would enhance your understanding of the problem" in place of "Default to using [tool]". Reason: it does more upfront exploration than previous models, especially at higher effort. Claude Opus 4.6.
41. **No over-prompting.** Instructions such as "If in doubt, use [tool]" are removed. Reason: they cause overtriggering. Claude Opus 4.6.
42. **Commit to an approach.** Where thinking runs long, the text carries the page's commit-to-an-approach block. Reason: it might think extensively, which inflates thinking tokens and slows responses. Claude Opus 4.6.
43. **Reflect on tool results.** Where tool use is interleaved with thinking, the text asks Claude to reflect on tool results before the next step, as in the page's sample.
44. **Limit unwanted thinking.** Where a large or complex system prompt makes Claude think more often than wanted, the text says when to think, as in the page's sample. Reason: thinking adds latency.
45. **Thinking control on Claude Fable 5.2.** The text carries no instruction to answer directly without deliberating; effort is lowered instead. Reason: such an instruction did not stop that model from thinking at medium effort and above. Claude Fable 5.2.
46. **Thinking control on Claude Sonnet 5.6.** Low effort first, then the reduce-thinking prompt tested on that model. Claude Sonnet 5.6.
47. **General guidance over prescribed steps.** The text says "think thoroughly" rather than hand-writing a step-by-step plan. Reason: Claude's reasoning frequently exceeds what a human would prescribe.
48. **Worked examples.** Each example shows a problem, the method to apply, and the expected answer. Reason: multishot examples shape how Claude approaches similar problems in its own thinking.
49. **Self-check.** The text ends by asking Claude to verify the answer against test criteria. Reason: this catches errors reliably, especially for coding and math.
50. **No self-check on Claude Opus 5.** The self-check instruction is absent. Reason: it verifies its work well without one, and the instruction can cause over-verification, which adds tokens and latency. Claude Opus 5.
51. **Chain of thought with thinking off.** The text asks Claude to think through the problem first and put the final answer in `<answer>` tags. Reason: so you can extract it. Thinking off.
52. **Models with safety classifiers.** The text does not ask the model to write out its reasoning. Reason: these models might decline such a prompt. Models with safety classifiers.
53. **Avoid the word "think" on Claude Opus 4.5.** "Consider", "evaluate" or "reason through" in its place. Reason: it is particularly sensitive to the word "think" and its variants. Claude Opus 4.5, thinking off.

## Agentic systems

54. **Context limits in harnesses.** Where the harness compacts context or saves to files, the text carries the page's context-limit block. Reason: otherwise Claude might bring its work to a close as it nears the context limit.
55. **A different first-window prompt.** In a multi-window task, the first window sets up a framework, tests and setup scripts, and later windows iterate on a todo list.
56. **Tests are not to be removed.** The text tells Claude that removing or editing tests is unacceptable. Reason: this leads to better long-term ability to iterate. Multi-window tasks.
57. **Setup scripts.** The text encourages setup scripts, such as `init.sh`, for servers, tests and linters. Reason: this prevents repeated work when continuing from a fresh context window.
58. **A prescriptive fresh start.** A fresh context window is told exactly how to start, such as reviewing progress notes, tests and the git log. Reason: the latest models are extremely effective at discovering state from the local filesystem.
59. **Use the whole context.** In a very long task, the text asks Claude to plan clearly and use its entire output context without running out with significant uncommitted work, as in the page's sample.
60. **Track progress.** The text asks Claude explicitly to track progress and focus on incremental work.
61. **Confirm before risky actions.** The text carries the page's reversibility block. Reason: without guidance it might take actions that are hard to reverse or affect shared systems, such as deleting files, force-pushing, or posting to external services. Claude Opus 4.6.
62. **The payments block.** An agent that handles payments, account numbers, financial records or customer records carries the page's payments block word for word. Reason: it covers full account numbers, claims that a check was done, figures in reports, payments and messages.
63. **The payments block for a paying agent.** Where the agent sends payments, the two sentences starting "Never initiate" and "Prepare the payment request" are left out. Reason: the block tells Claude not to send any payment itself.
64. **Research success criteria.** A research text defines what counts as a successful answer.
65. **Source verification.** A research text asks Claude to verify information across multiple sources.
66. **Structured research.** For complex research, the text asks for competing hypotheses, confidence tracking, self-critique and a notes file, as in the page's sample. Reason: this helps Claude work through large corpora methodically and iteratively critique its findings.
67. **When subagents are warranted.** Where subagents are overused, the text says when they are and are not warranted, as in the page's sample. Reason: it has a strong tendency to use subagents where a simpler, direct approach would suffice. Claude Opus 4.6.
68. **Subagent damping on Claude Opus 5.** The text carries the damping prompt from the page's "Controlling subagent spawning". Reason: it delegates to subagents more readily than prior models. Claude Opus 5.
69. **Clean up temporary files.** A coding text asks Claude to remove temporary files, scripts and helpers at the end of the task. Reason: temporary files can improve outcomes in agentic coding. Agentic coding.
70. **Minimal solutions.** The text carries the page's over-engineering block. Claude Opus 4.5 and Opus 4.6.
71. **General solutions, not test-passing.** The text carries the page's general-purpose-solution block. Agentic coding.
72. **Investigate before answering.** The text carries the page's `<investigate_before_answering>` block. Agentic coding.

## Capability-specific tips

73. **Frontend aesthetics.** A frontend text carries the page's `<frontend_aesthetics>` block. Reason: without guidance, models default to generic patterns that create what users call the "AI slop" aesthetic. Claude Opus 4.5 and Opus 4.6.
74. **Medication dosing.** Where people might ask about medicine doses, the text carries the page's medication block for its model exactly as written. Reason: it has Claude give a child's dose from the product's label, not from memory.

## Migration considerations

75. **Specific about the behaviour wanted.** The text describes exactly what should appear in the output. Migrating to current models.
76. **Modifiers for quality.** The text uses words that ask for more quality and detail. Reason: this can improve Claude's output. Migration.
77. **Features asked for explicitly.** Animations and interactive elements are asked for by name. Migration.
78. **Anti-laziness prompting tuned down.** Guidance that pushed thoroughness or aggressive tool use is reduced. Reason: Claude 4.6 models are more proactive and might overtrigger on instructions that were needed for previous models. Claude 4.6 models.

## Last compared with the page

2026-12-22. The page shows no last-updated date. 105 practices were read; 78 bear on the words of a text and are the checks above. Left out, since no text passes or fails them: the model-specific guidance table, thinking modes and effort, max_tokens and budget_tokens, prefill support, structured outputs, the memory tool, git and file formats for state, verification tools, subagent tools, chaining of API calls, the vision crop tool, payment tool configurations and testing, and passing thinking blocks back. Headings seen: Model-specific guidance; General principles; Output and formatting; Tool use; Thinking and reasoning; Agentic systems; Capability-specific tips; Migration considerations; Next steps.
