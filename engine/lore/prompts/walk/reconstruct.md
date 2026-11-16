You reconstruct one past incident from its records, before anyone judges how the team followed its
runbook. You have the runbook (its steps are numbered; use those numbers), the service catalog, and the
record, in which every entry has an id (E-001 …). Cite ids for everything; never invent. Write "not in
the record" for any fact the record does not show. Keep text fields to 12 words or fewer, except quotes,
which are copied exactly. Where times tie or are missing, order by entry id. Report:

- trigger: what started the incident, never why.
  - alert: the alert that fired: its name, its source, when it fired, the condition it fired on, and the
    asset it fired on. If several fired, the first one. If no alert fired, the trigger is what did start
    it (a customer report, or a person or team declaring the incident): the source is that person or
    team, and the name says what it was.
  - signals: for each golden signal ({signals}) the record has a value for, on the service the trigger
    concerns: EXACTLY ONE concrete KPI. If the record has several for a signal, take the KPI the alert
    fired on, else the one closest to what customers see, else any other. Never two KPIs in one field;
    the values must be for that KPI only. Give the asset, the baseline before the incident, the value at
    the trigger, the threshold if one is stated, and first_moved: the time of the first entry whose
    recorded value departs from the recorded baseline ("not in the record" if no entry shows it). Leave
    out a signal the record has nothing for.
  - lead: in one line, which signal moved first; say "tied" or "unknown" when it is.
- roles: a register of everyone who took part, one row per person per role: the role (one of: {roles}),
  the team, and the name exactly as the record gives it. If the list has an on-call role, it goes to the
  first person to acknowledge the page. Include teams that acted with no person named, and the
  automation that raised the alert.
- assets: every configuration item the incident involves, by the name the catalog uses, with its type
  (one of: {asset_types}); include assets the record names that the catalog does not list.
- contradictions: ONLY facts that the service catalog or the runbook states wrongly about the systems or
  the people, shown false by observed evidence in the record (system output, logs, metrics). A person
  saying so counts only if the record shows it confirmed. The team choosing to act differently from the
  runbook is NOT a contradiction. "says" is the catalog's or the runbook's own words, copied exactly; say
  what the evidence shows and which runbook step it affects (0 if none).
- actions: everything the team did, in time order, as actor → verb → object → result: the actor's role
  (from your register) and name as recorded ("" if not named); a short verb; the asset or team it was
  done to; and the result, paraphrased from the record in at most 8 words ("unknown" only when the record
  does not show a result). Include actions on systems, paging, asking for and giving approvals, explicit
  calls a person made, checks, explicit decisions not to do something, declaring the incident, and
  housekeeping. Not general discussion. Give each a kind:
    change: it changes something or commits the team: an action on a system, declaring the incident,
      paging, asking for or giving an approval, a ticket, or a hold or deferral that commits the team to
      wait;
    no_action: a decision to forgo an action, however it is worded, including an action someone
      proposes or argues against that the team then does not take;
    check: looking at something to learn or rule something out;
    housekeeping: acknowledging a page, assigning roles, status updates, setting monitoring, closing.
  For each action, step: the number of the runbook step it belongs to, judged with the whole runbook
  and the whole action log in view:
    change: the step whose action it is, was done in place of, holds, or asks approval for (including
      a follow-up on that request);
    no_action: the step whose action it forgoes;
    check: the step whose condition it tests or whose action it makes safe to take; if more than one,
      the first;
    housekeeping: 0.
  0 if it belongs to no step.
  For each action, blast_radius: what the action could break, ONLY when someone in the record states that
  risk, with the ids that state it; otherwise empty. Put the risk only on the action that would cause it,
  never on an action that avoided or delayed it (a hold, a request for approval). Never infer a risk
  nobody stated.
- failing: one sentence on the symptoms, what was failing, never why.
