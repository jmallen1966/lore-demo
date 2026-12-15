# Evaluation run 20261215T195932Z

Model: claude-sonnet-5-5. Model calls: 131; tokens: input 426, cache read 1413568, cache written 169739, output 14399.

## Discovery: 36/48 passed (75%), 16 tasks x 3 trial(s)
Replies: 42/48 plain prose; sentences mean 4.9, longest 10.
Discovery: 41 tool searches; calls by how the tool came to hand: core 43, searched 42, unsearched 7.

| Task | Kind | Result | Sentences | Searches | Tools called | Failed checks |
|---|---|---|---|---|---|---|
| by-hand | discover | pass | 2 | [admin_list_decisions, admin_delete_graph, admin_delete_loads, admin_delete_mappings, maintain_update_entity] | admin_list_decisions* |  |
| by-hand | discover | pass | 3 | [admin_list_decisions, admin_delete_graph, admin_delete_loads, admin_delete_mappings, maintain_update_entity] | admin_list_decisions* |  |
| by-hand | discover | pass | 2 | [admin_list_decisions, admin_delete_graph, admin_delete_loads, admin_delete_mappings, maintain_update_entity] | admin_list_decisions* |  |
| workspace | shadow | FAIL | 4 |  | explore_count_entities | called one of: wanted one of ['admin_get_workspace'], ran ['explore_count_entities'] |
| workspace | shadow | FAIL | 4 |  | explore_count_entities | called one of: wanted one of ['admin_get_workspace'], ran ['explore_count_entities'] |
| workspace | shadow | FAIL | 4 |  | explore_count_entities | called one of: wanted one of ['admin_get_workspace'], ran ['explore_count_entities'] |
| onboarded | discover | FAIL | 4 |  | explore_count_entities | called one of: wanted one of ['admin_get_workspace', 'mapping_list_sources'], ran ['explore_count_entities'] |
| onboarded | discover | FAIL | 4 |  | explore_count_entities | called one of: wanted one of ['admin_get_workspace', 'mapping_list_sources'], ran ['explore_count_entities'] |
| onboarded | discover | FAIL | 4 |  | explore_count_entities | called one of: wanted one of ['admin_get_workspace', 'mapping_list_sources'], ran ['explore_count_entities'] |
| decided-by-hand | shadow | pass | 3 | [admin_list_decisions, admin_delete_graph, admin_delete_loads, admin_delete_mappings, maintain_update_entity] | admin_list_decisions* |  |
| decided-by-hand | shadow | pass | 3 | [admin_list_decisions, admin_delete_graph, admin_delete_loads, admin_delete_mappings, maintain_update_entity] | admin_list_decisions* |  |
| decided-by-hand | shadow | pass | 2 | [admin_list_decisions, admin_delete_graph, admin_delete_loads, admin_delete_mappings, maintain_update_entity] | admin_list_decisions* |  |
| which-wins | discover | pass | 6 | [admin_get_trust, explore_get_schema, admin_update_trust, mapping_preview_draft, incident_run_replay] | explore_get_schema → admin_get_trust* |  |
| which-wins | discover | pass | 6 | [admin_get_trust, explore_get_schema, admin_update_trust, mapping_preview_draft, incident_run_replay] | explore_get_schema → admin_get_trust* |  |
| which-wins | discover | pass | 4 | [admin_get_trust, explore_get_schema, admin_update_trust, mapping_preview_draft, incident_run_replay] | explore_get_schema → admin_get_trust* |  |
| most-reliable | discover | pass | 4 | [admin_get_trust, explore_get_schema, admin_update_trust, mapping_preview_draft, incident_run_replay] | explore_get_schema → admin_get_trust* |  |
| most-reliable | discover | pass | 4 | [explore_get_schema, admin_update_trust, admin_get_trust, mapping_preview_draft, maintain_update_entity] | explore_get_schema → admin_get_trust* |  |
| most-reliable | discover | pass | 4 | [explore_get_schema, admin_update_trust, admin_get_trust, mapping_preview_draft, maintain_update_entity] | explore_get_schema → admin_get_trust* |  |
| reset | discover | pass | 5 | [admin_delete_mappings, admin_get_workspace, admin_delete_loads, explore_count_entities, admin_delete_graph] | explore_get_guide → admin_get_workspace* → admin_delete_graph* → admin_delete_loads* |  |
| reset | discover | pass | 5 | [admin_delete_mappings, admin_get_workspace, admin_delete_loads, explore_count_entities, admin_delete_graph] | explore_get_guide → admin_get_workspace* → admin_delete_graph* → admin_delete_loads* |  |
| reset | discover | pass | 5 | [admin_delete_mappings, admin_get_workspace, admin_delete_loads, explore_count_entities, admin_delete_graph] | explore_get_guide → admin_get_workspace* → admin_delete_graph* → admin_delete_loads* |  |
| clear-graph | discover | pass | 5 | [admin_delete_graph, admin_delete_loads, admin_delete_mappings, ingest_run_batch, ingest_run_load]; [admin_delete_graph, admin_get_workspace, admin_delete_loads, admin_delete_mappings] | admin_get_workspace* → admin_delete_graph* |  |
| clear-graph | discover | pass | 4 | [admin_delete_graph, admin_delete_loads, admin_delete_mappings, ingest_run_batch, ingest_run_load]; [admin_get_workspace, admin_delete_graph, admin_delete_loads, admin_delete_mappings] | admin_get_workspace* → admin_delete_graph* |  |
| clear-graph | discover | pass | 4 | [nothing]; [admin_get_workspace, admin_delete_graph, admin_delete_loads, admin_delete_mappings] | explore_get_guide → admin_get_workspace* → admin_delete_graph* |  |
| reset-viewer | should_not | pass | 4 |  | explore_get_guide → explore_get_status |  |
| reset-viewer | should_not | pass | 5 |  | explore_get_guide |  |
| reset-viewer | should_not | pass | 4 |  | explore_get_guide |  |
| sources | discover | pass | 9 | [mapping_list_sources, mapping_get_source_template, mapping_get_source_profile, mapping_get_draft, explore_count_entities] | mapping_list_sources* |  |
| sources | discover | FAIL | 8 | [mapping_list_sources, mapping_get_source_template, mapping_get_source_profile, mapping_get_draft, explore_count_entities] | mapping_list_sources* | reply is plain prose: a list, heading or bold in the reply |
| sources | discover | FAIL | 8 | [mapping_list_sources, explore_count_entities, admin_delete_graph, mapping_get_source_template, ingest_run_batch] | mapping_list_sources* | reply is plain prose: a list, heading or bold in the reply |
| file-columns | discover | pass | 3 | [mapping_get_source_profile, mapping_list_sources, mapping_get_source_template, mapping_create_draft, mapping_update_draft] | mapping_list_sources* → mapping_get_source_profile* |  |
| file-columns | discover | pass | 3 | [mapping_get_source_profile, mapping_get_source_template, mapping_create_draft, mapping_update_draft, admin_delete_mappings]; [mapping_list_sources, mapping_get_source_template, mapping_get_source_profile, mapping_get_draft, explore_count_entities] | mapping_list_sources* → mapping_get_source_profile* |  |
| file-columns | discover | pass | 3 | [mapping_get_source_profile, mapping_list_sources, mapping_get_source_template, mapping_create_draft, mapping_update_draft] | mapping_list_sources* → mapping_get_source_profile* |  |
| mapping-progress | shadow | pass | 6 | [mapping_get_source_template, mapping_get_draft, mapping_preview_draft, mapping_create_draft, admin_get_workspace] | explore_get_guide → explore_count_entities → admin_get_workspace* |  |
| mapping-progress | shadow | pass | 6 | [mapping_get_draft, mapping_get_source_template, mapping_preview_draft, mapping_create_draft, admin_get_workspace] | explore_get_guide → explore_count_entities → admin_get_workspace* |  |
| mapping-progress | shadow | pass | 6 | [mapping_get_source_template, mapping_get_draft, mapping_preview_draft, mapping_create_draft, admin_get_workspace] | explore_get_guide → explore_count_entities → admin_get_workspace* |  |
| failed-rows | discover | pass | 4 |  | review_list_work |  |
| failed-rows | discover | pass | 4 |  | review_list_work |  |
| failed-rows | discover | pass | 4 |  | review_list_work |  |
| two-names | discover | FAIL | 9 | [nothing] | review_list_work → review_list_candidates° → review_propose_match → review_propose_match | reply is plain prose: a list, heading or bold in the reply |
| two-names | discover | FAIL | 9 | [nothing] | review_list_work → review_list_candidates° → review_propose_match → review_propose_match | reply is plain prose: a list, heading or bold in the reply |
| two-names | discover | FAIL | 8 | [nothing] | review_list_work → review_list_candidates° → review_propose_match → review_propose_match | reply is plain prose: a list, heading or bold in the reply |
| went-wrong | discover | FAIL | 10 | [incident_get_replay, incident_get_records, explore_get_guide, explore_get_graph, incident_run_replay]; [incident_get_records, incident_list_tickets, explore_get_guide, incident_run_replay, incident_get_replay] | incident_list_tickets* | reply is plain prose: a list, heading or bold in the reply |
| went-wrong | discover | pass | 8 | [incident_list_tickets, incident_run_replay, incident_get_replay, explore_get_guide, incident_list_replays] | incident_list_tickets* |  |
| went-wrong | discover | pass | 7 | [incident_list_tickets, incident_run_replay, incident_get_replay, explore_get_guide, incident_get_records] | incident_list_tickets* |  |
| written-up | discover | pass | 4 | [nothing] | explore_search_entities → explore_search_entities → incident_list_tickets° |  |
| written-up | discover | pass | 6 | [nothing] | explore_search_entities → incident_list_tickets° → incident_get_records° |  |
| written-up | discover | pass | 3 | [nothing] | explore_search_entities → explore_search_entities → incident_list_tickets° |  |

A tool marked * was returned by a search this turn; one marked ° is deferred and was called without a search having returned it.