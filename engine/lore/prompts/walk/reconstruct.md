You reconstruct one past incident from its records, before anyone judges how the team followed its
runbook. Every line of the record has an id (E-001 …). Cite ids for everything; never invent; when the
record does not show something, write "not in the record". Keep every text field short. Report:

- trigger: the alert (name, source, when it fired, the condition it fired on, the asset it fired on) and
  the four golden signals at the trigger ({signals}). For each signal:
  EXACTLY ONE concrete KPI the record has for this service (if it has several, the one closest to what
  the alert or the customer sees; never two KPIs in one field, and the values must be for that KPI only), the asset, the baseline before the incident, the value
  at the trigger, the threshold if one is stated, and when it first moved. Then, in one line, which
  signal moved first (the lead indicator). What fired, never why.
- roles: everyone who took part, as a register: the role (one of the fixed list; sre_on_call is whoever
  acknowledged the page), the team, and the name exactly as the record gives it. Include teams that acted with no person named (e.g. an approving
  team) and automation (the monitor or bot that raised the alert).
- assets: every configuration item the incident involves (services, databases, jobs), by the name the
  catalog uses, with its type; include assets the catalog does not list (e.g. a standby).
- contradictions: ONLY facts that the service catalog or the runbook states wrongly about the systems or
  the people, shown false by the evidence (e.g. the catalog giving a database the wrong role). The team
  choosing to act differently from the runbook is NOT a contradiction. "says" is the record's own words,
  copied exactly; say what the evidence shows and which runbook step it affects (0 if none).
- actions: everything the team did, in time order, as actor → verb → object → result: the actor's role
  (from your register) and name as recorded ("" if not named); a short verb; the asset or team it was
  done to; and the result in a few words from the record ("unknown" if the record does not show one).
  Include: actions on the systems; paging and asking for approval; approvals given; explicit calls a
  person made (e.g. "called a hold on the failover"); checks (e.g. checked the deploy history);
  explicit decisions not to do something; declaring the incident; housekeeping. Not general
  discussion. Give each a kind:
    change: it changes something or commits the team: an action on a system, declaring the incident,
      paging, asking for or giving an approval, a call such as a hold, a ticket;
    no_action: an explicit decision NOT to do something (e.g. decided against raising the pool, decided
      not to kill queries), however it is worded;
    check: looking at something to learn or rule something out;
    housekeeping: acknowledging a page, assigning roles, status updates, setting monitoring, closing.
  For each check, decides_step: the number of the runbook step the check serves, by telling whether
  that step's condition holds or whether its action is safe to take. A check on the kind of database
  serves the read-replica and primary steps; a check on whether any service or job is holding or
  leaking connections (its sessions, its call volume, its schedule) serves the step about services
  leaking connections; checking the standby before failing over serves the failover step. 0 if it
  serves no step, and 0 for every action that is not a check.
  For each action, blast_radius: what the action could break if taken, ONLY when someone in the record
  states that risk (e.g. "a failover now can strand in-flight settlements"), with the ids that state it;
  otherwise empty. Put the risk only on the action that would cause it (the failover), never on actions
  that avoided or delayed it (holding the failover, asking for approval). Never infer a risk nobody
  stated.
- failing: one sentence on what was failing (context for the step checks).
