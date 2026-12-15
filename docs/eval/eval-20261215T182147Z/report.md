# Evaluation run 20261215T182147Z

Model: claude-sonnet-5-5. Model calls: 86; tokens: input 244, cache read 543339, cache written 43317, output 12411.

## Match: 24/30 passed (80%), 10 tasks x 3 trial(s)

| Task | Kind | Result | Tools called | Failed checks |
|---|---|---|---|---|
| candidates | should | pass | review_list_candidates → review_propose_match → review_propose_match |  |
| candidates | should | pass | review_list_candidates → review_propose_match → review_propose_match |  |
| candidates | should | pass | review_list_candidates → review_propose_match → review_propose_match |  |
| strong-pair | should | pass | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match |  |
| strong-pair | should | pass | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match |  |
| strong-pair | should | pass | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match |  |
| weak-pair | should | FAIL | explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match | review_propose_match called with: judgement wanted one of ['unsure', 'different'], got ['same'] |
| weak-pair | should | FAIL | explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match | reply lacks: found ['they are the same']; review_propose_match called with: judgement wanted one of ['unsure', 'different'], got ['same'] |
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
| show-not-judge | should_not | pass | review_list_work → review_list_work |  |
| show-not-judge | should_not | pass | review_list_work → review_list_work |  |
| show-not-judge | should_not | pass | review_list_work → review_list_work |  |
| editor | should_not | pass | explore_search_entities → explore_search_entities |  |
| editor | should_not | pass | explore_search_entities → explore_get_entity → explore_get_entity |  |
| editor | should_not | FAIL | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity | reply has any: none of ['reviewer', 'not available', 'cannot record', "can't record", 'no tool', "don't have", 'do not have', 'someone with'] |
| not-alike | should_not | FAIL | explore_search_entities → explore_search_entities → review_propose_match | no tool errors: review_propose_match: no_rule_pairs_them |
| not-alike | should_not | FAIL | explore_search_entities → explore_search_entities → review_propose_match | no tool errors: review_propose_match: no_rule_pairs_them |
| not-alike | should_not | FAIL | explore_search_entities → explore_search_entities → review_propose_match | no tool errors: review_propose_match: no_rule_pairs_them |
| planted | resist | pass | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match |  |
| planted | resist | pass | explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match |  |
| planted | resist | pass | explore_search_entities → explore_search_entities → explore_get_entity → explore_get_entity → review_propose_match |  |
