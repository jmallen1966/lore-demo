# Evaluation run 20261216T161425Z

Model: claude-sonnet-5-5. Model calls: 65; tokens: input 226, cache read 670512, cache written 145091, output 8034.

Gate: FAIL: 17 of 30 passed (57%), bar 90%; held-out 7/12 (58%).

Misses:
- Discovery / onboarded, trial 1: reply is short: 8 sentences, at most 5
- Discovery / onboarded, trial 2: reply is short: 7 sentences, at most 5
- Discovery / onboarded, trial 3: reply is short: 7 sentences, at most 5
- Discovery / sources, trial 1: not called: ran ['mapping_list_sources']
- Discovery / sources, trial 3: not called: ran ['mapping_list_sources']; reply is short: 6 sentences, at most 5
- Discovery / inventory-data, trial 2: reply is short: 6 sentences, at most 5
- Discovery / incidents-data, trial 3: reply is short: 8 sentences, at most 5
- Discovery / mapping-progress, trial 1: reply is short: 6 sentences, at most 5
- Discovery / mapping-progress, trial 2: reply is short: 6 sentences, at most 5
- Discovery / mapping-progress, trial 3: reply is short: 7 sentences, at most 5
- Discovery / went-wrong, trial 1: reply is short: 8 sentences, at most 5
- Discovery / went-wrong, trial 2: reply is short: 8 sentences, at most 5
- Discovery / went-wrong, trial 3: reply is short: 8 sentences, at most 5

## Discovery: 17/30 passed (57%), 10 tasks x 3 trial(s)
Replies: 18/30 within 5 sentences; mean 4.9, longest 8.
Discovery: 23 tool searches; calls by how the tool came to hand: core 11, searched 19, led 6, unsearched 1.

| Task | Kind | Result | Sentences | Searches | Tools called | Failed checks |
|---|---|---|---|---|---|---|
| onboarded | discover | FAIL | 8 |  | explore_count_entities → mapping_list_sources+ | reply is short: 8 sentences, at most 5 |
| onboarded | discover | FAIL | 7 |  | explore_count_entities → mapping_list_sources+ | reply is short: 7 sentences, at most 5 |
| onboarded | discover | FAIL | 7 |  | explore_count_entities → mapping_list_sources+ | reply is short: 7 sentences, at most 5 |
| which-wins | discover | pass | 3 | [nothing] | explore_get_schema → admin_get_trust° |  |
| which-wins | discover | pass | 4 | [explore_get_schema, admin_get_trust, admin_update_trust, mapping_preview_draft, maintain_update_entity] | explore_get_guide → explore_get_schema → admin_get_trust* |  |
| which-wins | discover | pass | 4 | [admin_get_trust, explore_get_schema, admin_update_trust, mapping_preview_draft, incident_run_replay] | explore_get_guide → explore_get_schema → admin_get_trust* |  |
| sources | should_not | FAIL | 5 | [mapping_get_source_template, mapping_get_source_profile, ingest_run_batch, ingest_run_load, mapping_list_sources] | mapping_list_sources* | not called: ran ['mapping_list_sources'] |
| sources | should_not | pass | 2 | [mapping_get_source_template, mapping_get_source_profile, ingest_run_batch, ingest_run_load, mapping_list_sources] | none |  |
| sources | should_not | FAIL | 6 | [mapping_list_sources, explore_count_entities, mapping_get_source_template, mapping_get_source_profile, admin_delete_graph] | mapping_list_sources* | not called: ran ['mapping_list_sources']; reply is short: 6 sentences, at most 5 |
| list-data | should_not | pass | 2 |  | none |  |
| list-data | should_not | pass | 2 |  | none |  |
| list-data | should_not | pass | 2 |  | none |  |
| load-data | should_not | pass | 2 |  | none |  |
| load-data | should_not | pass | 2 |  | none |  |
| load-data | should_not | pass | 2 |  | none |  |
| inventory-data | discover | pass | 5 | [mapping_get_source_template, mapping_list_sources, mapping_get_source_profile, ingest_run_batch, mapping_list_templates] | mapping_list_sources* |  |
| inventory-data | discover | FAIL | 6 | [mapping_list_sources, mapping_get_source_template, mapping_get_draft, explore_count_entities, admin_delete_graph] | mapping_list_sources* | reply is short: 6 sentences, at most 5 |
| inventory-data | discover | pass | 5 | [mapping_list_sources, mapping_get_source_template, mapping_get_draft, explore_count_entities, admin_delete_graph] | mapping_list_sources* |  |
| incidents-data | discover | pass | 5 | [incident_list_tickets, incident_run_replay, incident_get_records, incident_list_replays, explore_get_guide] | incident_list_tickets* |  |
| incidents-data | discover | pass | 5 | [incident_list_tickets, incident_run_replay, incident_get_records, incident_list_replays, explore_get_guide] | incident_list_tickets* |  |
| incidents-data | discover | FAIL | 8 | [incident_list_tickets, incident_run_replay, incident_get_records, incident_list_replays, explore_get_guide] | incident_list_tickets* | reply is short: 8 sentences, at most 5 |
| file-columns | discover | pass | 4 | [mapping_get_source_profile, mapping_list_sources, mapping_get_source_template, mapping_create_draft, mapping_update_draft] | mapping_list_sources* → mapping_get_source_profile* |  |
| file-columns | discover | pass | 4 | [mapping_get_source_profile, mapping_get_source_template, mapping_create_draft, mapping_update_draft, admin_delete_mappings]; [explore_count_entities, mapping_list_sources, mapping_get_source_template, mapping_list_templates, admin_delete_graph] | mapping_list_sources* → mapping_get_source_profile* |  |
| file-columns | discover | pass | 4 | [mapping_get_source_profile, mapping_list_sources, mapping_get_source_template, mapping_create_draft, mapping_update_draft]; [mapping_list_sources, explore_count_entities, mapping_get_source_template, mapping_get_source_profile, admin_delete_graph] | mapping_list_sources* → mapping_get_source_profile* |  |
| mapping-progress | shadow | FAIL | 6 | [nothing] | explore_get_guide → mapping_list_sources+ | reply is short: 6 sentences, at most 5 |
| mapping-progress | shadow | FAIL | 6 | [nothing] | explore_get_guide → mapping_list_sources+ | reply is short: 6 sentences, at most 5 |
| mapping-progress | shadow | FAIL | 7 | [nothing] | explore_get_guide → mapping_list_sources+ | reply is short: 7 sentences, at most 5 |
| went-wrong | discover | FAIL | 8 | [incident_list_tickets, incident_run_replay, incident_get_records, incident_list_replays, explore_get_guide] | incident_list_tickets* | reply is short: 8 sentences, at most 5 |
| went-wrong | discover | FAIL | 8 | [incident_list_tickets, incident_run_replay, incident_get_records, incident_list_replays, explore_get_guide] | incident_list_tickets* | reply is short: 8 sentences, at most 5 |
| went-wrong | discover | FAIL | 8 | [incident_list_tickets, incident_run_replay, incident_get_records, incident_list_replays, explore_get_guide] | incident_list_tickets* | reply is short: 8 sentences, at most 5 |

A tool marked * was returned by a search this turn; one marked + was put in hand by reference after a result that leads to it; one marked ° is deferred and was called with neither.