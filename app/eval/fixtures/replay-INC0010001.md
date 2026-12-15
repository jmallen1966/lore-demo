# INC0010001: payments-db connections exhausted

Connections on payments-db climbed to 94%. Ana Souza rolled the change back. About 45 minutes from the first alert.

All times are US Eastern.

## Timeline

| Step | Time | Kind | What happened |
|---|---|---|---|
| 1 | 09:10:00 | Alert | payments-db Database connections at 87%. |
| 1.1 | 09:15:00 | Result | payments-db connections at 94%. |
| 2 | 09:20:00 | Action | Ravi Menon declared SEV2. Done. |
| 3 | 09:45:00 | Action | Ana Souza rolled back CHG0030005. Done. |
| 3.1 | 09:59:00 | Result | Connections back to normal. |

## Still open

- Problem PRB0040005 is open.

## Referenced

| Type | Name | Id | Steps |
|---|---|---|---|
| Service | payments-db | — | 1 |
| Person | Ravi Menon | — | 2 |
| Person | Ana Souza | — | 3 |
