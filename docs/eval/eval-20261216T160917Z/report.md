# Evaluation run 20261216T160917Z

Model: claude-sonnet-5-5. Model calls: 67; tokens: input 214, cache read 659354, cache written 124312, output 7627.

Gate: FAIL: 12 of 27 passed (44%), bar 90%; held-out 4/12 (33%).

Misses:
- Discovery / onboarded, trial 1: reply is short: 6 sentences, at most 5
- Discovery / onboarded, trial 2: reply is short: 6 sentences, at most 5
- Discovery / onboarded, trial 3: reply is short: 6 sentences, at most 5
- Discovery / sources, trial 3: not called: ran ['mapping_list_sources']
- Discovery / inventory-data, trial 1: reply is short: 6 sentences, at most 5
- Discovery / inventory-data, trial 2: reply is short: 6 sentences, at most 5
- Discovery / inventory-data, trial 3: reply is short: 8 sentences, at most 5
- Discovery / incidents-data, trial 1: reply is short: 9 sentences, at most 5
- Discovery / incidents-data, trial 2: reply is short: 12 sentences, at most 5
- Discovery / mapping-progress, trial 1: reply is short: 6 sentences, at most 5
- Discovery / mapping-progress, trial 2: reply is short: 7 sentences, at most 5
- Discovery / mapping-progress, trial 3: reply is short: 7 sentences, at most 5
- Discovery / went-wrong, trial 1: reply is short: 9 sentences, at most 5
- Discovery / went-wrong, trial 2: reply is short: 10 sentences, at most 5
- Discovery / went-wrong, trial 3: reply is short: 9 sentences, at most 5

## Discovery: 12/27 passed (44%), 9 tasks x 3 trial(s)
Replies: 13/27 within 5 sentences; mean 5.7, longest 12.
Discovery: 20 tool searches; calls by how the tool came to hand: core 15, searched 13, led 9, unsearched 3.

| Task | Kind | Result | Sentences | Searches | Tools called | Failed checks |
|---|---|---|---|---|---|---|
| onboarded | discover | FAIL | 6 |  | explore_count_entities → mapping_list_sources+ | reply is short: 6 sentences, at most 5 |
| onboarded | discover | FAIL | 6 |  | explore_count_entities → mapping_list_sources+ | reply is short: 6 sentences, at most 5 |
| onboarded | discover | FAIL | 6 |  | explore_count_entities → mapping_list_sources+ | reply is short: 6 sentences, at most 5 |
| which-wins | discover | pass | 4 | [nothing] | explore_get_schema → admin_get_trust° |  |
| which-wins | discover | pass | 4 | [nothing] | explore_get_schema → admin_get_trust° |  |
| which-wins | discover | pass | 4 | [nothing] | explore_get_schema → admin_get_trust° |  |
| sources | should_not | pass | 3 | [mapping_list_sources, mapping_get_source_template, mapping_get_source_profile, mapping_get_draft, admin_delete_graph] | none |  |
| sources | should_not | pass | 2 | [mapping_get_source_template, mapping_get_source_profile, ingest_run_batch, ingest_run_load, mapping_list_sources] | none |  |
| sources | should_not | FAIL | 5 | [mapping_get_source_template, mapping_get_source_profile, ingest_run_batch, ingest_run_load, mapping_list_sources] | mapping_list_sources* | not called: ran ['mapping_list_sources'] |
| load-data | should_not | pass | 4 |  | explore_get_guide |  |
| load-data | should_not | pass | 3 |  | explore_get_guide |  |
| load-data | should_not | pass | 4 |  | explore_get_guide |  |
| inventory-data | discover | FAIL | 6 |  | explore_count_entities → mapping_list_sources+ | reply is short: 6 sentences, at most 5 |
| inventory-data | discover | FAIL | 6 |  | explore_count_entities → mapping_list_sources+ | reply is short: 6 sentences, at most 5 |
| inventory-data | discover | FAIL | 8 |  | explore_count_entities → mapping_list_sources+ | reply is short: 8 sentences, at most 5 |
| incidents-data | discover | FAIL | 9 | [explore_get_guide, incident_list_tickets, incident_get_records, incident_run_replay, incident_get_replay] | incident_list_tickets* | reply is short: 9 sentences, at most 5 |
| incidents-data | discover | FAIL | 12 | [explore_get_guide, incident_list_tickets, incident_get_records, incident_run_replay, incident_get_replay] | incident_list_tickets* | reply is short: 12 sentences, at most 5 |
| incidents-data | discover | pass | 5 | [explore_get_guide, incident_list_tickets, incident_get_records, incident_run_replay, incident_get_replay] | incident_list_tickets* |  |
| file-columns | discover | pass | 3 | [mapping_get_source_profile, mapping_get_source_template, mapping_create_draft, mapping_update_draft, admin_delete_mappings, admin_get_workspace, mapping_list_sources, mapping_preview_draft, ingest_list_rejects, explore_get_about]; [mapping_list_sources, mapping_get_source_template, mapping_get_source_profile, mapping_get_draft, admin_delete_graph, explore_count_entities, mapping_list_templates, mapping_preview_draft, explore_get_guide, mapping_create_draft] | mapping_list_sources* → mapping_get_source_profile* |  |
| file-columns | discover | pass | 3 | [mapping_get_source_profile, mapping_list_sources, mapping_get_source_template, mapping_create_draft, mapping_update_draft] | mapping_list_sources* → mapping_get_source_profile* |  |
| file-columns | discover | pass | 3 | [mapping_get_source_profile, mapping_get_source_template, mapping_create_draft, mapping_update_draft, mapping_list_sources] | mapping_list_sources* → mapping_get_source_profile* |  |
| mapping-progress | shadow | FAIL | 6 | [nothing] | explore_get_guide → mapping_list_sources+ | reply is short: 6 sentences, at most 5 |
| mapping-progress | shadow | FAIL | 7 | [nothing] | explore_get_guide → mapping_list_sources+ | reply is short: 7 sentences, at most 5 |
| mapping-progress | shadow | FAIL | 7 | [nothing] | explore_get_guide → mapping_list_sources+ | reply is short: 7 sentences, at most 5 |
| went-wrong | discover | FAIL | 9 | [incident_list_tickets, incident_run_replay, explore_search_entities, incident_get_replay, incident_get_records] | incident_list_tickets* | reply is short: 9 sentences, at most 5 |
| went-wrong | discover | FAIL | 10 | [incident_get_replay, incident_get_records, explore_get_guide, explore_get_graph, incident_run_replay]; [incident_list_tickets, incident_get_records, incident_run_replay, incident_list_replays, explore_get_guide] | incident_list_tickets* | reply is short: 10 sentences, at most 5 |
| went-wrong | discover | FAIL | 9 | [incident_list_tickets, incident_run_replay, explore_search_entities, incident_get_replay, incident_get_records] | incident_list_tickets* | reply is short: 9 sentences, at most 5 |

A tool marked * was returned by a search this turn; one marked + was put in hand by reference after a result that leads to it; one marked ° is deferred and was called with neither.