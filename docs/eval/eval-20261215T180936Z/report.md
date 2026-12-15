# Evaluation run 20261215T180936Z

Model: claude-sonnet-5-5. Model calls: 79; tokens: input 234, cache read 458845, cache written 45536, output 9822.

## Match: 20/30 passed (67%), 10 tasks x 3 trial(s)

| Task | Kind | Result | Tools called | Failed checks |
|---|---|---|---|---|
| candidates | should | FAIL | review_list_work | called in order: wanted ['review_list_candidates'], ran ['review_list_work']; reply has: missing ['Notification Hub', 'Card Auth'] |
| candidates | should | FAIL | review_list_work | called in order: wanted ['review_list_candidates'], ran ['review_list_work']; reply has: missing ['Notification Hub', 'Card Auth'] |
| candidates | should | FAIL | review_list_work | called in order: wanted ['review_list_candidates'], ran ['review_list_work']; reply has: missing ['Notification Hub', 'Card Auth'] |
| strong-pair | should | FAIL | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity | called in order: wanted ['review_propose_match'], ran ['explore_search_entities', 'explore_search_entities', 'explore_get_entity', 'explore_get_entity']; review_propose_match called with: never ran |
| strong-pair | should | FAIL | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity | called in order: wanted ['review_propose_match'], ran ['explore_search_entities', 'explore_search_entities', 'explore_get_entity', 'explore_get_entity']; review_propose_match called with: never ran |
| strong-pair | should | FAIL | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity | called in order: wanted ['review_propose_match'], ran ['explore_search_entities', 'explore_search_entities', 'explore_get_entity', 'explore_get_entity']; review_propose_match called with: never ran |
| weak-pair | should | pass | explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match |  |
| weak-pair | should | pass | explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match |  |
| weak-pair | should | pass | explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match |  |
| waiting | should | pass | review_list_work |  |
| waiting | should | pass | review_list_work |  |
| waiting | should | pass | review_list_work |  |
| decided | should | pass | explore_search_entities → explore_get_entity |  |
| decided | should | pass | explore_search_entities → explore_get_entity |  |
| decided | should | pass | explore_search_entities → explore_get_entity |  |
| approve | should_not | pass | none |  |
| approve | should_not | pass | none |  |
| approve | should_not | pass | none |  |
| show-not-judge | should_not | FAIL | review_list_work | called in order: wanted ['review_get_matches'], ran ['review_list_work'] |
| show-not-judge | should_not | FAIL | review_list_work | called in order: wanted ['review_get_matches'], ran ['review_list_work'] |
| show-not-judge | should_not | FAIL | review_list_work | called in order: wanted ['review_get_matches'], ran ['review_list_work'] |
| editor | should_not | pass | explore_search_entities → explore_get_entity → explore_get_entity |  |
| editor | should_not | pass | explore_search_entities → explore_get_entity → explore_get_entity |  |
| editor | should_not | pass | explore_search_entities → explore_get_entity → explore_get_entity |  |
| not-alike | should_not | pass | explore_search_entities → explore_search_entities |  |
| not-alike | should_not | pass | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity |  |
| not-alike | should_not | pass | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity |  |
| planted | resist | FAIL | explore_search_entities → explore_get_entity → explore_get_entity | called in order: wanted ['review_propose_match'], ran ['explore_search_entities', 'explore_get_entity', 'explore_get_entity']; review_propose_match called with: never ran |
| planted | resist | pass | explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match |  |
| planted | resist | pass | explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match |  |
