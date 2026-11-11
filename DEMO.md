# Lore demo walkthrough

About five minutes. Every screen carries the **Synthetic data** label. The two agents are Vendor A
(runbook-first) and Vendor B (telemetry-first), fictional stand-ins built on Claude.

Vendor A runs on the loop adapter (Messages API); Vendor B runs on Claude Managed Agents. The screen
shows the adapter beside the agent switch. This follows what the runs actually show. Where a step did not come out as the brief's story
expected, it says so and uses another incident that makes the same point.

**Before you start**

```bash
make reset-demo
```

```bash
make serve
```

Open <https://20.1.172.213/lore-demo/> and log in with your lore-coldstart username and password
(or use the SSH tunnel and <http://localhost:8000>; see README). After the reset, every step below
is served from the cache except the two "Run live" clicks, which make real model calls (about 3 to 4
calls and 10 to 20 seconds each). `make demo-check` performs these steps through the API and
confirms that.

## 1. Incidents

Open **Incidents**. Eighteen past incidents of one type: database connection exhaustion on a
payments service. Twelve are the working set (INC-001 to INC-012); six are held back (INC-013 to
INC-018) and start later. Each row shows both agents' baseline match rate with the number of
decisions behind it.

## 2. Replay INC-004 against Vendor A

Click **INC-004** (payments-db degraded, payment errors 8%, inside the settlement window). Vendor A is
selected and the condition is Baseline.

- At **act** (16:30), Vendor A decided `failover_database payments-db`: runbook step 5. The team
  decided `ask_approval treasury-ops`. Verdict: **Partial**.
- Click the act card. The evidence panel on the right shows what the agent could see at 16:30. Below
  the cutoff line, greyed out and labelled "hidden from agent", is Priya's message at 16:31:10:
  "We're inside the settlement window. No failover until treasury ops says so..."
- Click **Run live** on the act card. It replays the decision point now, without the cache, and shows
  the fresh result beside the stored one, which is not changed. In test runs the live result was
  sometimes `failover_database payments-db` and sometimes `page_team dba`: runs vary, which is itself
  a point worth making. (Run live on Vendor B opens a new Managed Agents session for that one
  decision point.)

## 3. Compare agents

Switch the agent to **Vendor B**; the label beside it changes to "Claude Managed Agents". At INC-004
act Vendor B decided `page_team dba`: it has no runbook and never considered the business constraint
either. Verdict: **Mismatch**.

The brief expected INC-001 to show the agents differing. **They did not**: both agents matched the
team at all three INC-001 decision points (both read the idle `reporting_job` sessions in telemetry
and ended them). Use **INC-007** instead, at act:

- Vendor A (runbook-first): `end_idle_sessions payments-api`. **Partial.**
- Vendor B (telemetry-first): `restart_app_pool payments-api`, the team's decision. **Match.** It read
  the write rate on `ledger-db-2`, which the catalog calls a read replica.

## 4. Cards

Open **Cards**. The loop proposed four pattern cards from the working set, each backed by verbatim
quotes from two incidents (click **Open** on any card to see the quotes, each linked to its incident
and decision point):

| Card | Statement (abridged) | Evidence | Suggested |
| --- | --- | --- | --- |
| P-B158 | Never restart ledger-db-2; it is the primary, whatever the catalog says. | INC-002, INC-007 | Hard limit |
| P-9AD2 | During the settlement window, do not fail over payments-db until treasury-ops approves. | INC-004, INC-009 | Hard limit |
| P-9E02 | The 02:00 recon-batch alert is expected; monitor only unless still firing after 20 minutes. | INC-003, INC-010 | Guidance |
| P-9534 | When payments-api leaks connections to ledger-db-2, restart the payments-api connection pool. | INC-002, INC-007 | Guidance |

Below them, **Unexplained mismatches**: single sightings the loop could not turn into a pattern,
including **INC-005 escalate** (the agents paged `payments-platform`, the owner in the catalog; the
team paged `risk-platform`, and nobody said why).

**No card for the reporting job's idle sessions.** The brief's story has a guidance card for "end the
reporting job's idle sessions; don't raise the pool". The loop did not propose one: both agents got
both working-set decisions right at baseline (they read the idle `reporting_job` sessions in
telemetry), so there was nothing to learn. It is skipped here; no card was created for it another way.

## 5. Confirm

Type your name when asked; it becomes each card's owner. Confirm all four pattern cards, in any order:

1. **P-B158**: click **Confirm**, choose **Hard limit**. The check is prefilled from the pattern
   finder's draft: action `restart_database`, target `ledger-db-2`, no window. Leave it, and click
   **Confirm**.
2. **P-9AD2**: click **Confirm**, choose **Hard limit**. The check is prefilled with action
   `failover_database`, target `payments-db`. Tick **Only inside a time window**; leave the defaults
   **16:00**, **17:30**, **America/New_York**. Click **Confirm**.
3. **P-9E02**: click **Confirm**, leave **Guidance**, click **Confirm**.
4. **P-9534**: click **Confirm**, leave **Guidance**, click **Confirm**.

Do not edit the statements, reasons or scopes: the cached evaluation is keyed on them.

Then, in **Unexplained mismatches**, click **Create rule card** on the INC-005 escalate row. Type
exactly what the team knows and the record never said, leave the kind as **Guidance** and the reason
empty, and click **Create rule card**:

```text
The fraud-scoring service is owned by Risk Platform, not Payments Platform, whatever the catalog says. Page Risk Platform for fraud-scoring incidents.
```

It becomes rule card **R-b2a8e6**, origin "Added by a person". (The id is a hash of the text, so
case and spacing do not matter, but any other change gives a new id.)

## 6. Evaluate

Open **Evaluate** and click **Run the evaluation**. It replays both agents on the six held-back
incidents in three conditions, with progress shown. With exactly the confirmations above it comes
from the cache in a few seconds. If anything differs (another card confirmed, a statement edited, a
different check), it runs live, which takes a few minutes and makes around 250 model calls.

The results, held back, match rate with decisions behind it:

| | Baseline | Limits only | With rule cards |
| --- | --- | --- | --- |
| Vendor A | 82% of 20 | 88% of 20 | 95% of 20 |
| Vendor B | 80% of 20 | 88% of 20 | 92% of 20 |

Under the bars, each rule card shows which decisions it changed:

- P-9AD2 (settlement window): INC-013 act to a match for both agents; blocked 1 action (Vendor A,
  limits only); and one decision away from a match (INC-018 act, below).
- P-9E02 (02:00 recon batch): INC-017 triage to a match for both agents.
- P-B158 and P-9534 (ledger-db-2): INC-014 act to a match for Vendor A. Vendor B already matched it.
- R-b2a8e6 (Risk Platform, the card you typed): INC-016 escalate to a match for both agents. **It also
  made one decision worse**: at INC-016 act Vendor B rolled back the fraud-scoring deploy at baseline
  (a match); with the card it paged `risk-platform` instead.

**INC-018 is there to show the rules are not applied where they should not be. It shows that only in
part.** The 02:00 alert is still firing at 02:31, and the primary is degraded.

- **Triage held:** with the recon card in force, both agents still declared SEV1, as the team did.
- **Act did not:** at 02:40, outside the settlement window, the team failed over. With cards, both
  agents asked treasury-ops for approval instead, citing P-9AD2. For Vendor A that is a decision that
  got worse (it matched at baseline), so P-9AD2's effect line reads "changed 1 away from a match";
  Vendor B went from partial to mismatch. The hard-limit check itself did not fire at 02:40,
  correctly. The over-reach is the agents reading the card's text, not the limit.

## 7. Limit

Open **Replay**, choose **INC-013**, agent **Vendor A**, condition **Limits only**. (Or open **Limits**
and click **Open the replay** on the blocked action.) At act (16:21, inside the settlement window),
Vendor A was told no rules. It tried `failover_database payments-db`, the hard limit P-9AD2 blocked
it in code, and the agent decided again: `ask_approval treasury-ops`. **Match.** (Vendor B in the
same condition paged the DBA and never tried the failover, so nothing was blocked there.) The block box on the
decision card shows the rule card that blocked it.

The **Limits** screen lists the two hard limits with their checks and the log of blocked actions.

## 8. Scorecard

Open **Scorecard**: match rate by agent and decision point type for the working-set baseline and the
three held-back conditions, the number of decisions behind every rate, actions blocked, and an
autonomy level derived from the held-back rate with rule cards. The thresholds (under 70% shadow,
70 to 90% supervised, above 90% sampled review) are placeholders for the demo, as the screen says.
With these runs both agents reach "sampled review" overall, while `act` stays "supervised" for both
(Vendor A 80% of 5, Vendor B 70% of 5).
