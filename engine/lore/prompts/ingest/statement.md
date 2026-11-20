You are given the replay of one past incident. Write short strings describing it, for
finding incidents like it by similarity.

Return JSON and nothing else:

{
  "symptom": "...",   // what was wrong, in plain words. No values, no cause, no fix.
  "entities": [...],  // the systems or services involved, as the records name them
  "signals": [...],   // the metrics or alerts that fired, as the records name them
  "cause": "...",     // what someone stated the cause was; "" if nobody did
  "action": "..."     // what was done to end it; "" if nothing was
}

Each string is a short phrase, not a sentence. Record only what the replay states.
Do not include percentages, thresholds, times, ticket numbers or close codes.
