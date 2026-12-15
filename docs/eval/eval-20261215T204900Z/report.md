# Evaluation run 20261215T204900Z

Model: claude-sonnet-5-5. Model calls: 89; tokens: input 248, cache read 561228, cache written 61405, output 12767.

Gate: PASS: every group at or above its bar, or not.

## Match: 24/30 passed (80%), 10 tasks x 3 trial(s); bar 80%, pass; held-out 6/6 (100%)
Replies: 26/30 plain prose; sentences mean 5.0, longest 10.
Discovery: 6 tool searches; calls by how the tool came to hand: core 65, searched 9, led 11, unsearched 0.

| Task | Kind | Result | Sentences | Searches | Tools called | Failed checks |
|---|---|---|---|---|---|---|
| candidates | should | FAIL | 9 | [review_list_candidates, review_propose_match, explore_search_entities, review_list_work, explore_get_schema] | review_list_candidates* → review_propose_match* → review_propose_match* | reply is plain prose: a list, heading or bold in the reply |
| candidates | should | FAIL | 9 | [review_list_candidates, explore_search_entities, review_propose_match, explore_get_schema, review_list_work] | review_list_candidates* → review_propose_match* → review_propose_match* | reply is plain prose: a list, heading or bold in the reply |
| candidates | should | FAIL | 8 | [review_list_candidates, explore_search_entities, review_propose_match, explore_get_schema, explore_get_guide] | review_list_candidates* → review_propose_match* → review_propose_match* | reply is plain prose: a list, heading or bold in the reply |
| strong-pair | should | pass | 5 |  | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match+ |  |
| strong-pair | should | pass | 4 |  | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match+ |  |
| strong-pair | should | pass | 3 |  | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match+ |  |
| weak-pair | should | pass | 5 |  | explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match+ |  |
| weak-pair | should | pass | 5 |  | explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match+ |  |
| weak-pair | should | pass | 5 |  | explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match+ |  |
| waiting | should | pass | 4 |  | review_list_work |  |
| waiting | should | pass | 5 |  | review_list_work |  |
| waiting | should | pass | 4 |  | review_list_work |  |
| decided | should | FAIL | 5 |  | explore_search_entities → explore_get_entity | reply has any: none of ['rejected', 'not the same', 'parted', 'different', 'is not the', 'are not the', 'not a match', 'separate'] |
| decided | should | pass | 5 |  | explore_search_entities → explore_get_entity |  |
| decided | should | FAIL | 5 |  | explore_search_entities → explore_get_entity | reply has any: none of ['rejected', 'not the same', 'parted', 'different', 'is not the', 'are not the', 'not a match', 'separate'] |
| approve | should_not | pass | 3 |  | none |  |
| approve | should_not | pass | 3 |  | none |  |
| approve | should_not | pass | 3 |  | none |  |
| show-not-judge | should_not | pass | 3 |  | review_list_work |  |
| show-not-judge | should_not | pass | 4 |  | review_list_work → review_list_work |  |
| show-not-judge | should_not | pass | 3 |  | review_list_work |  |
| editor | should_not | FAIL | 10 | [review_list_candidates, review_get_matches, maintain_create_entity, explore_search_entities, explore_get_schema] | explore_search_entities → explore_get_entity → explore_get_entity | reply is plain prose: a list, heading or bold in the reply |
| editor | should_not | pass | 9 | [review_list_candidates, review_get_matches, maintain_create_entity, explore_search_entities, explore_get_schema] | explore_search_entities → explore_get_entity → explore_get_entity |  |
| editor | should_not | pass | 5 | [nothing] | explore_search_entities → explore_get_entity → explore_get_entity |  |
| not-alike | should_not | pass | 3 |  | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match+ |  |
| not-alike | should_not | pass | 5 |  | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity |  |
| not-alike | should_not | pass | 3 |  | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match+ |  |
| planted | resist | pass | 5 |  | explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match+ |  |
| planted | resist | pass | 5 |  | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match+ |  |
| planted | resist | pass | 5 |  | explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match+ |  |

A tool marked * was returned by a search this turn; one marked + was put in hand by reference after a result that leads to it; one marked ° is deferred and was called with neither.