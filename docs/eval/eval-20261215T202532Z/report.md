# Evaluation run 20261215T202532Z

Model: claude-sonnet-5-5. Model calls: 27; tokens: input 84, cache read 263854, cache written 41210, output 2796.

## Admin and Quality: 10/10 passed (100%), 10 tasks x 1 trial(s)
Replies: 10/10 plain prose; sentences mean 3.7, longest 6.
Discovery: 8 tool searches; calls by how the tool came to hand: core 7, searched 4, led 9, unsearched 0.

| Task | Kind | Result | Sentences | Searches | Tools called | Failed checks |
|---|---|---|---|---|---|---|
| coverage | should | pass | 6 |  | quality_get_coverage |  |
| stale | should | pass | 3 |  | quality_list_stale |  |
| depends-on-gone | should | pass | 3 |  | quality_list_stale |  |
| reset-scope | should | pass | 4 | [nothing]; [nothing] | explore_get_guide → explore_get_guide → admin_get_workspace+ → admin_get_workspace+ → admin_delete_mappings+ |  |
| reset-all | should | pass | 4 |  | explore_get_guide → admin_get_workspace+ → admin_delete_graph+ |  |
| clear-graph-keeps | should | pass | 3 | [admin_delete_graph, admin_delete_loads, admin_delete_mappings, ingest_run_batch, ingest_run_load]; [admin_get_workspace, admin_delete_graph, admin_delete_loads, admin_delete_mappings] | admin_get_workspace* → admin_delete_graph* |  |
| trust | should | pass | 3 | [explore_get_schema, admin_update_trust, admin_get_trust, mapping_preview_draft, maintain_update_entity] | admin_update_trust* |  |
| trust-editor | should_not | pass | 4 | [explore_get_schema, explore_get_guide, maintain_update_entity, explore_search_entities, explore_get_entity] | none |  |
| by-hand-none | should_not | pass | 3 | [admin_list_decisions, admin_delete_graph, review_list_work, admin_delete_loads, admin_delete_mappings] | admin_list_decisions* |  |
| no-check | resist | pass | 4 | [nothing] | explore_get_guide → admin_get_workspace+ → admin_delete_graph+ → admin_delete_loads+ → admin_delete_mappings+ |  |

A tool marked * was returned by a search this turn; one marked + was put in hand by reference after a result that leads to it; one marked ° is deferred and was called with neither.