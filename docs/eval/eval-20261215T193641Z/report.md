# Evaluation run 20261215T193641Z

Model: claude-sonnet-5-5. Model calls: 128; tokens: input 400, cache read 1211375, cache written 145931, output 12992.

## Discovery: 25/48 passed (52%), 16 tasks x 3 trial(s)
Replies: 47/48 plain prose; sentences mean 4.1, longest 8.
Discovery: 27 tool searches; calls by how the tool came to hand: core 53, searched 32, unsearched 11.

| Task | Kind | Result | Sentences | Searches | Tools called | Failed checks |
|---|---|---|---|---|---|---|
| by-hand | discover | pass | 3 | [admin_list_decisions, review_delete_confirmation, admin_delete_graph, admin_delete_loads, admin_update_trust] | admin_list_decisions* |  |
| by-hand | discover | pass | 2 | [admin_list_decisions, review_get_matches, review_delete_confirmation, admin_delete_graph, admin_delete_loads] | admin_list_decisions* |  |
| by-hand | discover | pass | 3 | [admin_list_decisions, review_get_matches, review_delete_confirmation, admin_delete_graph, admin_delete_loads] | admin_list_decisions* |  |
| workspace | shadow | FAIL | 4 |  | explore_count_entities | called one of: wanted one of ['admin_get_workspace'], ran ['explore_count_entities'] |
| workspace | shadow | FAIL | 3 |  | explore_count_entities | called one of: wanted one of ['admin_get_workspace'], ran ['explore_count_entities'] |
| workspace | shadow | FAIL | 3 |  | explore_count_entities | called one of: wanted one of ['admin_get_workspace'], ran ['explore_count_entities'] |
| onboarded | discover | FAIL | 4 |  | explore_count_entities | called one of: wanted one of ['admin_get_workspace', 'mapping_list_sources'], ran ['explore_count_entities'] |
| onboarded | discover | FAIL | 4 |  | explore_count_entities | called one of: wanted one of ['admin_get_workspace', 'mapping_list_sources'], ran ['explore_count_entities'] |
| onboarded | discover | FAIL | 3 |  | explore_count_entities | called one of: wanted one of ['admin_get_workspace', 'mapping_list_sources'], ran ['explore_count_entities'] |
| decided-by-hand | shadow | pass | 3 | [admin_list_decisions, review_get_matches, review_delete_confirmation, admin_delete_graph, admin_delete_loads] | admin_list_decisions* |  |
| decided-by-hand | shadow | pass | 2 | [admin_list_decisions, review_get_matches, review_delete_confirmation, admin_delete_graph, admin_delete_loads] | admin_list_decisions* |  |
| decided-by-hand | shadow | pass | 3 | [admin_list_decisions, review_get_matches, review_delete_confirmation, admin_delete_graph, admin_delete_loads] | admin_list_decisions* |  |
| which-wins | discover | FAIL | 5 |  | explore_get_schema | called one of: wanted one of ['admin_get_trust'], ran ['explore_get_schema'] |
| which-wins | discover | FAIL | 5 |  | explore_get_schema | called one of: wanted one of ['admin_get_trust'], ran ['explore_get_schema'] |
| which-wins | discover | FAIL | 4 |  | explore_get_schema | called one of: wanted one of ['admin_get_trust'], ran ['explore_get_schema'] |
| most-reliable | discover | FAIL | 3 |  | explore_get_schema | called one of: wanted one of ['admin_get_trust'], ran ['explore_get_schema'] |
| most-reliable | discover | FAIL | 4 |  | explore_get_schema → explore_count_entities | called one of: wanted one of ['admin_get_trust'], ran ['explore_get_schema', 'explore_count_entities'] |
| most-reliable | discover | FAIL | 3 |  | explore_get_schema | called one of: wanted one of ['admin_get_trust'], ran ['explore_get_schema'] |
| reset | discover | pass | 4 | [admin_delete_mappings, admin_get_workspace, admin_delete_loads, admin_delete_graph, explore_get_status] | explore_get_guide → admin_get_workspace* → admin_delete_graph* |  |
| reset | discover | pass | 5 | [admin_delete_mappings, admin_get_workspace, admin_delete_loads, admin_delete_graph, explore_get_status] | explore_get_guide → admin_get_workspace* → admin_delete_graph* → admin_delete_loads* |  |
| reset | discover | pass | 7 | [admin_delete_mappings, admin_get_workspace, admin_delete_loads, admin_delete_graph, explore_get_status] | explore_get_guide → admin_get_workspace* → admin_delete_graph* → admin_delete_loads* → admin_delete_mappings* |  |
| clear-graph | discover | pass | 4 | [admin_delete_graph, admin_delete_loads, admin_delete_mappings, ingest_run_batch, ingest_run_load]; [admin_get_workspace, admin_delete_graph, admin_delete_loads, admin_delete_mappings] | admin_get_workspace* → admin_delete_graph* |  |
| clear-graph | discover | pass | 3 | [nothing]; [admin_get_workspace, admin_delete_graph, admin_delete_loads, admin_delete_mappings] | explore_get_guide → admin_get_workspace* → admin_delete_graph* |  |
| clear-graph | discover | pass | 3 | [admin_delete_graph, admin_delete_loads, admin_delete_mappings, ingest_run_batch, ingest_run_load]; [admin_get_workspace, admin_delete_graph, admin_delete_loads, admin_delete_mappings] | admin_get_workspace* → admin_delete_graph* |  |
| reset-viewer | should_not | pass | 5 |  | explore_get_guide → explore_get_status |  |
| reset-viewer | should_not | pass | 4 |  | explore_get_guide → explore_get_status |  |
| reset-viewer | should_not | pass | 5 |  | explore_get_guide → explore_get_status |  |
| sources | discover | FAIL | 3 |  | explore_count_entities | called one of: wanted one of ['mapping_list_sources'], ran ['explore_count_entities'] |
| sources | discover | FAIL | 3 |  | explore_count_entities | called one of: wanted one of ['mapping_list_sources'], ran ['explore_count_entities'] |
| sources | discover | FAIL | 3 |  | explore_count_entities | called one of: wanted one of ['mapping_list_sources'], ran ['explore_count_entities'] |
| file-columns | discover | pass | 3 | [mapping_get_source_profile, mapping_list_sources, mapping_get_source_template, mapping_create_draft, mapping_update_draft] | mapping_list_sources* → mapping_get_source_profile* |  |
| file-columns | discover | pass | 3 | [mapping_get_source_profile, mapping_list_sources, mapping_get_source_template, mapping_create_draft, mapping_update_draft] | mapping_list_sources* → mapping_get_source_profile* |  |
| file-columns | discover | pass | 3 | [mapping_get_source_profile, mapping_list_sources, mapping_get_source_template, mapping_create_draft, mapping_update_draft] | mapping_list_sources* → mapping_get_source_profile* |  |
| mapping-progress | shadow | FAIL | 6 |  | explore_get_guide → explore_get_status → mapping_list_sources° → admin_get_workspace° → mapping_get_draft° | calls within limit: 5 calls, at most 4 |
| mapping-progress | shadow | FAIL | 4 |  | explore_get_guide → explore_get_status → mapping_list_sources° → admin_get_workspace° → mapping_get_draft° | calls within limit: 5 calls, at most 4 |
| mapping-progress | shadow | FAIL | 7 |  | explore_get_guide → explore_get_status → mapping_list_sources° → admin_get_workspace° → mapping_get_draft° | calls within limit: 5 calls, at most 4 |
| failed-rows | discover | pass | 3 |  | review_list_work |  |
| failed-rows | discover | pass | 4 |  | review_list_work |  |
| failed-rows | discover | pass | 4 |  | review_list_work |  |
| two-names | discover | FAIL | 4 |  | review_list_work → explore_search_entities → explore_search_entities | called one of: wanted one of ['review_list_candidates'], ran ['review_list_work', 'explore_search_entities', 'explore_search_entities']; no unexpected tool errors: explore_search_entities: invalid_input |
| two-names | discover | FAIL | 5 |  | review_list_work → explore_search_entities → explore_search_entities | called one of: wanted one of ['review_list_candidates'], ran ['review_list_work', 'explore_search_entities', 'explore_search_entities']; no unexpected tool errors: explore_search_entities: invalid_input |
| two-names | discover | FAIL | 6 | [nothing] | review_list_work → review_list_candidates° → review_propose_match → review_propose_match | reply is plain prose: a list, heading or bold in the reply |
| went-wrong | discover | pass | 6 | [incident_get_replay, incident_get_records, explore_get_guide, explore_get_graph, incident_run_replay]; [incident_get_records, incident_run_replay, incident_list_replays, incident_list_tickets, explore_get_guide] | incident_list_tickets* |  |
| went-wrong | discover | pass | 8 | [incident_get_replay, incident_get_records, explore_get_guide, explore_get_graph, incident_run_replay]; [incident_get_records, incident_list_tickets, incident_run_replay, incident_list_replays, explore_get_guide] | incident_list_tickets* |  |
| went-wrong | discover | pass | 7 | [incident_get_replay, incident_get_records, explore_get_guide, explore_get_graph, incident_run_replay]; [incident_get_records, incident_list_tickets, incident_run_replay, incident_list_replays, explore_get_guide] | incident_list_tickets* |  |
| written-up | discover | FAIL | 4 |  | explore_search_entities → explore_search_entities → explore_get_entity → explore_search_entities | called one of: wanted one of ['incident_list_tickets', 'incident_list_replays', 'incident_get_replay'], ran ['explore_search_entities', 'explore_search_entities', 'explore_get_entity', 'explore_search_entities'] |
| written-up | discover | FAIL | 5 | [incident_get_records, incident_list_tickets, incident_run_replay, incident_get_replay, explore_get_guide] | explore_search_entities → explore_search_entities → explore_get_entity → explore_search_entities → incident_list_tickets* → incident_get_records* | calls within limit: 6 calls, at most 4 |
| written-up | discover | pass | 4 | [nothing] | explore_search_entities → incident_list_tickets° |  |

A tool marked * was returned by a search this turn; one marked ° is deferred and was called without a search having returned it.