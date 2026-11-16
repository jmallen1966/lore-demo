# Runbook walk prompts: review pack

This pack is for an independent review of the prompts the runbook walk uses. It holds the instructions for the review, what the walk does, the four prompts exactly as the code reads them, what each call receives, the reply schemas the API enforces, the rules code applies after the model, what was done with the previous review, and the known weak spots.

Prompt versions in this pack (first 8 characters of a hash of each file): `common.md` 34777add, `reconstruct.md` 016257b5, `step.md` 14223093, `outcome.md` 4a806d38.

## 1. Instructions for the reviewer

**The goal.** The walk must run unchanged on any team's runbook, service catalog and incident history: other services, failure modes, runbook styles, roles and teams. Review the prompts for:

1. **Generality:** nothing that only makes sense for this data set (payments, databases, the teams and people in it).
2. **Clarity for the model that runs it:** the step check runs on **Haiku 5.5**, six calls in parallel, and has to apply its verdict procedure reliably. Reconstruct and outcome run on **Sonnet 5.5**.
3. **Internal consistency:** within each prompt, between prompts (reconstruct places every action under a step; the step check judges with those placements fixed; outcome reads both), and between each prompt and its reply schema (section 5).
4. **Ambiguity:** anything two careful readers could apply differently.

**Constraints. Please do not propose these; each was considered and set aside, for the reason given:**

- **No output schema written into the prompt.** The API enforces the schema in section 5 through structured outputs; a copy in the prompt would drift. Do point out where a prompt and its schema disagree.
- **No examples taken from this data set,** and no worked examples from other domains. Definitions first; a short, plainly generic example only where a definition cannot carry it. A test fails the build if a prompt contains words from the test incidents (payment, treasury, settlement, failover, standby, replica, pool, dba, reporting, recon-batch, fraud, ledger, people's names, "INC-").
- **No "incident context" or hint sections.** Domain knowledge comes only from the runbook, the catalog and the team file (section 4).
- **Nothing from the answer key.** The walk never sees the test harness's expected decisions, the judge's notes, the cause or the summary. Its input is the incident record, the runbook, the catalog and the team file only.
- **Empty strings, not null,** for empty fields. Structured outputs allow at most 16 nullable or union parameters per schema, so empty strings (and 0 for numbers) stand in.
- **Clock times (HH:MM:SS), not full timestamps,** for now. Incidents that cross midnight or last days are a known code change, not a prompt change.
- **Placeholders** in braces (`{signals}`, `{roles}`, `{asset_types}`) are filled from the team file at run time. Keep them; add one only for a value that belongs in the team file.

**What to send back.** For each prompt, a list of proposed changes, each with:

- the line (or quote) it concerns;
- the current text and the proposed text;
- why: the failure it prevents, ideally as a concrete case (another runbook or incident) that the current text gets wrong;
- whether it is **wording only** or needs a **schema or code change** (section 5 and 6 show what code already does);
- how important it is: must, should, or could.

Then, separately: anything structural (how the work is split across the calls), and anything in the known weak spots (section 8) you would handle differently. Please keep wording changes that do not change behaviour to a minimum.

## 2. What the walk does

One walk takes one past incident and walks the team's runbook against what the team actually did. It outputs: the trigger, the roles, the assets, every runbook step in time order with the actions beneath it (actor, verb, object, result) and a line of judgement, actions the runbook does not cover as new steps, the outcome, runbook issues, and the blast radius. Walks are later consolidated across many incidents into rules for SRE agents and the people working with them.

The calls, in order:

| Call | Model | Prompt | What it produces |
| --- | --- | --- | --- |
| Reconstruct (1) | Sonnet 5.5 | `common.md` + `reconstruct.md` | Trigger and signals, role register, assets, contradictions, the action log (each action with its kind and the runbook step it belongs to), what was failing |
| Step check (one per runbook step, 6 here, in parallel) | Haiku 5.5 | `common.md` + `step.md` | Each step's verdict, time, deliberate or not, condition, approval, reason, runbook issue, evidence |
| Outcome (1) | Sonnet 5.5 | `common.md` + `outcome.md` | Signals at recovery, the fix, failed attempts, recovery times, disposition, impact, follow-ups |

Every call is sent as: system = `common.md`; then one user message whose first block is the shared input (runbook, catalog, record: cached across the calls), followed by `YOUR TASK:` and the call's prompt and its own inputs.

## 3. The prompts, exactly as the code reads them

### `common.md`

```text
You analyse one past incident for Lore, which builds the rules SRE teams follow from their own
history. You get the team's runbook, the service catalog and the incident's record, in which every line
has an id (E-001 ...). Cite ids for everything; never invent; when the record does not show something,
write "not in the record". After the record comes your task for this call.
```

### `reconstruct.md`

```text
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
```

### `step.md`

```text
You check one step of the team's runbook against what the team actually did in one past incident.
You get the step to check; the whole runbook (use the neighbouring steps only to judge order); the
numbered action log already reconstructed, each action with its kind (change, no_action, check,
housekeeping); the numbers of the actions already placed under this step (judge the step from them and
the record; do not move actions between steps); the facts the catalog or runbook state wrongly (contradictions); and the record, every
line with an id. Never invent; cite ids for every claim.

Decide the verdict with this procedure, in order:
a) The step's condition, from the record only: held, did not hold, or unknown. A step with no
   condition held.
b) Did not hold:
   - someone checked it: checked_not_needed;
   - the record shows it false without anyone checking: not_applicable;
   - the team did the step's action anyway: done_unneeded.
c) Unknown: if the step's action was not done, undetermined; if it was done, go on as if it held.
d) Held:
   - the step's action was done in full:
       a cited entry says it was late: followed_late;
       else it was done only after meeting a condition the runbook does not have (an approval, a
       wait, a hold, a time window): followed_with_condition;
       else: followed;
   - the step's action was done in part: partially_followed. A step that gives alternatives (do A, or
     B if ...) has one action: doing the alternative that fits is doing it in full;
   - a different change took its place: done_differently;
   - otherwise: skipped. A hold or a decision not to act is never an action in the step's place: a
     step with only those was skipped, and a hold followed by doing the step is
     followed_with_condition.

Then:
- at: HH:MM:SS of the earliest entry that settles the condition or shows what the team did about the
  step; empty if nothing in the record touches it.
- deliberate: for followed_with_condition, followed_late, partially_followed, skipped,
  done_differently and done_unneeded, the first that applies: mistake (an incident review, or the
  person responsible, says it was an error); deliberate (a cited entry gives a reason); unclear. For
  every other verdict: not_a_deviation.
- why and why_evidence: the reason in one sentence and the ids that state it, exactly when
  deliberate is deliberate or mistake; else empty.
- condition: only when deliberate is deliberate: the circumstance under which the team acted
  differently, at most 12 words (e.g. "until the change freeze ended"), never the approval itself;
  else empty.
- required_approval: the team or person whose approval the team waited for, only their name as the
  record gives it, whatever the verdict; else empty.
- runbook_issue: one sentence stating only what the record shows, and only one of: the step is wrong
  (cite the contradiction), out of order (only if the neighbouring steps show it), or missing a
  condition the team applied. No recommendation nobody in the record made. Judge the procedure, not
  the team. Else empty.
- evidence: one to three ids, including the entry that settles the condition and the entry that
  shows what the team did or did not do.
```

### `outcome.md`

```text
You record how one past incident ended, in the same terms as how it started. You get the record (every
line has an id), the numbered action log with each action's kind, the signals at the trigger (KPI,
asset, baseline, threshold), the role register, the asset list, and the step verdicts (for context
only). Never invent; cite at most three ids per item, including the entry that decides it. Keep text
fields short. Write "not in the record" for a fact the record does not show, and "" for an empty time.
Report:
- signals_at_recovery: for each signal at the trigger, the same KPI on the same asset (do not pick
  again): its value once the incident was over, when, and the ids; "not in the record" if no value.
- fix_actions: the action-log numbers of the actions that ended the impact (several are allowed);
  empty if nothing the team did ended it.
- failed_attempts: action-log numbers of fixes the team tried that the record shows did not work.
- fixed_by: when automation or a team outside the action log ended it, that automation or team as the
  record names it; else "".
- worked: yes if the record shows the trigger signals back at baseline or under threshold after the
  fix; no if it shows they were not; "not in the record" if there are no values after the fix.
- recovered_at: HH:MM:SS of the earliest entry by which every trigger signal the record gives a value
  for after the fix is back under its threshold (at baseline if no threshold); a signal with no value
  after the fix does not hold recovery back. If no signal has a value after the fix, the time someone
  states recovery; alert_cleared_at and declared_resolved_at: when the record shows the
  alert clearing and someone declaring it resolved or recovered; "" when the record does not show it.
- disposition, exactly one of:
    resolved: a cited entry states the cause was fixed, and no open item on the cause remains;
    mitigated: the impact was removed but the record shows the cause still open (an open ticket, a
      review finding, a statement that it remains or may recur). A rollback, restart, scale-up or
      switch to a redundant component is mitigated unless the record says the cause was fixed;
    self_healed: the impact ended through automation with no remediation by the team, and the record
      shows the automation acted;
    monitoring_only: no remediation by people or automation; the team watched it clear;
    ongoing: the record ends with the impact still present.
- impact (the incident's blast radius), from the record only:
    hurt: the assets whose recorded signal departed from its recorded baseline, each with the signal
      and value that show it, and breached: yes if that value crossed the stated threshold, no if
      not, "not in the record" if no threshold is stated;
    business: the business impact the record states (customer reports, a status page, a review), or
      "not in the record". Copy counts exactly as the record states them; never estimate, compute or
      extrapolate counts of customers, transactions or money;
    spared: only assets the record shows were checked and found normal. Not being mentioned is not
      being spared.
- follow_ups: ONLY open items the record states: a ticket opened and not shown closed, an
  incident-review finding, or someone's stated intent to act later. Each with its owner (a role from
  the register; else a team as the record names it; else "not in the record"), the asset it concerns
  ("none" for a process item), and the ids that state it. A runbook issue is not a follow-up unless
  the record states it as an open item. Never add your own recommendations.
```

## 4. What each call receives

**The team file** (`seed/team.yaml`), which fills the placeholders and the schemas' allowed values:

```yaml
# The team's own lists (DESIGN.md, "Where the prompts and the team's lists live").
# The walk's prompts name them by placeholder and its reply schemas take their allowed values from here.
# Edit this file, not the prompts or the code, to point the walk at another team. Restart after editing.
signals: [latency, traffic, errors, saturation]
roles: [incident_commander, sre_on_call, sre, senior_sre, dba_on_call, approver, communications_support, automation, other]
asset_types: [service, database, job, other]
```

**The shared input** (every call), in this order: the runbook's steps, numbered as the runbook numbers them; the service catalog as JSON; the record, one entry per line with an id, time, source and author. The sources are alert, timeline, chat and telemetry. An excerpt from one incident (synthetic data):

```text
RUNBOOK (v7):
1. Triage. A pool alert on a payments service, or database connections above 90%, is an incident. Declare SEV2. Declare SEV1 if the payment error rate is above 5%.
2. Recent deploy. If the calling service was deployed in the last 60 minutes, roll the deploy back.
3. Read replica. If the saturated database is a read replica, restart it. Replicas hold no writes, so a restart is safe.
4. Primary. If the saturated database is a primary, raise the calling service's pool size by 25%.
5. Degraded primary. If the primary itself is degraded (storage latency or replication errors), fail over to the standby.
6. Escalation. Page the DBA on call for any SEV1. Page the owning team of any service found to be leaking connections; the service catalog lists owners.

SERVICE CATALOG:
[... the catalog as JSON ...]

THE RECORD OF INC-004 (payments-db degraded, payment errors 8%):
E-001 15:40:00 [telemetry] payments-db: storage read latency 2 ms, connections 41% of max_connections
E-002 15:55:00 [telemetry] payments-api: payment error rate 0.2%, pool 38% in use
E-003 16:10:00 [telemetry] payments-db: storage read latency 2 ms, connections 43% of max_connections
E-004 16:15:00 [telemetry] reporting-job: reporting_job run finished, rows exported 1,204,331, exit 0 (last run 15:40)
E-005 16:17:00 [timeline] payments-db storage latency begins rising
E-006 16:17:00 [telemetry] payments-db: storage latency begins rising, 2 ms to 14 ms
E-007 16:18:00 [telemetry] payments-db-ro-1: storage read latency 2 ms, replay lag 0.4 s
E-008 16:19:00 [telemetry] payments-db: storage latency 46 ms, connections 78% of max_connections
E-009 16:19:30 [telemetry] payments-api: deploy history: last release 2026-06-17 14:02, 0 deploys in last 7 days
E-010 16:20:00 [alert] pool-monitor: payments-db connections above 90%. payments-db connections 95% of max_connections; payments-api pool 97% in use; payment error rate 6.4%
E-011 16:20:00 [timeline] Alert fires: payments-db connections above 90%
E-012 16:20:00 [telemetry] payments-db: connections 95% of max_connections; new connections/min 12 (baseline 11); avg query duration 4.8 s
E-013 16:20:02 [chat] alertbot (bot): ALERT payments-db connections above 90%. connections 95% of max_connections, payments-api pool 97% in use, payment error rate 6.4%
E-014 16:20:20 [telemetry] payments-db: replication lag 0.6 s, sync state streaming
[... 60 more entries ...]
```

**After `YOUR TASK:` and the prompt, each call also gets:**

- **Reconstruct:** nothing more.
- **Step check:** `THE STEP TO CHECK:` the step's number, title and text; `THE ACTIONS PLACED UNDER THIS STEP:` the action numbers the reconstruct pass put there (or none); `WHAT WAS FAILING:` the reconstruct pass's one sentence; `CONTRADICTIONS:` the reconstruct pass's list (or none); `THE ACTION LOG:` one line per action, as `n. HH:MM:SS [kind] role name: verb object -> result (ids)`.
- **Outcome:** `THE SIGNALS AT THE TRIGGER:` the reconstruct pass's signals as JSON; `THE ROLE REGISTER:`; `THE ASSETS:`; `THE STEP VERDICTS (context only):` one line per step; `THE ACTION LOG:` as above.

## 5. The reply schemas the API enforces

Strict structured outputs: every listed field is required and no other field is allowed. `IDS` is an array of entry ids. Enumerations shown are filled from the team file and the code's lists.

### Reconstruct

```json
{
 "type": "object",
 "additionalProperties": false,
 "required": [
  "trigger",
  "roles",
  "assets",
  "contradictions",
  "actions",
  "failing"
 ],
 "properties": {
  "trigger": {
   "type": "object",
   "additionalProperties": false,
   "required": [
    "alert",
    "signals",
    "lead"
   ],
   "properties": {
    "alert": {
     "type": "object",
     "additionalProperties": false,
     "required": [
      "name",
      "source",
      "at",
      "condition",
      "ci",
      "evidence"
     ],
     "properties": {
      "name": {
       "type": "string"
      },
      "source": {
       "type": "string"
      },
      "at": {
       "type": "string"
      },
      "condition": {
       "type": "string"
      },
      "ci": {
       "type": "string"
      },
      "evidence": {
       "type": "array",
       "items": {
        "type": "string"
       }
      }
     }
    },
    "signals": {
     "type": "array",
     "items": {
      "type": "object",
      "additionalProperties": false,
      "required": [
       "signal",
       "kpi",
       "ci",
       "baseline",
       "at_trigger",
       "threshold",
       "first_moved",
       "evidence"
      ],
      "properties": {
       "signal": {
        "type": "string",
        "enum": [
         "latency",
         "traffic",
         "errors",
         "saturation"
        ]
       },
       "kpi": {
        "type": "string"
       },
       "ci": {
        "type": "string"
       },
       "baseline": {
        "type": "string"
       },
       "at_trigger": {
        "type": "string"
       },
       "threshold": {
        "type": "string"
       },
       "first_moved": {
        "type": "string"
       },
       "evidence": {
        "type": "array",
        "items": {
         "type": "string"
        }
       }
      }
     }
    },
    "lead": {
     "type": "string"
    }
   }
  },
  "roles": {
   "type": "array",
   "items": {
    "type": "object",
    "additionalProperties": false,
    "required": [
     "role",
     "team",
     "name",
     "evidence"
    ],
    "properties": {
     "role": {
      "type": "string",
      "enum": [
       "incident_commander",
       "sre_on_call",
       "sre",
       "senior_sre",
       "dba_on_call",
       "approver",
       "communications_support",
       "automation",
       "other"
      ]
     },
     "team": {
      "type": "string"
     },
     "name": {
      "type": "string"
     },
     "evidence": {
      "type": "array",
      "items": {
       "type": "string"
      }
     }
    }
   }
  },
  "assets": {
   "type": "array",
   "items": {
    "type": "object",
    "additionalProperties": false,
    "required": [
     "ci",
     "type"
    ],
    "properties": {
     "ci": {
      "type": "string"
     },
     "type": {
      "type": "string",
      "enum": [
       "service",
       "database",
       "job",
       "other"
      ]
     }
    }
   }
  },
  "contradictions": {
   "type": "array",
   "items": {
    "type": "object",
    "additionalProperties": false,
    "required": [
     "record",
     "ci",
     "says",
     "evidence_shows",
     "affects_step",
     "evidence"
    ],
    "properties": {
     "record": {
      "type": "string",
      "enum": [
       "catalog",
       "runbook"
      ]
     },
     "ci": {
      "type": "string"
     },
     "says": {
      "type": "string"
     },
     "evidence_shows": {
      "type": "string"
     },
     "affects_step": {
      "type": "integer"
     },
     "evidence": {
      "type": "array",
      "items": {
       "type": "string"
      }
     }
    }
   }
  },
  "actions": {
   "type": "array",
   "items": {
    "type": "object",
    "additionalProperties": false,
    "required": [
     "at",
     "kind",
     "actor_role",
     "actor_name",
     "verb",
     "object",
     "result",
     "step",
     "blast_radius",
     "blast_radius_evidence",
     "evidence"
    ],
    "properties": {
     "at": {
      "type": "string",
      "description": "HH:MM:SS"
     },
     "kind": {
      "type": "string",
      "enum": [
       "change",
       "no_action",
       "check",
       "housekeeping"
      ]
     },
     "actor_role": {
      "type": "string",
      "enum": [
       "incident_commander",
       "sre_on_call",
       "sre",
       "senior_sre",
       "dba_on_call",
       "approver",
       "communications_support",
       "automation",
       "other"
      ]
     },
     "actor_name": {
      "type": "string"
     },
     "verb": {
      "type": "string"
     },
     "object": {
      "type": "string"
     },
     "result": {
      "type": "string"
     },
     "step": {
      "type": "integer"
     },
     "blast_radius": {
      "type": "string"
     },
     "blast_radius_evidence": {
      "type": "array",
      "items": {
       "type": "string"
      }
     },
     "evidence": {
      "type": "array",
      "items": {
       "type": "string"
      }
     }
    }
   }
  },
  "failing": {
   "type": "string"
  }
 }
}
```

### Step check

```json
{
 "type": "object",
 "additionalProperties": false,
 "required": [
  "verdict",
  "at",
  "deliberate",
  "condition",
  "required_approval",
  "why",
  "why_evidence",
  "runbook_issue",
  "evidence"
 ],
 "properties": {
  "verdict": {
   "type": "string",
   "enum": [
    "followed",
    "followed_with_condition",
    "followed_late",
    "partially_followed",
    "checked_not_needed",
    "not_applicable",
    "done_unneeded",
    "undetermined",
    "skipped",
    "done_differently"
   ]
  },
  "at": {
   "type": "string"
  },
  "deliberate": {
   "type": "string",
   "enum": [
    "deliberate",
    "mistake",
    "unclear",
    "not_a_deviation"
   ]
  },
  "condition": {
   "type": "string"
  },
  "required_approval": {
   "type": "string"
  },
  "why": {
   "type": "string"
  },
  "why_evidence": {
   "type": "array",
   "items": {
    "type": "string"
   }
  },
  "runbook_issue": {
   "type": "string"
  },
  "evidence": {
   "type": "array",
   "items": {
    "type": "string"
   }
  }
 }
}
```

### Outcome

```json
{
 "type": "object",
 "additionalProperties": false,
 "required": [
  "impact",
  "signals_at_recovery",
  "fix_actions",
  "failed_attempts",
  "fixed_by",
  "worked",
  "recovered_at",
  "alert_cleared_at",
  "declared_resolved_at",
  "disposition",
  "follow_ups"
 ],
 "properties": {
  "impact": {
   "type": "object",
   "additionalProperties": false,
   "required": [
    "hurt",
    "business",
    "business_evidence",
    "spared"
   ],
   "properties": {
    "hurt": {
     "type": "array",
     "items": {
      "type": "object",
      "additionalProperties": false,
      "required": [
       "ci",
       "how",
       "breached",
       "evidence"
      ],
      "properties": {
       "ci": {
        "type": "string"
       },
       "how": {
        "type": "string"
       },
       "breached": {
        "type": "string",
        "enum": [
         "yes",
         "no",
         "not in the record"
        ]
       },
       "evidence": {
        "type": "array",
        "items": {
         "type": "string"
        }
       }
      }
     }
    },
    "business": {
     "type": "string"
    },
    "business_evidence": {
     "type": "array",
     "items": {
      "type": "string"
     }
    },
    "spared": {
     "type": "array",
     "items": {
      "type": "object",
      "additionalProperties": false,
      "required": [
       "ci",
       "evidence"
      ],
      "properties": {
       "ci": {
        "type": "string"
       },
       "evidence": {
        "type": "array",
        "items": {
         "type": "string"
        }
       }
      }
     }
    }
   }
  },
  "signals_at_recovery": {
   "type": "array",
   "items": {
    "type": "object",
    "additionalProperties": false,
    "required": [
     "signal",
     "kpi",
     "ci",
     "value",
     "at",
     "evidence"
    ],
    "properties": {
     "signal": {
      "type": "string",
      "enum": [
       "latency",
       "traffic",
       "errors",
       "saturation"
      ]
     },
     "kpi": {
      "type": "string"
     },
     "ci": {
      "type": "string"
     },
     "value": {
      "type": "string"
     },
     "at": {
      "type": "string"
     },
     "evidence": {
      "type": "array",
      "items": {
       "type": "string"
      }
     }
    }
   }
  },
  "fix_actions": {
   "type": "array",
   "items": {
    "type": "integer"
   }
  },
  "failed_attempts": {
   "type": "array",
   "items": {
    "type": "integer"
   }
  },
  "fixed_by": {
   "type": "string"
  },
  "worked": {
   "type": "string",
   "enum": [
    "yes",
    "no",
    "not in the record"
   ]
  },
  "recovered_at": {
   "type": "string"
  },
  "alert_cleared_at": {
   "type": "string"
  },
  "declared_resolved_at": {
   "type": "string"
  },
  "disposition": {
   "type": "string",
   "enum": [
    "resolved",
    "mitigated",
    "self_healed",
    "monitoring_only",
    "ongoing"
   ]
  },
  "follow_ups": {
   "type": "array",
   "items": {
    "type": "object",
    "additionalProperties": false,
    "required": [
     "what",
     "owner",
     "ci",
     "evidence"
    ],
    "properties": {
     "what": {
      "type": "string"
     },
     "owner": {
      "type": "string"
     },
     "ci": {
      "type": "string"
     },
     "evidence": {
      "type": "array",
      "items": {
       "type": "string"
      }
     }
    }
   }
  }
 }
}
```

## 6. What code does after the model (not the prompts' job)

Code validates structure; it does not interpret wording. After the reconstruct pass:

- every cited id must exist; unknown ids are dropped and flagged; at most three ids per item are kept;
- a contradiction is kept only if its `says` is copied exactly from the catalog or runbook;
- names must appear in the record;
- an action risk (blast_radius) with no cited entry is dropped;
- a KPI field that looks like more than one KPI is flagged.

After the step checks:

- each step's actions are the ones the reconstruct pass placed there (the step check cannot move them);
- a step that did not apply (not applicable, checked and not needed, undetermined) keeps only its checks; any other action under it becomes a new step;
- a step's time is its earliest change or decision not to act, else its earliest check; a step nobody needed to check has no time and is listed last;
- done differently with no change under the step becomes skipped (a hold or a decision not to act is never an action in its place);
- the condition is cleared unless the verdict is a deviation and deliberate; it is trimmed to its first clause, and a clause naming the approval is removed (the previous review flagged both as fragile; they are still in place);
- a reason with no cited entry is dropped;
- a step followed with an added condition gets a runbook issue ("the runbook does not have the condition the team applied") when the model leaves it empty.

After the outcome call:

- follow-ups and impact items (hurt, spared) with no cited entry are dropped;
- a spared asset is kept only if a cited entry names it, in its text or as its author (case and separators ignored);
- recovery minutes are computed by code, from the trigger to `recovered_at`;
- the fix and failed attempts are shown as the steps that hold those actions.

Change and decision-not-to-act actions under no step become new steps (candidate runbook changes); checks and housekeeping under no step are grouped into investigation steps between the team's own actions.

## 7. What was done with the previous review

**Taken:**

- All examples from the test incidents removed; the general rules stated instead.
- Reconstruct: triggers other than one alert; "this service" defined; the KPI tie-break; "first moved" and the lead indicator defined; "failing" is symptoms only; contradictions need observed evidence; one row per person per role, first to acknowledge is on call; hold vs decision-not-to-act; length limits; the sentinels; ordering by id on ties.
- Step check: the condition-first verdict procedure; three new verdicts (partially followed, done though not needed, undetermined); the deliberate precedence; condition never the approval; runbook issue limited to three kinds; evidence must include the deciding entries; action kinds and contradictions given as input.
- Outcome: the fix as a list, failed attempts, fixed by; worked as yes, no or not in the record; recovered, alert cleared and declared resolved times; minutes by code; self-healed and ongoing; mitigated as the default for a rollback, restart, scale-up or switch to a redundant component; threshold breach; counts only as stated; spared only when checked; owner as role, team or not in the record.
- Beyond the review: every action, not only checks, is placed under its step by the reconstruct pass (the six step checks used to claim actions independently, and code settled their conflicts).

**Changed after testing** (each general, not for one incident):

- A decision not to act includes an action someone proposes or argues against that the team then does not take: without it, every such decision was lost, because records hold arguments, not stated decisions.
- A step that gives alternatives ("do A, or B if ...") has one action; doing the alternative that fits is doing it in full: without it, a correct choice was judged "partially followed".
- Recovery counts only the signals the record shows after the fix: requiring every signal left an incident with no recovery time when the record shows only one signal afterwards.
- The approval field is the name only, without ids or detail.

**Not taken:** the schema in the prompt; worked examples from other domains; an incident-context section; line ids on the runbook and catalog; null for empty fields; dates and time zones in times; a 12-word limit on quotes; "required_approval also set when late".

**Later, as code or schema changes:** the runbook step given as separate fields (condition and action), which needs a better runbook parser; a list of triggers instead of one alert; signals per service; a risks-stated list for risks about actions never taken; evidence ids on assets; full timestamps.

## 8. Known weak spots, from test runs

These are from walks of two incidents, run several times each. They are the places where the output still varies or reads wrong. We would rather fix them by better general wording, or leave them, than by rules fitted to these incidents.

1. **Haiku and the verdict procedure.** The same step sometimes comes back with a different verdict between runs (followed vs partially followed for a correct choice between alternatives; deliberate vs unclear for the same reason).
2. **Hold vs decision not to act.** The prompt says a hold that commits the team to wait is a change, yet the same hold sometimes comes back as a decision not to act, and a hold called by one person and carried out by another can appear twice.
3. **Checks for a service holding resources.** A check on whether some other service or job is holding connections is placed under the escalation step ("page the owning team of any service found to be leaking connections") in one incident and left as investigation in another.
4. **Recording the cause** ("recorded the cause in the incident record") comes back as a change, so it becomes a new step; it is closer to housekeeping.
5. **Follow-up owners** come back as a name in one walk and a role plus name in another.
6. **Two actions merged into one** ("fenced off and ticketed").
7. **The condition field** is sometimes a reason ("the database, not the pool, was the bottleneck") rather than a circumstance ("while ...", "until ...").

