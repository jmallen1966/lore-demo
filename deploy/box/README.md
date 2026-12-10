# Lore in a box

Lore ships as two images built from this repo, `lore-core` (the MCP server and the HTTP API) and `lore-assistant`
(the conversation service, serving the panel's page), plus the one store Lore brings, FalkorDB for the graph.
Everything a deploy decides is in one file, `lore.env`. This folder is the testers' assembly: the two images,
FalkorDB, and RustFS standing in for the records store.

## Run it

Needs Docker with Compose. From the repo root:

```bash
cp deploy/box/lore.env.example deploy/box/lore.env     # then set LORE_ANTHROPIC_API_KEY and LORE_S3_SECRET_KEY
make box-up
```

The panel is at http://127.0.0.1:8088/lore-ui/ . Sign in as one of the dev users; the real sign-in is the next
step. The graph starts empty; data arrives through the onboarding tools. `make box-down` stops it and keeps the
data; `make box-reset` stops it and drops the data.

## At a client

The same two images, a different `lore.env`: their object store in place of RustFS (`LORE_S3_*`, or the Azure
adapter when it exists), their model route (`LORE_MODEL_ROUTE`), their identity (the Entra adapter, to come), and
their front door with HTTPS forwarding to the assistant's port. FalkorDB comes along as here. Nothing in the
images is specific to a client.
