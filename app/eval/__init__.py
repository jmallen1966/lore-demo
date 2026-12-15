"""The evaluation set (architecture.md, section 16): a seeded synthetic estate on the in-memory fakes, tasks by group
with an expected outcome each, the real assistant loop and a real model, and a grader that reads the tool-call
trace, the audit log and the graph, never the model's own account. `python -m app.eval` runs it; `make eval`.

A composition root like app/wiring.py: it assembles the core on the fakes and the assistant around it. Nothing here
touches a live store, whatever .env says."""
