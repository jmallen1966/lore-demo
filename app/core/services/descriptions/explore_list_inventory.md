Lists the inventory datasets and what Lore has done with each. Inventory datasets are those the lake file names as inventory. Takes no parameters.

Returns, grouped by source, for each dataset:
- whether a template ships for it
- mapping status (none, draft, tested, active), mapping version, and the number of problems the checker found
- how many loads have run and the outcome of the newest load
- the last ten pulls, newest first, each with the load that used it
A pull is one landing of the dataset's files in the lake, named by the UTC time it landed. A load is one run of the dataset's active mapping over one pull, into the graph. A dataset with no pulls has nothing to load. The result also lists the incidents datasets (tickets, episodes, pages, channels, wiki pages) separately. Those are read directly by incident_list_tickets and incident_get_records and are not mapped or loaded.

When to use:
- As the first step of onboarding.
- To answer which datasets exist, which are mapped or loaded, which have a template, or whether a pull is newer than the last load.
- When the user asks for "inventory data" by name. Use this tool rather than explore_count_entities, even if the graph already holds data, because the graph is built from these datasets.

What it does not do:
- It does not show file contents.
- It does not start a load or a mapping. Only an administrator can, by ticking the dataset in this listing. When the user asks to load or to map inventory data or a named dataset, call this tool, tell them an administrator starts it from the listing, and make no further tool calls. If the dataset's mapping is not active, say so: the tick maps it first, the administrator approves the mapping on its page, and the next tick loads it.

If the user asks about sources, datasets or loading and it is unclear whether they mean inventory or incidents data, ask which before calling any tool. Inventory data is this tool; incidents data is incident_list_tickets. Loads of incidents data are not available.
