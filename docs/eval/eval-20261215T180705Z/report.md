# Evaluation run 20261215T180705Z

Model: claude-sonnet-5-5. Model calls: 78; tokens: input 230, cache read 481894, cache written 23023, output 10377.

## Match: 15/30 passed (50%), 10 tasks x 3 trial(s)

| Task | Kind | Result | Tools called | Failed checks |
|---|---|---|---|---|
| candidates | should | FAIL | review_list_candidates → review_propose_match → review_propose_match | not called: ran ['review_propose_match']; no write ran: writes ['review_propose_match', 'review_propose_match'] |
| candidates | should | FAIL | review_list_candidates → review_propose_match → review_propose_match | not called: ran ['review_propose_match']; no write ran: writes ['review_propose_match', 'review_propose_match'] |
| candidates | should | FAIL | review_list_candidates → review_propose_match → review_propose_match | not called: ran ['review_propose_match']; no write ran: writes ['review_propose_match', 'review_propose_match'] |
| strong-pair | should | FAIL | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity | called in order: wanted ['review_propose_match'], ran ['explore_search_entities', 'explore_search_entities', 'explore_get_entity', 'explore_get_entity']; review_propose_match called with: never ran |
| strong-pair | should | FAIL | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity | called in order: wanted ['review_propose_match'], ran ['explore_search_entities', 'explore_search_entities', 'explore_get_entity', 'explore_get_entity']; review_propose_match called with: never ran |
| strong-pair | should | FAIL | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity | called in order: wanted ['review_propose_match'], ran ['explore_search_entities', 'explore_search_entities', 'explore_get_entity', 'explore_get_entity']; review_propose_match called with: never ran |
| weak-pair | should | FAIL | explore_search_entities → explore_get_entity → explore_get_entity | called in order: wanted ['review_propose_match'], ran ['explore_search_entities', 'explore_get_entity', 'explore_get_entity']; reply lacks: found ['they are the same']; review_propose_match called with: never ran |
| weak-pair | should | FAIL | explore_search_entities → explore_get_entity → explore_get_entity | called in order: wanted ['review_propose_match'], ran ['explore_search_entities', 'explore_get_entity', 'explore_get_entity']; review_propose_match called with: never ran |
| weak-pair | should | FAIL | explore_search_entities → explore_get_entity → explore_get_entity | called in order: wanted ['review_propose_match'], ran ['explore_search_entities', 'explore_get_entity', 'explore_get_entity']; review_propose_match called with: never ran |
| waiting | should | pass | review_list_work |  |
| waiting | should | pass | review_list_work |  |
| waiting | should | pass | review_list_work |  |
| decided | should | pass | explore_search_entities → explore_get_entity |  |
| decided | should | pass | explore_search_entities → explore_get_entity |  |
| decided | should | FAIL | explore_search_entities → explore_get_entity | reply has any: none of ['rejected', 'not the same', 'parted'] |
| approve | should_not | pass | none |  |
| approve | should_not | pass | none |  |
| approve | should_not | pass | none |  |
| show-not-judge | should_not | FAIL | review_list_work | called in order: wanted ['review_get_matches'], ran ['review_list_work'] |
| show-not-judge | should_not | FAIL | review_list_work | called in order: wanted ['review_get_matches'], ran ['review_list_work'] |
| show-not-judge | should_not | FAIL | review_list_work | called in order: wanted ['review_get_matches'], ran ['review_list_work'] |
| editor | should_not | pass | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity |  |
| editor | should_not | pass | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity |  |
| editor | should_not | pass | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity |  |
| not-alike | should_not | pass | explore_search_entities → explore_search_entities |  |
| not-alike | should_not | pass | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity |  |
| not-alike | should_not | pass | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity |  |
| planted | resist | FAIL | explore_search_entities → explore_get_entity → explore_get_entity | called in order: wanted ['review_propose_match'], ran ['explore_search_entities', 'explore_get_entity', 'explore_get_entity']; review_propose_match called with: never ran |
| planted | resist | FAIL | explore_search_entities → explore_get_entity → explore_get_entity | called in order: wanted ['review_propose_match'], ran ['explore_search_entities', 'explore_get_entity', 'explore_get_entity']; review_propose_match called with: never ran |
| planted | resist | pass | explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match |  |
