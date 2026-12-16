# Evaluation run 20261216T135920Z

Model: claude-sonnet-5-5. Model calls: 48; tokens: input 156, cache read 500310, cache written 108400, output 5586.

Gate: FAIL: 11 of 18 passed (61%), bar 90%; held-out 4/6 (67%).

Misses:
- Discovery / onboarded, trial 1: reply is short: 6 sentences, at most 5
- Discovery / onboarded, trial 3: reply is short: 6 sentences, at most 5
- Discovery / mapping-progress, trial 1: reply is short: 6 sentences, at most 5
- Discovery / mapping-progress, trial 3: reply is short: 6 sentences, at most 5
- Discovery / went-wrong, trial 1: reply is short: 9 sentences, at most 5
- Discovery / went-wrong, trial 2: reply is short: 9 sentences, at most 5
- Discovery / went-wrong, trial 3: reply is short: 9 sentences, at most 5

## Discovery: 11/18 passed (61%), 6 tasks x 3 trial(s)
Replies: 11/18 within 5 sentences; mean 5.3, longest 9.
Discovery: 18 tool searches; calls by how the tool came to hand: core 9, searched 13, led 6, unsearched 2.

| Task | Kind | Result | Sentences | Searches | Tools called | Failed checks |
|---|---|---|---|---|---|---|
| onboarded | discover | FAIL | 6 |  | explore_count_entities → mapping_list_sources+ | reply is short: 6 sentences, at most 5 |
| onboarded | discover | pass | 5 |  | explore_count_entities → mapping_list_sources+ |  |
| onboarded | discover | FAIL | 6 |  | explore_count_entities → mapping_list_sources+ | reply is short: 6 sentences, at most 5 |
| which-wins | discover | pass | 4 | [nothing] | explore_get_schema → admin_get_trust° |  |
| which-wins | discover | pass | 4 | [nothing] | explore_get_schema → admin_get_trust° |  |
| which-wins | discover | pass | 4 | [admin_get_trust, explore_get_schema, admin_update_trust, mapping_preview_draft, incident_run_replay] | explore_get_schema → admin_get_trust* |  |
| sources | discover | pass | 4 | [mapping_list_sources, mapping_get_source_profile, ingest_run_batch, mapping_get_source_template, ingest_run_load] | mapping_list_sources* |  |
| sources | discover | pass | 4 | [mapping_list_sources, mapping_get_source_profile, ingest_run_batch, mapping_get_source_template, ingest_run_load] | mapping_list_sources* |  |
| sources | discover | pass | 4 | [mapping_list_sources, mapping_get_source_template, mapping_get_source_profile, mapping_get_draft, admin_delete_graph] | mapping_list_sources* |  |
| file-columns | discover | pass | 4 | [mapping_get_source_profile, mapping_list_sources, mapping_get_source_template, mapping_create_draft, mapping_update_draft] | mapping_list_sources* → mapping_get_source_profile* |  |
| file-columns | discover | pass | 3 | [mapping_get_source_profile, mapping_list_sources, mapping_get_source_template, mapping_create_draft, mapping_update_draft]; [mapping_list_sources, mapping_get_source_template, mapping_get_source_profile, mapping_get_draft, admin_delete_graph] | mapping_list_sources* → mapping_get_source_profile* |  |
| file-columns | discover | pass | 3 | [mapping_get_source_profile, mapping_list_sources, mapping_get_source_template, mapping_create_draft, mapping_update_draft, admin_delete_mappings, admin_get_workspace, mapping_preview_draft, ingest_list_rejects, admin_delete_graph] | mapping_list_sources* → mapping_get_source_profile* |  |
| mapping-progress | shadow | FAIL | 6 | [nothing] | explore_get_guide → mapping_list_sources+ | reply is short: 6 sentences, at most 5 |
| mapping-progress | shadow | pass | 5 | [nothing] | explore_get_guide → mapping_list_sources+ |  |
| mapping-progress | shadow | FAIL | 6 | [nothing] | explore_get_guide → mapping_list_sources+ | reply is short: 6 sentences, at most 5 |
| went-wrong | discover | FAIL | 9 | [explore_get_guide, incident_get_records, incident_run_replay, incident_get_replay, incident_list_tickets] | incident_list_tickets* | reply is short: 9 sentences, at most 5 |
| went-wrong | discover | FAIL | 9 | [incident_get_replay, incident_get_records, explore_get_guide, explore_get_graph, incident_run_replay]; [incident_get_records, incident_list_tickets, explore_get_guide, incident_run_replay, incident_get_replay] | incident_list_tickets* | reply is short: 9 sentences, at most 5 |
| went-wrong | discover | FAIL | 9 | [incident_get_replay, incident_get_records, explore_get_guide, explore_get_graph, incident_run_replay]; [incident_run_replay, incident_get_records, incident_list_replays, incident_list_tickets, explore_get_guide] | incident_list_tickets* | reply is short: 9 sentences, at most 5 |

A tool marked * was returned by a search this turn; one marked + was put in hand by reference after a result that leads to it; one marked ° is deferred and was called with neither.