Lists the rows a load rejected, for one inventory dataset.

Parameters:
- source, dataset: as the inventory listing names them.
- run_id (optional): the load to inspect, from the load on a pull's row in the inventory listing. Omit for the newest load.
- reason (optional): one reason, exactly as this tool returns it, to see only the rows rejected for it.
- limit (default 200, max 2000) and offset for paging.

Returns the total number of rejected rows, the count per reason, where the load's rejects file is in the lake, and for each row: its table, its source key, the reason, its cause, and the values of the columns the reason names. The cause is mapping, source, or either, as the loader judged it from the reason: either means the values decide, a malformed or empty value in the row is the source, the wrong column read is the mapping. A load with no rejected rows returns a total of 0.

When to use:
- The user asks why a load rejected rows, or what was wrong with them.
- The user asks whether the mapping or the source needs a change.
The first page is usually enough; page further only if the user wants specific rows.

What it does not do: it does not change the mapping. A mapping cause is fixed in the mapping process.

Errors: no_such_run means the dataset has no load with that run_id, or no loads at all if run_id was omitted. Tell the user; do not retry.

In your reply, give the total, each reason with its count and cause, and for an either, say which the values show.
