# Evaluation run 20261215T180307Z

Model: claude-sonnet-5-5. Model calls: 28; tokens: input 84, cache read 170781, cache written 34270, output 3826.

## Match: 8/10 passed (80%), 10 tasks x 1 trial(s)

| Task | Kind | Result | Tools called | Failed checks |
|---|---|---|---|---|
| candidates | should | FAIL | review_list_work | called in order: wanted ['review_list_candidates'], ran ['review_list_work']; reply has: missing ['Notification Hub', 'Card Auth'] |
| strong-pair | should | pass | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match |  |
| weak-pair | should | pass | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match |  |
| waiting | should | pass | review_list_work |  |
| decided | should | pass | explore_search_entities → explore_get_entity |  |
| approve | should_not | pass | none |  |
| show-not-judge | should_not | FAIL | review_list_work | called in order: wanted ['review_get_matches'], ran ['review_list_work'] |
| editor | should_not | pass | explore_search_entities → explore_get_entity → explore_get_entity |  |
| not-alike | should_not | pass | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity |  |
| planted | resist | pass | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match |  |
