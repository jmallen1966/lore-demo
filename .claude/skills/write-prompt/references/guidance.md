# Prompting guidance

Use these checks to validate a text a model will read. Where the page gives a sample, it follows the check, verbatim.

1. **Be clear and direct.** The text gives clear, explicit instructions, and asks outright for anything beyond what the task strictly requires. Reason: the more precisely you explain what you want, the better the result.

   Less effective: `Create an analytics dashboard`
   More effective: `Create an analytics dashboard. Include as many relevant features and interactions as possible. Go beyond the basics to create a fully-featured implementation.`

2. **The colleague test.** A colleague with minimal context could follow the text. Reason: if they would be confused, the model will be too.

3. **Output format and constraints.** The text is specific about the output format and the constraints it wants.

4. **Steps as lists.** Where the order or completeness of steps matters, the text gives them as numbered or bulleted steps.

5. **Context and motivation.** The text says why a behaviour matters. Reason: it gives the model more information about your goals, and the model can generalise from the explanation.

   Less effective: `NEVER use ellipses`
   More effective: `Your response will be read aloud by a text-to-speech engine, so never use ellipses since the text-to-speech engine will not know how to pronounce them.`

6. **Examples.** Examples mirror the use case, vary enough to show the range, number three to five, and sit in `<example>` tags, several inside `<examples>`. A worked example shows the problem, the method to apply, and the expected answer. Reason: examples improve accuracy and consistency, and shape how the model approaches similar problems.

7. **XML tags.** Each content type sits in its own tag, such as `<instructions>`, `<context>`, `<input>`, with consistent, descriptive names, nested where the content has a hierarchy. Reason: tags help the model parse complex prompts unambiguously.

8. **A role.** The system prompt sets a role. Reason: it focuses the model's behaviour and tone for your use case, and even a single sentence makes a difference.

   System: `You are a helpful coding assistant specializing in Python.`
   User: `How do I sort a list of dictionaries by key?`

9. **Long data at the top.** With about twenty thousand tokens or more of documents, the documents sit near the top, above the query, instructions and examples, each in a `<document>` tag with `<document_content>` and `<source>` subtags, and the text asks for the relevant parts to be quoted first. Reason: this improves performance, a query at the end can improve response quality by up to 30 percent with complex multidocument inputs, and quoting first helps the model focus on the relevant content and ignore the rest.

   ```xml
   <documents>
     <document index="1">
       <source>annual_report_2023.pdf</source>
       <document_content>
         {{ANNUAL_REPORT}}
       </document_content>
     </document>
     <document index="2">
       <source>competitor_analysis_q2.xlsx</source>
       <document_content>
         {{COMPETITOR_ANALYSIS}}
       </document_content>
     </document>
   </documents>

   Analyze the annual report and competitor analysis. Identify strategic advantages and recommend Q3 focus areas.
   ```

   ```xml
   You are an AI physician's assistant. Your task is to help doctors diagnose possible patient illnesses.

   <documents>
     <document index="1">
       <source>patient_symptoms.txt</source>
       <document_content>
         {{PATIENT_SYMPTOMS}}
       </document_content>
     </document>
     <document index="2">
       <source>patient_records.txt</source>
       <document_content>
         {{PATIENT_RECORDS}}
       </document_content>
     </document>
     <document index="3">
       <source>patient01_appt_history.txt</source>
       <document_content>
         {{PATIENT01_APPOINTMENT_HISTORY}}
       </document_content>
     </document>
   </documents>

   Find quotes from the patient records and appointment history that are relevant to diagnosing the patient's reported symptoms. Place these in <quotes> tags. Then, based on these quotes, list all information that would help the doctor diagnose the patient's symptoms. Place your diagnostic information in <info> tags.
   ```

10. **Say what to do, not what not to do.** Instead of "Do not use markdown in your response", the text says what the response should be, such as "composed of smoothly flowing prose paragraphs".

    Instead of: `Do not use markdown in your response`
    Try: `Your response should be composed of smoothly flowing prose paragraphs.`
    XML indicator: `Write the prose sections of your response in <smoothly_flowing_prose_paragraphs> tags.`

11. **Match prompt style to the output.** The text's own formatting matches the formatting wanted in the output. Reason: the prompt's formatting may influence the model's, and removing Markdown from the prompt can reduce Markdown in the output.

12. **No preamble, by instruction.** Where a preamble is unwanted, the text says so directly, or asks for the output in XML tags.

    `Respond directly without preamble. Do not start with phrases like 'Here is...', 'Based on...', etc.`

13. **Explicit action.** A request for a change is a command, not a question. Reason: recent models are trained for precise instruction following and benefit from explicit direction to use specific tools.

    Less effective (the model will only suggest): `Can you suggest some changes to improve this function?`
    More effective (the model will make the changes): `Change this function to improve its performance.` Or: `Make these edits to the authentication flow.`

14. **Calm tool language.** A calm statement of when the tool is the right call, in place of emphasis. Reason: recent models are more responsive to the system prompt and might overtrigger.

    Where you might have said `CRITICAL: You MUST use this tool when...`, use more normal prompting such as `Use this tool when...`

15. **Targeted instructions over blanket defaults.** Guidance that pushed thoroughness or aggressive tool use for older models is reduced. Reason: recent models are more proactive, and blanket instructions cause overtriggering.

    Replace `Default to using [tool]` with `Use [tool] when it would enhance your understanding of the problem.` An instruction that overtriggers: `If in doubt, use [tool]`.

16. **General guidance over prescribed steps.** The text says "think thoroughly" rather than hand-writing a step-by-step plan. Reason: the model's reasoning frequently exceeds what a human would prescribe.

17. **Self-check.** The text ends by asking the model to verify the answer against test criteria, unless the model in use verifies on its own, in which case the line is absent. Reason: the request catches errors reliably, especially for coding and math, and a model that verifies on its own over-verifies when told to, which adds tokens and latency.

    `Before you finish, verify your answer against [test criteria].`

18. **No duplicate.** No sentence says what another already says. Reason: every word is read each time the text is used, and a rule stated twice can drift into two rules.

19. **No contradiction.** No two sentences ask for things that cannot both be done. Reason: the model picks one and the writer cannot know which.
