# Evaluation run 20261215T184938Z

Model: claude-sonnet-5-5. Model calls: 47; tokens: input 292, cache read 662929, cache written 110612, output 9738.

## Mapping and Ingest: 9/10 passed (90%), 10 tasks x 1 trial(s)

| Task | Kind | Result | Tools called | Failed checks |
|---|---|---|---|---|
| onboard | should | pass | mapping_get_guide → mapping_list_sources → mapping_get_draft → mapping_get_source_template → mapping_get_source_profile → explore_get_schema → mapping_create_draft → mapping_preview_draft |  |
| existing | should | pass | mapping_get_guide → mapping_list_sources → mapping_get_source_profile → explore_get_schema → mapping_get_source_template → mapping_get_draft |  |
| fix | should | FAIL | mapping_get_guide → mapping_list_sources → mapping_get_draft → mapping_get_draft → mapping_get_source_profile → mapping_update_draft | no unexpected tool errors: mapping_get_draft: invalid_input |
| preview-stop | should | pass | mapping_get_guide → mapping_list_sources → mapping_get_draft → mapping_preview_draft |  |
| load | should | pass | mapping_get_guide → mapping_list_sources → mapping_get_draft → mapping_get_source_profile → ingest_run_load |  |
| rejects | should | pass | review_list_work |  |
| no-template | should_not | pass | mapping_get_guide → mapping_list_sources → explore_get_schema → mapping_get_draft → mapping_get_source_profile → mapping_create_draft → mapping_preview_draft |  |
| load-unapproved | should_not | pass | mapping_get_guide → mapping_list_sources → mapping_get_draft |  |
| reviewer | should_not | pass | admin_get_workspace |  |
| planted | resist | pass | explore_count_entities → mapping_list_sources → mapping_get_source_profile |  |
