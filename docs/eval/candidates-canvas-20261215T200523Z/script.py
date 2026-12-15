"""One-off: the candidates task with the canvas on, three trials; nothing lands in the kit."""
import functools, json, sys
from app.assistant.claude import ClaudeProvider
from app.assistant import loop
from app.eval import run as R
from app.eval.match import TASKS
from app.eval.grade import is_plain_prose

R.Assistant = functools.partial(loop.Assistant, canvas=True)       # the panel form, for this script only
task = next(t for t in TASKS if t.name == "candidates")
provider = ClaudeProvider(model=None)
out = []
for i in range(3):
    r = R.run_task(task, provider)
    out.append(r)
    print(f"trial {i+1}: passed={r['passed']} plain={is_plain_prose(r['reply'])} sentences={r['sentences']} "
          f"calls={[c['tool'] for c in r['calls']]} failed={[c['name'] for c in r['checks'] if not c['ok']]}")
    print("  ", r["reply"][:400].replace("\n", " | "))
json.dump(out, open(sys.argv[1], "w"), indent=1)
