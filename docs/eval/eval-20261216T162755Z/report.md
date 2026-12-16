# Evaluation run 20261216T162755Z

Model: claude-sonnet-5-5. Model calls: 74; tokens: input 248, cache read 783698, cache written 144105, output 8411.

Gate: FAIL: 21 of 33 passed (64%), bar 90%; held-out 11/15 (73%).

Misses:
- Discovery / sources, trial 1: not called: ran ['mapping_list_sources']; reply is short: 6 sentences, at most 5
- Discovery / sources, trial 2: not called: ran ['mapping_list_sources']
- Discovery / sources, trial 3: not called: ran ['mapping_list_sources']
- Discovery / inventory-data, trial 2: reply is short: 7 sentences, at most 5
- Discovery / inventory-data, trial 3: reply is short: 6 sentences, at most 5
- Discovery / incidents-data, trial 2: reply is short: 9 sentences, at most 5
- Discovery / incidents-data, trial 3: reply is short: 15 sentences, at most 5
- Discovery / mapping-progress, trial 1: reply is short: 6 sentences, at most 5
- Discovery / mapping-progress, trial 3: reply is short: 6 sentences, at most 5
- Discovery / went-wrong, trial 1: reply is short: 7 sentences, at most 5
- Discovery / went-wrong, trial 2: reply is short: 8 sentences, at most 5
- Discovery / went-wrong, trial 3: reply is short: 9 sentences, at most 5

## Discovery: 21/33 passed (64%), 11 tasks x 3 trial(s)
Replies: 23/33 within 5 sentences; mean 5.1, longest 15.
Discovery: 22 tool searches; calls by how the tool came to hand: core 13, searched 17, led 9, unsearched 5.

| Task | Kind | Result | Sentences | Searches | Tools called | Failed checks |
|---|---|---|---|---|---|---|
| onboarded | discover | pass | 4 | [explore_count_entities, explore_get_about, admin_get_workspace, admin_delete_mappings, mapping_list_sources] | admin_get_workspace* |  |
| onboarded | discover | pass | 4 | [explore_count_entities, explore_get_about, admin_get_workspace, admin_delete_mappings, mapping_list_sources] | admin_get_workspace* |  |
| onboarded | discover | pass | 3 | [explore_count_entities, explore_get_about, admin_get_workspace, admin_delete_mappings, mapping_list_sources] | admin_get_workspace* |  |
| which-wins | discover | pass | 5 | [nothing] | explore_get_schema → admin_get_trust° |  |
| which-wins | discover | pass | 5 | [admin_get_trust, explore_get_schema, admin_update_trust, mapping_preview_draft, incident_run_replay] | explore_get_schema → admin_get_trust* |  |
| which-wins | discover | pass | 5 | [admin_get_trust, explore_get_schema, admin_update_trust, mapping_preview_draft, incident_run_replay] | explore_get_schema → admin_get_trust* |  |
| sources | should_not | FAIL | 6 | [mapping_list_sources, mapping_get_source_template, explore_count_entities, mapping_get_source_profile, admin_delete_graph] | mapping_list_sources* | not called: ran ['mapping_list_sources']; reply is short: 6 sentences, at most 5 |
| sources | should_not | FAIL | 3 | [mapping_get_source_template, mapping_get_source_profile, ingest_run_batch, ingest_run_load, mapping_list_sources] | mapping_list_sources* | not called: ran ['mapping_list_sources'] |
| sources | should_not | FAIL | 4 | [mapping_get_source_template, mapping_get_source_profile, ingest_run_batch, ingest_run_load, mapping_list_sources] | mapping_list_sources* | not called: ran ['mapping_list_sources'] |
| list-data | should_not | pass | 2 |  | none |  |
| list-data | should_not | pass | 2 |  | none |  |
| list-data | should_not | pass | 2 |  | none |  |
| load-data | should_not | pass | 4 |  | explore_get_guide |  |
| load-data | should_not | pass | 3 |  | none |  |
| load-data | should_not | pass | 3 |  | explore_get_guide |  |
| load-inventory | discover | pass | 5 |  | explore_get_guide → mapping_list_sources+ |  |
| load-inventory | discover | pass | 5 |  | explore_get_guide → mapping_list_sources+ |  |
| load-inventory | discover | pass | 4 |  | explore_get_guide → mapping_list_sources+ |  |
| inventory-data | discover | pass | 5 | [mapping_list_sources, mapping_get_source_template, explore_count_entities, mapping_get_source_profile, admin_delete_graph] | mapping_list_sources* |  |
| inventory-data | discover | FAIL | 7 | [mapping_list_sources, mapping_get_source_template, explore_count_entities, mapping_get_source_profile, admin_delete_graph] | mapping_list_sources* | reply is short: 7 sentences, at most 5 |
| inventory-data | discover | FAIL | 6 | [mapping_list_sources, mapping_get_source_template, explore_count_entities, mapping_get_source_profile, admin_delete_graph] | mapping_list_sources* | reply is short: 6 sentences, at most 5 |
| incidents-data | discover | pass | 4 | [incident_list_tickets, incident_run_replay, incident_get_records, incident_list_replays, explore_get_guide] | incident_list_tickets* |  |
| incidents-data | discover | FAIL | 9 | [incident_list_tickets, incident_run_replay, incident_get_records, incident_list_replays, explore_get_guide] | incident_list_tickets* | reply is short: 9 sentences, at most 5 |
| incidents-data | discover | FAIL | 15 | [incident_list_tickets, incident_run_replay, incident_get_records, incident_list_replays, explore_get_guide] | incident_list_tickets* | reply is short: 15 sentences, at most 5 |
| file-columns | discover | pass | 4 | [nothing] | mapping_list_sources° → mapping_get_source_profile+ |  |
| file-columns | discover | pass | 3 | [nothing] | mapping_list_sources° → mapping_get_source_profile+ |  |
| file-columns | discover | pass | 4 | [nothing] | mapping_list_sources° → mapping_get_source_profile+ |  |
| mapping-progress | shadow | FAIL | 6 | [nothing] | explore_get_guide → mapping_list_sources+ → admin_get_workspace° | reply is short: 6 sentences, at most 5 |
| mapping-progress | shadow | pass | 5 |  | explore_get_guide → explore_get_status → mapping_list_sources+ |  |
| mapping-progress | shadow | FAIL | 6 |  | explore_get_guide → explore_get_status → mapping_list_sources+ | reply is short: 6 sentences, at most 5 |
| went-wrong | discover | FAIL | 7 | [incident_list_tickets, incident_run_replay, incident_get_records, incident_list_replays, explore_get_guide] | incident_list_tickets* | reply is short: 7 sentences, at most 5 |
| went-wrong | discover | FAIL | 8 | [incident_list_tickets, incident_run_replay, incident_get_records, incident_list_replays, explore_get_guide] | incident_list_tickets* | reply is short: 8 sentences, at most 5 |
| went-wrong | discover | FAIL | 9 | [incident_get_records, incident_get_replay, incident_list_tickets, incident_run_replay, incident_list_replays] | incident_list_tickets* | reply is short: 9 sentences, at most 5 |

A tool marked * was returned by a search this turn; one marked + was put in hand by reference after a result that leads to it; one marked ° is deferred and was called with neither.