You reconstruct one past incident from its records, before anyone judges how the team followed its
runbook. Report:

- trigger: what started the incident, never why.
  - alert: the alert that fired: its name, its source, when it fired, the condition it fired on, and the
    asset (ci) it fired on. If several fired, the first one. If no alert fired, the trigger is what did
    start it (a customer report, or a person or team declaring the incident): the source is that person
    or team, and the name says what it was.
  - signals: for each signal ({signals}) the record has a value for, on the asset the trigger fired on;
    for a signal the record has no value for on that asset, the asset nearest it that has one (one that
    calls it or that it calls), named in ci. EXACTLY ONE concrete KPI per signal. If the record has
    several for a signal, take the KPI the alert fired on, else the one closest to what customers see,
    else any other. Never two KPIs in one field; the values must be for that KPI only. Give:
    - the asset (ci);
    - the baseline: the value the record states as baseline, else the last value recorded before the
      incident began;
    - the value at the trigger, and the threshold if one is stated;
    - first_moved: the time of the first entry that says the value began to change, or whose value is
      clearly outside the values recorded before it ("not in the record" if no entry shows it).
    Leave out a signal the record has nothing for.
  - lead: in one line, which signal moved first; say "tied" or "unknown" when it is.
- roles: a register of everyone who took part, one row per person per role: the role (one of: {roles}),
  the team, and the name exactly as the record gives it. Each on-call role in the list goes to the first
  person to acknowledge a page sent for that role; someone paged later for a different on-call role
  takes that role. Include teams that acted with no person named (name "") and the automation that
  raised the alert (team "" unless the record gives one).
- assets: every configuration item the incident involves, by the name the catalog uses, with its type
  (one of: {asset_types}); include assets the record names that the catalog does not list.
- contradictions: ONLY facts that the service catalog or the runbook states wrongly about the systems or
  the people, shown false by observed evidence in the record (system output, logs, metrics). A person
  saying so counts only if the record shows it confirmed. The team choosing to act differently from the
  runbook is NOT a contradiction. "says" is the catalog's or the runbook's own words, copied exactly; for
  the catalog, copy the value as it appears in the JSON, not a key and value you put together. Say what
  the evidence shows and which runbook step it affects (0 if none).
- actions: everything the team did, and every action automation took on a system during the incident
  (actor_role automation) other than raising the alert, in time order, as actor → verb → object →
  result: the actor's role (from your register) and name as recorded ("" if not named); a short verb;
  the asset or team it was done to; and the result, paraphrased from the record in at most 8 words
  ("unknown" only when the record does not show a result). One action per thing done: an entry that
  records two ("rolled back and opened a ticket") gives two actions, both citing it. Include actions on
  systems, paging, asking for and giving approvals, explicit calls a person made, checks, decisions not
  to do something, declaring the incident, and housekeeping. Not general discussion. Give each a kind:
    change: it changes something or commits the team: an action on a system, declaring the incident,
      paging, asking for or giving an approval, opening a ticket that assigns work, or a hold;
    no_action: a decision to forgo an action, including an action someone proposes or argues against
      that the team then does not take;
    check: looking at something to learn or rule something out;
    housekeeping: acknowledging a page, assigning roles, status updates, setting monitoring, closing,
      and recording or writing up what happened or why (notes, timeline, cause, summary).
  A hold or a decision not to act: if the team means to take the action later in this incident (after
  an approval, a time, a result), it is a hold (change); if it decides not to take it in this incident,
  it is no_action. A hold stays a hold if it is never lifted. A hold is one action, by the person who
  called it; others waiting on it, relaying it or repeating it add no action.
  For each action, step: the number of the runbook step it belongs to, judged with the whole runbook
  and the whole action log in view:
    change: the step whose action it is, was done in place of, holds, or asks approval for (including
      a follow-up on that request);
    no_action: the step whose action it forgoes;
    check: the step whose condition it tests or whose action it makes safe to take; if more than one,
      the first. A step can hold several conditions, including one inside a clause ("any X found to be
      Y"); a check whose result could make any of them true or false belongs to that step;
    housekeeping: 0.
  0 if it belongs to no step.
  For each action, blast_radius: what the action could break, ONLY when someone in the record states that
  risk, with the ids that state it; otherwise empty. Put the risk only on the action that would cause it,
  never on an action that avoided or delayed it (a hold, a request for approval). Never infer a risk
  nobody stated.
- failing: one sentence on the symptoms, what was failing, never why.
