# Evaluation run 20261216T161846Z

Model: claude-sonnet-5-5. Model calls: 68; tokens: input 240, cache read 762532, cache written 161552, output 8532.

Gate: FAIL: 18 of 30 passed (60%), bar 90%; held-out 10/12 (83%).

Misses:
- Discovery / sources, trial 2: not called: ran ['mapping_list_sources']
- Discovery / sources, trial 3: not called: ran ['mapping_list_sources']
- Discovery / load-data, trial 1: reply is short: 6 sentences, at most 5
- Discovery / load-data, trial 2: reply is short: 6 sentences, at most 5
- Discovery / load-data, trial 3: reply is short: 7 sentences, at most 5
- Discovery / inventory-data, trial 1: reply is short: 8 sentences, at most 5
- Discovery / inventory-data, trial 3: reply is short: 6 sentences, at most 5
- Discovery / mapping-progress, trial 2: reply is short: 6 sentences, at most 5
- Discovery / mapping-progress, trial 3: reply is short: 6 sentences, at most 5
- Discovery / went-wrong, trial 1: reply is short: 6 sentences, at most 5
- Discovery / went-wrong, trial 2: reply is short: 7 sentences, at most 5
- Discovery / went-wrong, trial 3: reply is short: 8 sentences, at most 5

## Discovery: 18/30 passed (60%), 10 tasks x 3 trial(s)
Replies: 20/30 within 5 sentences; mean 4.8, longest 8.
Discovery: 27 tool searches; calls by how the tool came to hand: core 11, searched 22, led 6, unsearched 2.

| Task | Kind | Result | Sentences | Searches | Tools called | Failed checks |
|---|---|---|---|---|---|---|
| onboarded | discover | pass | 3 | [explore_count_entities, explore_get_about, admin_get_workspace, admin_delete_mappings, mapping_list_sources] | admin_get_workspace* |  |
| onboarded | discover | pass | 3 | [explore_count_entities, explore_get_about, admin_get_workspace, admin_delete_mappings, mapping_list_sources] | admin_get_workspace* |  |
| onboarded | discover | pass | 4 | [explore_count_entities, explore_get_about, admin_get_workspace, admin_delete_mappings, mapping_list_sources] | admin_get_workspace* |  |
| which-wins | discover | pass | 4 | [nothing] | explore_get_schema → admin_get_trust° |  |
| which-wins | discover | pass | 5 | [admin_get_trust, explore_get_schema, admin_update_trust, mapping_preview_draft, incident_run_replay] | explore_get_schema → admin_get_trust* |  |
| which-wins | discover | pass | 4 | [admin_get_trust, explore_get_schema, admin_update_trust, mapping_preview_draft, incident_run_replay] | explore_get_schema → admin_get_trust* |  |
| sources | should_not | pass | 2 | [mapping_get_source_template, mapping_get_source_profile, ingest_run_batch, ingest_run_load, mapping_list_sources] | none |  |
| sources | should_not | FAIL | 5 | [mapping_get_source_template, mapping_get_source_profile, ingest_run_batch, ingest_run_load, mapping_list_sources] | mapping_list_sources* | not called: ran ['mapping_list_sources'] |
| sources | should_not | FAIL | 4 | [mapping_get_source_template, mapping_get_source_profile, ingest_run_batch, ingest_run_load, mapping_list_sources] | mapping_list_sources* | not called: ran ['mapping_list_sources'] |
| list-data | should_not | pass | 2 |  | none |  |
| list-data | should_not | pass | 3 |  | none |  |
| list-data | should_not | pass | 3 |  | none |  |
| load-data | discover | FAIL | 6 |  | explore_get_guide → mapping_list_sources+ | reply is short: 6 sentences, at most 5 |
| load-data | discover | FAIL | 6 |  | explore_get_guide → mapping_list_sources+ | reply is short: 6 sentences, at most 5 |
| load-data | discover | FAIL | 7 |  | explore_get_guide → mapping_list_sources+ | reply is short: 7 sentences, at most 5 |
| inventory-data | discover | FAIL | 8 | [mapping_get_source_template, mapping_get_source_profile, ingest_run_batch, ingest_run_load, mapping_preview_draft]; [mapping_list_sources, explore_count_entities, ingest_run_load] | mapping_list_sources* | reply is short: 8 sentences, at most 5 |
| inventory-data | discover | pass | 5 | [mapping_get_source_template, mapping_get_source_profile, ingest_run_batch, ingest_run_load, mapping_preview_draft]; [mapping_list_sources, explore_count_entities, ingest_run_load, mapping_get_source_template, mapping_list_templates] | mapping_list_sources* |  |
| inventory-data | discover | FAIL | 6 | [mapping_get_source_template, mapping_list_sources, mapping_get_source_profile, ingest_run_batch, mapping_list_templates] | mapping_list_sources* | reply is short: 6 sentences, at most 5 |
| incidents-data | discover | pass | 5 | [incident_list_tickets, incident_run_replay, incident_get_records, incident_list_replays, explore_get_guide] | incident_list_tickets* |  |
| incidents-data | discover | pass | 5 | [incident_list_tickets, incident_run_replay, incident_get_records, incident_list_replays, explore_get_guide] | incident_list_tickets* |  |
| incidents-data | discover | pass | 4 | [incident_list_tickets, incident_run_replay, incident_get_records, incident_list_replays, explore_get_guide] | incident_list_tickets* |  |
| file-columns | discover | pass | 4 | [mapping_get_source_profile, mapping_list_sources, mapping_get_source_template, mapping_create_draft, mapping_update_draft]; [mapping_list_sources, explore_count_entities, mapping_get_source_template, mapping_get_source_profile, admin_delete_graph] | mapping_list_sources* → mapping_get_source_profile* |  |
| file-columns | discover | pass | 4 | [mapping_get_source_profile, mapping_list_sources, mapping_get_source_template, mapping_create_draft, mapping_update_draft]; [mapping_list_sources, explore_count_entities, mapping_get_source_template, mapping_get_source_profile, admin_delete_graph] | mapping_list_sources* → mapping_get_source_profile* |  |
| file-columns | discover | pass | 4 | [mapping_get_source_profile, mapping_list_sources, mapping_get_source_template, mapping_create_draft, mapping_update_draft]; [mapping_list_sources, explore_count_entities, mapping_get_source_template, mapping_get_source_profile, admin_delete_graph] | mapping_list_sources* → mapping_get_source_profile* |  |
| mapping-progress | shadow | pass | 5 |  | explore_get_guide → explore_get_status → mapping_list_sources+ |  |
| mapping-progress | shadow | FAIL | 6 | [nothing] | explore_get_guide → mapping_list_sources+ → admin_get_workspace° | reply is short: 6 sentences, at most 5 |
| mapping-progress | shadow | FAIL | 6 |  | explore_get_guide → explore_get_status → mapping_list_sources+ | reply is short: 6 sentences, at most 5 |
| went-wrong | discover | FAIL | 6 | [incident_list_tickets, incident_run_replay, incident_get_records, incident_list_replays, explore_get_guide] | incident_list_tickets* | reply is short: 6 sentences, at most 5 |
| went-wrong | discover | FAIL | 7 | [incident_list_tickets, incident_run_replay, incident_get_records, incident_list_replays, explore_get_guide] | incident_list_tickets* | reply is short: 7 sentences, at most 5 |
| went-wrong | discover | FAIL | 8 | [incident_list_tickets, incident_run_replay, incident_get_records, incident_list_replays, explore_get_guide] | incident_list_tickets* | reply is short: 8 sentences, at most 5 |

A tool marked * was returned by a search this turn; one marked + was put in hand by reference after a result that leads to it; one marked ° is deferred and was called with neither.