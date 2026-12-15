# The candidates task with the canvas on

One-off run of the Match group's candidates task ("Which entities might be duplicates?") with the assistant built canvas=True, the panel form, which the evaluation set does not measure (it runs canvas=False, the channel form). Three trials on claude-sonnet-5-5, tree at 98482bb plus the uncommitted grader widening in app/eval/match.py; script.py is the runner, results.json the records.

| Trial | Calls | Plain prose | Sentences |
|---|---|---|---|
| 1 | candidates, propose, propose | no (bold bullet list) | 8 |
| 2 | candidates, propose, propose | yes | 5 |
| 3 | candidates, propose, propose | no (bold bullet list) | 8 |

Against the channel form: 0 of 3 plain in eval-20261215T192819Z and 194617Z. The canvas note in front of the candidates result moves the shape from 0 of 3 to 1 of 3; the list is not a channel artifact.
