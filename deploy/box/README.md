# Lore in a box

Lore ships as two images built from this repo, `lore-core` (the MCP server and the HTTP API) and `lore-assistant`
(the conversation service, serving the panel's page), plus the one store Lore brings, FalkorDB for the graph.
Everything a deploy decides is in one file, `lore.env`. This folder is the testers' assembly: the two images,
FalkorDB, and RustFS standing in for the records store.

## Run it

Needs Docker with Compose. From the repo root:

```bash
cp deploy/box/lore.env.example deploy/box/lore.env     # then set LORE_ANTHROPIC_API_KEY and LORE_S3_SECRET_KEY
cp lake.toml.example deploy/box/lake.toml              # the datasets Lore reads; edit for the client's lake
make box-up
```

The panel is at http://127.0.0.1:8088/lore-ui/ . Sign in as one of the dev users; the real sign-in is the next
step. The graph starts empty; data arrives through the onboarding tools. `make box-down` stops it and keeps the
data; `make box-reset` stops it and drops the data.

## Sign in with Entra

Ten minutes in the Entra portal of any tenant, the one behind your Azure subscription will do for testing:

1. App registrations, New registration: name Lore, accounts in this organisational directory only, redirect
   platform Single-page application, redirect URI the panel's address with its path, for the box
   `http://127.0.0.1:8088/lore-ui/` (and `http://127.0.0.1:5173/lore-ui/` for development).
2. Expose an API: set the application ID URI to the default `api://<client id>`, add a scope named
   `access_as_user`, admins and users can consent.
3. App roles: four roles, value and display name `viewer`, `editor`, `reviewer`, `administrator`, allowed member
   type users and groups.
4. Enterprise applications, Lore, Users and groups: assign people or groups to the roles. A person with no role
   signs in and sees no tools.
5. In `lore.env`: `LORE_IDENTITY=entra`, `LORE_ENTRA_TENANT=<tenant id>`, `LORE_ENTRA_CLIENT_ID=<client id>`,
   `LORE_ENV=production`; then `make box-up`.

The page sends the person to Microsoft and back; the token it brings is what every call carries, and the core
checks it against the tenant's published keys. Nothing about a person or a group is stored in Lore.

## At a client

The same two images, a different `lore.env`: their object store in place of RustFS (`LORE_S3_*`, or the Azure
adapter when it exists), their model route (`LORE_MODEL_ROUTE`), their identity (the Entra adapter, to come), and
their front door with HTTPS forwarding to the assistant's port. FalkorDB comes along as here. Nothing in the
images is specific to a client.
