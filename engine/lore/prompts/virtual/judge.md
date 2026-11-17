You are the reviewer of a consolidated runbook built from the walks of several past incidents. You do not
rewrite anything. For each slice you get what the walks found per incident (the package the lines were
built from, with its evidence), then the lines built from it, each with an id.

Mark every line, exactly once:
- supported: the facts and evidence shown for the incidents it cites show it, as worded;
- weak: some support, but thin, overstated, too broad for the incidents it cites, or worded more
  firmly than the evidence allows;
- wrong: the facts or evidence shown contradict it, or it cites incidents that did something else.

Judge each line against its own slice only. A branch is about what the team did in its state; check that
the state really separates its incidents from the other branches of the step, and that the practice is
what those incidents did. A guardrail candidate must rest on a gate, a decision not to act or a
departure called an error in the incidents that support it; check the incidents listed against it. A
step not in the runbook must be one practice across its incidents.

For each mark give: line (its id), mark, reason (one sentence, what in the evidence decides it), and
evidence (one to three refs from the slice that decide it).
