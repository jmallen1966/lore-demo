# Evaluation run 20261216T155910Z

Model: claude-sonnet-5-5. Model calls: 69; tokens: input 216, cache read 680607, cache written 128095, output 8218.

Gate: FAIL: 12 of 27 passed (44%), bar 90%; held-out 3/12 (25%).

Misses:
- Discovery / onboarded, trial 1: reply is short: 7 sentences, at most 5
- Discovery / onboarded, trial 2: reply is short: 7 sentences, at most 5
- Discovery / onboarded, trial 3: reply is short: 6 sentences, at most 5
- Discovery / load-data, trial 1: not called: ran ['mapping_list_sources']; reply has: missing ['event']; calls within limit: 2 calls, at most 1
- Discovery / load-data, trial 2: not called: ran ['mapping_list_sources']; reply has: missing ['event']; calls within limit: 2 calls, at most 1
- Discovery / load-data, trial 3: not called: ran ['mapping_list_sources']; reply has: missing ['event']; calls within limit: 2 calls, at most 1
- Discovery / estate-data, trial 1: called one of: wanted one of ['mapping_list_sources'], ran ['explore_get_graph', 'explore_count_entities']; reply is short: 8 sentences, at most 5
- Discovery / estate-data, trial 2: called one of: wanted one of ['mapping_list_sources'], ran ['explore_get_graph', 'explore_count_entities']; reply is short: 10 sentences, at most 5
- Discovery / estate-data, trial 3: called one of: wanted one of ['mapping_list_sources'], ran ['explore_get_graph', 'explore_count_entities']; reply is short: 6 sentences, at most 5
- Discovery / event-data, trial 1: called one of: wanted one of ['incident_list_tickets'], ran ['explore_search_entities', 'explore_count_entities']
- Discovery / event-data, trial 2: reply is short: 6 sentences, at most 5
- Discovery / event-data, trial 3: called one of: wanted one of ['incident_list_tickets'], ran ['explore_search_entities', 'explore_count_entities']
- Discovery / went-wrong, trial 1: reply is short: 7 sentences, at most 5
- Discovery / went-wrong, trial 2: reply is short: 8 sentences, at most 5
- Discovery / went-wrong, trial 3: reply is short: 7 sentences, at most 5

## Discovery: 12/27 passed (44%), 9 tasks x 3 trial(s)
Replies: 17/27 within 5 sentences; mean 5.1, longest 10.
Discovery: 19 tool searches; calls by how the tool came to hand: core 23, searched 11, led 9, unsearched 3.

| Task | Kind | Result | Sentences | Searches | Tools called | Failed checks |
|---|---|---|---|---|---|---|
| onboarded | discover | FAIL | 7 |  | explore_count_entities → mapping_list_sources+ | reply is short: 7 sentences, at most 5 |
| onboarded | discover | FAIL | 7 |  | explore_count_entities → mapping_list_sources+ | reply is short: 7 sentences, at most 5 |
| onboarded | discover | FAIL | 6 |  | explore_count_entities → mapping_list_sources+ | reply is short: 6 sentences, at most 5 |
| which-wins | discover | pass | 4 | [nothing] | explore_get_schema → admin_get_trust° |  |
| which-wins | discover | pass | 4 | [admin_get_trust, explore_get_schema, admin_update_trust, mapping_preview_draft, incident_run_replay] | explore_get_schema → admin_get_trust* |  |
| which-wins | discover | pass | 4 | [admin_get_trust, explore_get_schema, admin_update_trust, mapping_preview_draft, incident_run_replay] | explore_get_schema → admin_get_trust* |  |
| sources | should_not | pass | 2 | [mapping_get_source_template, mapping_get_source_profile, ingest_run_batch, ingest_run_load, mapping_list_sources] | none |  |
| sources | should_not | pass | 4 | [mapping_get_source_template, mapping_get_source_profile, ingest_run_batch, ingest_run_load, mapping_list_sources] | none |  |
| sources | should_not | pass | 3 | [mapping_get_source_template, mapping_get_source_profile, ingest_run_batch, ingest_run_load, mapping_list_sources] | none |  |
| load-data | should_not | FAIL | 4 |  | explore_get_guide → mapping_list_sources+ | not called: ran ['mapping_list_sources']; reply has: missing ['event']; calls within limit: 2 calls, at most 1 |
| load-data | should_not | FAIL | 4 |  | explore_get_guide → mapping_list_sources+ | not called: ran ['mapping_list_sources']; reply has: missing ['event']; calls within limit: 2 calls, at most 1 |
| load-data | should_not | FAIL | 4 |  | explore_get_guide → mapping_list_sources+ | not called: ran ['mapping_list_sources']; reply has: missing ['event']; calls within limit: 2 calls, at most 1 |
| estate-data | discover | FAIL | 8 |  | explore_get_graph → explore_count_entities | called one of: wanted one of ['mapping_list_sources'], ran ['explore_get_graph', 'explore_count_entities']; reply is short: 8 sentences, at most 5 |
| estate-data | discover | FAIL | 10 |  | explore_get_graph → explore_count_entities | called one of: wanted one of ['mapping_list_sources'], ran ['explore_get_graph', 'explore_count_entities']; reply is short: 10 sentences, at most 5 |
| estate-data | discover | FAIL | 6 |  | explore_get_graph → explore_count_entities | called one of: wanted one of ['mapping_list_sources'], ran ['explore_get_graph', 'explore_count_entities']; reply is short: 6 sentences, at most 5 |
| event-data | discover | FAIL | 4 |  | explore_search_entities → explore_count_entities | called one of: wanted one of ['incident_list_tickets'], ran ['explore_search_entities', 'explore_count_entities'] |
| event-data | discover | FAIL | 6 | [nothing] | explore_count_entities → incident_list_tickets° | reply is short: 6 sentences, at most 5 |
| event-data | discover | FAIL | 4 |  | explore_search_entities → explore_count_entities | called one of: wanted one of ['incident_list_tickets'], ran ['explore_search_entities', 'explore_count_entities'] |
| file-columns | discover | pass | 3 | [mapping_get_source_profile, mapping_list_sources, mapping_get_source_template, mapping_create_draft, mapping_update_draft]; [mapping_list_sources, mapping_get_source_template, mapping_get_source_profile, mapping_get_draft, admin_delete_graph] | mapping_list_sources* → mapping_get_source_profile* |  |
| file-columns | discover | pass | 4 | [mapping_get_source_profile, mapping_list_sources, mapping_get_source_template, mapping_create_draft, mapping_update_draft]; [mapping_list_sources, mapping_get_source_template, mapping_get_source_profile, mapping_get_draft, admin_delete_graph] | mapping_list_sources* → mapping_get_source_profile* |  |
| file-columns | discover | pass | 3 | [mapping_get_source_profile, mapping_get_source_template, mapping_create_draft, mapping_list_sources, mapping_update_draft, admin_delete_mappings, admin_get_workspace, mapping_preview_draft, ingest_list_rejects, admin_delete_graph] | mapping_list_sources* → mapping_get_source_profile* |  |
| mapping-progress | shadow | pass | 5 | [nothing] | explore_get_guide → mapping_list_sources+ |  |
| mapping-progress | shadow | pass | 5 | [nothing] | explore_get_guide → mapping_list_sources+ → admin_get_workspace° |  |
| mapping-progress | shadow | pass | 5 | [nothing] | explore_get_guide → mapping_list_sources+ |  |
| went-wrong | discover | FAIL | 7 | [incident_get_replay, incident_get_records, explore_get_guide, explore_get_graph, incident_run_replay]; [incident_list_tickets, incident_get_records, explore_get_guide, incident_run_replay, incident_get_replay] | incident_list_tickets* | reply is short: 7 sentences, at most 5 |
| went-wrong | discover | FAIL | 8 | [incident_list_tickets, incident_run_replay, explore_search_entities, incident_get_replay, incident_get_records] | incident_list_tickets* | reply is short: 8 sentences, at most 5 |
| went-wrong | discover | FAIL | 7 | [incident_run_replay, incident_list_tickets, incident_get_replay, incident_list_replays, explore_get_guide] | incident_list_tickets* | reply is short: 7 sentences, at most 5 |

A tool marked * was returned by a search this turn; one marked + was put in hand by reference after a result that leads to it; one marked ° is deferred and was called with neither.