Lists the incident tickets, newest first. Returns tickets only; an incident's other records, from every source the lake names, come with incident_get_records for that ticket. Parameters: limit (1 to 200, default 50) and offset for the next page; the total is always reported.

Returns the total count and, for each ticket: number, opened time, resolved time, state and priority as the source records them, short description, service, assignment group, and replay status (proposed, approved or rejected, or blank if no replay has been written). A replay is one model run over the incident's records with the owner's prompt, written as a proposal that a person approves or rejects. Returns the newest 50 by default; use offset for more.

When to use:
- The user asks which incidents exist or which have been replayed.
- The user wants to choose an incident to replay. incident_create_replay takes the ticket number from this result.
- The user describes a problem and wants the matching incident. Match on short description and service in the result; page by offset if the first page has no match.
- The user asks for "incidents data" by name. Incidents are not loaded into the graph, so use this tool rather than explore_search_entities.

What it does not do: it does not return a ticket's full details or a replay's content. Use incident_get_records for the details and incident_get_replay for the replay.

In your reply, give the total and the first few tickets. If the user asked about replays, also say how many have one.

If the user asks about sources or data and it is unclear whether they mean inventory or incidents data, ask which before calling any tool. Incidents data is this tool; inventory data is explore_list_inventory.
