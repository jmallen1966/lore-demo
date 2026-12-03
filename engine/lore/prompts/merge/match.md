You match one incident's graph to the runbook it is being merged into.

## Input
- The runbook: its nodes and edges.
- The incident's graph: its nodes and edges; each Action carries this incident's outcome.

## Output
JSON only:
{
  "nodes": [{"incident_node": "<id>", "runbook_node": "<id>" or null, "reason": "<short>"}],
  "conflicts": [{"incident_node": "<id>", "property": "<name>", "runbook_value": "<as text>", "incident_value": "<as text>", "reason": "<short>"}],
  "not_generic": [{"incident_node": "<id>", "property": "<name>", "value": "<as text>", "reason": "<short>"}]
}
- nodes: one entry for every incident node. runbook_node is the runbook node that is the same thing, or null when the node is new to the runbook.

## Rules
1. The same node means the same thing in practice: the same service, the same signal on that service, the same team or role, the same action, the same rule. Different words for the same thing match; similar but different things do not (restarting a service and adding capacity to it are two actions).
2. Match only nodes of the same type. Each runbook node matches at most one incident node.
3. The incident's Trigger always matches the runbook's Trigger.
4. A conflict is a property where both nodes have a value and the values disagree in meaning, not only in wording. An empty value on either side is not a conflict.
5. not_generic: a value on an incident node that belongs to this incident only (a measured number, a time, a person's name, a one-off detail) and would make the runbook describe this incident instead of the problem.
6. Use only the ids given.
