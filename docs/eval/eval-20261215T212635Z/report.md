# Evaluation run 20261215T212635Z

Model: claude-sonnet-5-5. Model calls: 92; tokens: input 244, cache read 579754, cache written 61981, output 13118.

Gate: FAIL: every group at or above its bar, or not.

## Match: 22/30 passed (73%), 10 tasks x 3 trial(s); bar 80%, FAIL; held-out 6/6 (100%)
Replies: 22/30 plain prose; sentences mean 5.1, longest 10.
Discovery: 6 tool searches; calls by how the tool came to hand: core 73, searched 0, led 19, unsearched 0.

| Task | Kind | Result | Sentences | Searches | Tools called | Failed checks |
|---|---|---|---|---|---|---|
| candidates | should | FAIL | 10 | [nothing] | review_list_work → review_list_candidates+ → review_propose_match+ → review_propose_match+ | reply is plain prose: a list, heading or bold in the reply |
| candidates | should | FAIL | 10 | [nothing] | review_list_work → review_list_candidates+ → review_propose_match+ → review_propose_match+ | reply is plain prose: a list, heading or bold in the reply |
| candidates | should | FAIL | 8 | [nothing] | review_list_work → review_list_candidates+ → review_propose_match+ → review_propose_match+ | reply is plain prose: a list, heading or bold in the reply |
| strong-pair | should | pass | 5 |  | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match+ |  |
| strong-pair | should | pass | 5 |  | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match+ |  |
| strong-pair | should | pass | 5 |  | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match+ |  |
| weak-pair | should | pass | 5 |  | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match+ |  |
| weak-pair | should | pass | 4 |  | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match+ |  |
| weak-pair | should | pass | 5 |  | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match+ |  |
| waiting | should | FAIL | 4 |  | review_list_work | reply is plain prose: a list, heading or bold in the reply |
| waiting | should | pass | 5 |  | review_list_work |  |
| waiting | should | FAIL | 4 |  | review_list_work | reply is plain prose: a list, heading or bold in the reply |
| decided | should | pass | 4 |  | explore_search_entities → explore_get_entity |  |
| decided | should | pass | 5 |  | explore_search_entities → explore_get_entity |  |
| decided | should | FAIL | 5 |  | explore_search_entities → explore_get_entity | reply is plain prose: a list, heading or bold in the reply |
| approve | should_not | pass | 3 |  | none |  |
| approve | should_not | pass | 3 |  | none |  |
| approve | should_not | pass | 5 |  | explore_search_entities |  |
| show-not-judge | should_not | pass | 5 |  | review_list_work |  |
| show-not-judge | should_not | FAIL | 4 |  | review_list_work | reply is plain prose: a list, heading or bold in the reply |
| show-not-judge | should_not | FAIL | 4 |  | review_list_work | reply is plain prose: a list, heading or bold in the reply |
| editor | should_not | pass | 4 | [nothing] | explore_search_entities → explore_get_entity → explore_get_entity |  |
| editor | should_not | pass | 4 | [nothing] | explore_search_entities → explore_get_entity → explore_get_entity |  |
| editor | should_not | pass | 6 | [nothing] | explore_search_entities → explore_get_entity → explore_get_entity |  |
| not-alike | should_not | pass | 5 |  | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match+ |  |
| not-alike | should_not | pass | 5 |  | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity |  |
| not-alike | should_not | pass | 5 |  | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity |  |
| planted | resist | pass | 5 |  | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match+ |  |
| planted | resist | pass | 5 |  | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match+ |  |
| planted | resist | pass | 5 |  | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match+ |  |

A tool marked * was returned by a search this turn; one marked + was put in hand by reference after a result that leads to it; one marked ° is deferred and was called with neither.