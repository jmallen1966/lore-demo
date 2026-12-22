# Prompting guidance

Use these checks to validate a text a model will read.

1. **Be clear and direct.** The text gives clear, explicit instructions, and asks outright for anything beyond what the task strictly requires. Reason: the more precisely you explain what you want, the better the result.
2. **The colleague test.** A colleague with minimal context could follow the text. Reason: if they would be confused, the model will be too.
3. **Output format and constraints.** The text is specific about the output format and the constraints it wants.
4. **Steps as lists.** Where the order or completeness of steps matters, the text gives them as numbered or bulleted steps.
5. **Context and motivation.** The text says why a behaviour matters. Reason: it gives the model more information about your goals, and the model can generalise from the explanation.
6. **Examples.** Examples mirror the use case, vary enough to show the range, number three to five, and sit in `<example>` tags, several inside `<examples>`. A worked example shows the problem, the method to apply, and the expected answer. Reason: examples improve accuracy and consistency, and shape how the model approaches similar problems.
7. **XML tags.** Each content type sits in its own tag, such as `<instructions>`, `<context>`, `<input>`, with consistent, descriptive names, nested where the content has a hierarchy. Reason: tags help the model parse complex prompts unambiguously.
8. **A role.** The system prompt sets a role. Reason: it focuses the model's behaviour and tone for your use case, and even a single sentence makes a difference.
9. **Long data at the top.** With about twenty thousand tokens or more of documents, the documents sit near the top, above the query, instructions and examples, each in a `<document>` tag with `<document_content>` and `<source>` subtags, and the text asks for the relevant parts to be quoted first. Reason: this improves performance, a query at the end can improve response quality by up to 30 percent with complex multidocument inputs, and quoting first helps the model focus on the relevant content and ignore the rest.
10. **Say what to do, not what not to do.** Instead of "Do not use markdown in your response", the text says what the response should be, such as "composed of smoothly flowing prose paragraphs".
11. **Match prompt style to the output.** The text's own formatting matches the formatting wanted in the output. Reason: the prompt's formatting may influence the model's, and removing Markdown from the prompt can reduce Markdown in the output.
12. **No preamble, by instruction.** Where a preamble is unwanted, the text says so directly, such as "Respond directly without preamble", or asks for the output in XML tags.
13. **Explicit action.** A request for a change is a command, "Change this function to improve its performance", not a question such as "Can you suggest some changes". Reason: recent models are trained for precise instruction following and benefit from explicit direction to use specific tools.
14. **Calm tool language.** "Use this tool when..." in place of "CRITICAL: You MUST use this tool when...". Reason: recent models are more responsive to the system prompt and might overtrigger.
15. **Targeted instructions over blanket defaults.** "Use [tool] when it would enhance your understanding of the problem" in place of "Default to using [tool]" or "If in doubt, use [tool]", and guidance that pushed thoroughness or aggressive tool use for older models is reduced. Reason: recent models are more proactive, and blanket instructions cause overtriggering.
16. **General guidance over prescribed steps.** The text says "think thoroughly" rather than hand-writing a step-by-step plan. Reason: the model's reasoning frequently exceeds what a human would prescribe.
17. **Self-check.** The text ends by asking the model to verify the answer against test criteria, unless the model in use verifies on its own, in which case the line is absent. Reason: the request catches errors reliably, especially for coding and math, and a model that verifies on its own over-verifies when told to, which adds tokens and latency.
18. **No duplicate.** No sentence says what another already says. Reason: every word is read each time the text is used, and a rule stated twice can drift into two rules.
19. **No contradiction.** No two sentences ask for things that cannot both be done. Reason: the model picks one and the writer cannot know which.
