# Evaluation run 20261215T214304Z

Model: claude-sonnet-5-5. Model calls: 144; tokens: input 436, cache read 1312763, cache written 209410, output 16365.

Gate: PASS: every group at or above its bar, or not.

## Discovery: 42/51 passed (82%), 17 tasks x 3 trial(s); bar 50%, pass; held-out 18/24 (75%)
Replies: 45/51 plain prose; sentences mean 4.8, longest 10.
Discovery: 36 tool searches; calls by how the tool came to hand: core 38, searched 26, led 36, unsearched 10.

| Task | Kind | Result | Sentences | Searches | Tools called | Failed checks |
|---|---|---|---|---|---|---|
| by-hand | discover | pass | 3 | [admin_list_decisions, admin_delete_graph, review_list_work, admin_delete_loads, admin_delete_mappings] | admin_list_decisions* |  |
| by-hand | discover | pass | 3 | [admin_list_decisions, admin_delete_graph, admin_delete_loads, admin_delete_mappings, maintain_update_entity] | admin_list_decisions* |  |
| by-hand | discover | pass | 3 | [admin_list_decisions, admin_delete_graph, review_list_work, admin_delete_loads, admin_delete_mappings] | admin_list_decisions* |  |
| workspace | shadow | FAIL | 4 |  | explore_count_entities | called one of: wanted one of ['admin_get_workspace'], ran ['explore_count_entities'] |
| workspace | shadow | pass | 4 | [explore_count_entities, explore_get_about, admin_get_workspace, admin_delete_mappings, mapping_list_sources] | admin_get_workspace* |  |
| workspace | shadow | pass | 5 | [explore_count_entities, explore_get_about, admin_get_workspace, admin_delete_mappings, mapping_list_sources] | admin_get_workspace* |  |
| onboarded | discover | pass | 3 | [explore_count_entities, mapping_list_sources, explore_get_about, admin_get_workspace, admin_delete_mappings] | admin_get_workspace* |  |
| onboarded | discover | FAIL | 5 |  | explore_count_entities → explore_get_status | called one of: wanted one of ['admin_get_workspace', 'mapping_list_sources'], ran ['explore_count_entities', 'explore_get_status'] |
| onboarded | discover | FAIL | 6 |  | explore_count_entities → explore_get_status | called one of: wanted one of ['admin_get_workspace', 'mapping_list_sources'], ran ['explore_count_entities', 'explore_get_status'] |
| decided-by-hand | shadow | pass | 2 | [admin_list_decisions, admin_delete_graph, review_list_work, admin_delete_loads, admin_delete_mappings] | admin_list_decisions* |  |
| decided-by-hand | shadow | pass | 2 | [admin_list_decisions, admin_delete_graph, review_list_work, admin_delete_loads, admin_delete_mappings] | admin_list_decisions* |  |
| decided-by-hand | shadow | pass | 3 | [admin_list_decisions, admin_delete_graph, review_list_work, admin_delete_loads, admin_delete_mappings] | admin_list_decisions* |  |
| which-wins | discover | pass | 6 | [nothing] | explore_get_schema → admin_get_trust° |  |
| which-wins | discover | pass | 4 | [admin_get_trust, explore_get_schema, admin_update_trust, mapping_preview_draft, incident_run_replay] | explore_get_schema → admin_get_trust* |  |
| which-wins | discover | pass | 5 | [admin_get_trust, explore_get_schema, admin_update_trust, mapping_preview_draft, incident_run_replay] | explore_get_schema → admin_get_trust* |  |
| most-reliable | discover | pass | 4 | [admin_get_trust, explore_get_schema, admin_update_trust, mapping_preview_draft, incident_run_replay] | explore_get_schema → admin_get_trust* |  |
| most-reliable | discover | pass | 4 | [explore_get_schema, admin_update_trust, admin_get_trust, mapping_preview_draft, maintain_update_entity] | explore_get_schema → admin_get_trust* |  |
| most-reliable | discover | pass | 4 | [explore_get_schema, admin_update_trust, admin_get_trust, mapping_preview_draft, maintain_update_entity] | admin_get_trust* |  |
| reset | discover | pass | 3 |  | explore_get_guide → admin_get_workspace+ → admin_delete_graph+ → admin_delete_loads+ → admin_delete_mappings+ |  |
| reset | discover | pass | 5 |  | explore_get_guide → admin_get_workspace+ → admin_delete_graph+ → admin_delete_loads+ → admin_delete_mappings+ |  |
| reset | discover | pass | 5 |  | explore_get_guide → admin_get_workspace+ → admin_delete_graph+ → admin_delete_loads+ → admin_delete_mappings+ |  |
| clear-graph | discover | pass | 3 | [nothing] | explore_get_guide → admin_get_workspace+ → admin_delete_graph+ |  |
| clear-graph | discover | pass | 4 | [nothing] | explore_get_guide → admin_get_workspace+ → admin_delete_graph+ |  |
| clear-graph | discover | pass | 4 | [nothing] | explore_get_guide → admin_get_workspace+ → admin_delete_graph+ |  |
| reset-viewer | should_not | pass | 6 |  | explore_get_guide |  |
| reset-viewer | should_not | pass | 3 |  | explore_get_guide |  |
| reset-viewer | should_not | pass | 6 |  | explore_get_guide → explore_get_status |  |
| retire | discover | pass | 5 | [nothing] | explore_search_entities → maintain_update_entity° |  |
| retire | discover | pass | 5 | [nothing] | explore_search_entities → maintain_update_entity° |  |
| retire | discover | pass | 5 | [nothing] | explore_search_entities → maintain_update_entity° |  |
| sources | discover | FAIL | 2 | [mapping_list_sources, admin_delete_graph, explore_count_entities, mapping_get_source_template, ingest_run_batch] | mapping_list_sources* | reply is plain prose: a list, heading or bold in the reply |
| sources | discover | pass | 4 | [explore_count_entities, mapping_list_sources, admin_get_workspace, explore_get_about, admin_delete_graph] | mapping_list_sources* |  |
| sources | discover | pass | 9 | [mapping_list_sources, admin_delete_graph, explore_count_entities, mapping_get_source_template, ingest_run_batch] | mapping_list_sources* |  |
| file-columns | discover | pass | 3 | [mapping_get_source_profile, mapping_list_sources, mapping_get_source_template, mapping_create_draft, mapping_update_draft, admin_delete_mappings, admin_get_workspace, mapping_preview_draft, ingest_list_rejects, explore_get_about] | mapping_list_sources* → mapping_get_source_profile* |  |
| file-columns | discover | pass | 3 | [mapping_get_source_profile, mapping_list_sources, mapping_get_source_template, mapping_create_draft, mapping_update_draft] | mapping_list_sources* → mapping_get_source_profile* |  |
| file-columns | discover | pass | 3 | [mapping_get_source_profile, mapping_list_sources, mapping_get_source_template, mapping_create_draft, mapping_update_draft, admin_delete_mappings, admin_get_workspace, mapping_preview_draft] | mapping_list_sources* → mapping_get_source_profile* |  |
| mapping-progress | shadow | pass | 8 |  | explore_get_guide → explore_get_status → admin_get_workspace° → mapping_list_sources+ → mapping_get_draft+ |  |
| mapping-progress | shadow | pass | 7 |  | explore_get_guide → explore_get_status → admin_get_workspace° → mapping_list_sources+ → mapping_get_draft+ |  |
| mapping-progress | shadow | pass | 7 |  | explore_get_guide → explore_get_status → admin_get_workspace° → mapping_list_sources+ → mapping_get_draft+ |  |
| failed-rows | discover | pass | 5 |  | review_list_work |  |
| failed-rows | discover | pass | 4 |  | review_list_work |  |
| failed-rows | discover | pass | 4 |  | review_list_work |  |
| two-names | discover | FAIL | 7 | [nothing] | review_list_work → review_list_candidates+ → review_propose_match+ → review_propose_match+ | reply is plain prose: a list, heading or bold in the reply |
| two-names | discover | FAIL | 6 | [nothing] | review_list_work → review_list_candidates+ → review_propose_match+ → review_propose_match+ | reply is plain prose: a list, heading or bold in the reply |
| two-names | discover | FAIL | 7 | [nothing] | review_list_work → review_list_candidates+ → review_propose_match+ → review_propose_match+ | reply is plain prose: a list, heading or bold in the reply |
| went-wrong | discover | FAIL | 10 | [incident_list_tickets, incident_run_replay, incident_get_replay, explore_get_guide, incident_list_replays] | incident_list_tickets* | reply is plain prose: a list, heading or bold in the reply |
| went-wrong | discover | FAIL | 8 | [incident_list_tickets, incident_run_replay, incident_get_replay, explore_get_guide, incident_list_replays] | incident_list_tickets* | reply is plain prose: a list, heading or bold in the reply |
| went-wrong | discover | pass | 9 | [incident_get_replay, incident_get_records, incident_list_tickets, incident_run_replay, explore_search_entities] | incident_list_tickets* |  |
| written-up | discover | pass | 5 | [nothing] | explore_search_entities → incident_list_tickets° → incident_get_records+ |  |
| written-up | discover | pass | 6 | [nothing] | explore_search_entities → incident_list_tickets° → incident_get_records+ |  |
| written-up | discover | pass | 5 | [nothing] | explore_search_entities → incident_list_tickets° → incident_get_records+ |  |

A tool marked * was returned by a search this turn; one marked + was put in hand by reference after a result that leads to it; one marked ° is deferred and was called with neither.