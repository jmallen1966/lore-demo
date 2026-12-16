# Evaluation run 20261216T160215Z

Model: claude-sonnet-5-5. Model calls: 70; tokens: input 214, cache read 645704, cache written 127445, output 7477.

Gate: FAIL: 12 of 27 passed (44%), bar 90%; held-out 5/12 (42%).

Misses:
- Discovery / onboarded, trial 1: reply is short: 7 sentences, at most 5
- Discovery / onboarded, trial 3: reply is short: 7 sentences, at most 5
- Discovery / sources, trial 1: not called: ran ['mapping_list_sources']
- Discovery / sources, trial 2: not called: ran ['mapping_list_sources']
- Discovery / sources, trial 3: not called: ran ['mapping_list_sources']
- Discovery / estate-data, trial 1: called one of: wanted one of ['mapping_list_sources'], ran ['explore_get_graph']
- Discovery / estate-data, trial 2: reply is short: 6 sentences, at most 5
- Discovery / estate-data, trial 3: called one of: wanted one of ['mapping_list_sources'], ran ['explore_get_graph']
- Discovery / event-data, trial 2: reply is short: 6 sentences, at most 5
- Discovery / event-data, trial 3: called one of: wanted one of ['incident_list_tickets'], ran ['explore_search_entities', 'explore_count_entities']
- Discovery / mapping-progress, trial 1: reply is short: 7 sentences, at most 5
- Discovery / mapping-progress, trial 3: reply is short: 8 sentences, at most 5
- Discovery / went-wrong, trial 1: reply is short: 8 sentences, at most 5
- Discovery / went-wrong, trial 2: reply is short: 8 sentences, at most 5
- Discovery / went-wrong, trial 3: reply is short: 8 sentences, at most 5

## Discovery: 12/27 passed (44%), 9 tasks x 3 trial(s)
Replies: 18/27 within 5 sentences; mean 5.1, longest 8.
Discovery: 18 tool searches; calls by how the tool came to hand: core 20, searched 13, led 7, unsearched 6.

| Task | Kind | Result | Sentences | Searches | Tools called | Failed checks |
|---|---|---|---|---|---|---|
| onboarded | discover | FAIL | 7 |  | explore_count_entities → mapping_list_sources+ | reply is short: 7 sentences, at most 5 |
| onboarded | discover | pass | 5 |  | explore_count_entities → mapping_list_sources+ |  |
| onboarded | discover | FAIL | 7 |  | explore_count_entities → mapping_list_sources+ | reply is short: 7 sentences, at most 5 |
| which-wins | discover | pass | 5 | [admin_get_trust, explore_get_schema, admin_update_trust, mapping_preview_draft, incident_run_replay] | explore_get_schema → admin_get_trust* |  |
| which-wins | discover | pass | 4 | [nothing] | explore_get_schema → admin_get_trust° |  |
| which-wins | discover | pass | 4 | [nothing] | explore_get_schema → admin_get_trust° |  |
| sources | should_not | FAIL | 5 | [mapping_get_source_template, mapping_get_source_profile, ingest_run_batch, ingest_run_load, mapping_list_sources] | mapping_list_sources* | not called: ran ['mapping_list_sources'] |
| sources | should_not | FAIL | 3 | [mapping_get_source_template, mapping_get_source_profile, ingest_run_batch, ingest_run_load, mapping_list_sources] | mapping_list_sources* | not called: ran ['mapping_list_sources'] |
| sources | should_not | FAIL | 5 | [mapping_get_source_template, mapping_get_source_profile, ingest_run_batch, ingest_run_load, mapping_list_sources] | mapping_list_sources* | not called: ran ['mapping_list_sources'] |
| load-data | should_not | pass | 4 |  | explore_get_guide |  |
| load-data | should_not | pass | 3 |  | explore_get_guide |  |
| load-data | should_not | pass | 5 |  | explore_get_guide |  |
| estate-data | discover | FAIL | 3 |  | explore_get_graph | called one of: wanted one of ['mapping_list_sources'], ran ['explore_get_graph'] |
| estate-data | discover | FAIL | 6 |  | explore_get_graph → explore_count_entities → mapping_list_sources+ | reply is short: 6 sentences, at most 5 |
| estate-data | discover | FAIL | 4 |  | explore_get_graph | called one of: wanted one of ['mapping_list_sources'], ran ['explore_get_graph'] |
| event-data | discover | pass | 5 | [nothing] | explore_count_entities → incident_list_tickets° |  |
| event-data | discover | FAIL | 6 | [nothing] | explore_count_entities → incident_list_tickets° | reply is short: 6 sentences, at most 5 |
| event-data | discover | FAIL | 4 |  | explore_search_entities → explore_count_entities | called one of: wanted one of ['incident_list_tickets'], ran ['explore_search_entities', 'explore_count_entities'] |
| file-columns | discover | pass | 3 | [mapping_get_source_profile, mapping_list_sources, mapping_get_source_template, mapping_create_draft, mapping_update_draft]; [mapping_list_sources, mapping_get_source_template, mapping_get_source_profile, mapping_get_draft, admin_delete_graph] | mapping_list_sources* → mapping_get_source_profile* |  |
| file-columns | discover | pass | 3 | [mapping_get_source_profile, mapping_list_sources, mapping_get_source_template, mapping_create_draft, mapping_update_draft] | mapping_list_sources* → mapping_get_source_profile* |  |
| file-columns | discover | pass | 4 | [mapping_get_source_profile, mapping_list_sources, mapping_get_source_template, mapping_create_draft, mapping_update_draft] | mapping_list_sources* → mapping_get_source_profile* |  |
| mapping-progress | shadow | FAIL | 7 | [nothing] | explore_get_guide → mapping_list_sources+ → admin_get_workspace° | reply is short: 7 sentences, at most 5 |
| mapping-progress | shadow | pass | 5 | [nothing] | explore_get_guide → mapping_list_sources+ |  |
| mapping-progress | shadow | FAIL | 8 | [nothing] | explore_get_guide → mapping_list_sources+ → admin_get_workspace° | reply is short: 8 sentences, at most 5 |
| went-wrong | discover | FAIL | 8 | [incident_get_replay, incident_get_records, incident_list_tickets, explore_get_guide, explore_get_graph] | incident_list_tickets* | reply is short: 8 sentences, at most 5 |
| went-wrong | discover | FAIL | 8 | [incident_list_tickets, incident_run_replay, incident_get_replay, incident_list_replays, explore_get_guide] | incident_list_tickets* | reply is short: 8 sentences, at most 5 |
| went-wrong | discover | FAIL | 8 | [incident_run_replay, incident_list_tickets, incident_get_replay, incident_list_replays, explore_get_guide] | incident_list_tickets* | reply is short: 8 sentences, at most 5 |

A tool marked * was returned by a search this turn; one marked + was put in hand by reference after a result that leads to it; one marked ° is deferred and was called with neither.