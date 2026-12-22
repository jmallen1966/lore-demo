PY := .venv/bin/python
LORE := .venv/bin/lore

.PHONY: test-lake upload-lake setup lint test serve web ping setup-app lint-app test-app eval eval-gate ui ui-dev assistant-serve mcp-serve api-serve slack-serve vm-install box-build box-up box-down box-reset box-config

setup:
	test -d .venv || python3 -m venv .venv
	.venv/bin/pip install -q --upgrade pip
	.venv/bin/pip install -q -e 'engine[dev,lake]'
	cd web && npm install --no-audit --no-fund

# The assistant-based app lives in app/ with its own pyproject at the repo root.
# It shares the venv with the engine; it must never import it.
setup-app:
	test -d .venv || python3 -m venv .venv
	.venv/bin/pip install -q -e '.[dev]'

lint-app:
	$(PY) -m ruff check app tests

test-app: lint-app
	$(PY) -m pytest -q tests

eval:                # the evaluation set on the fakes, with a real model: make eval EVAL_ARGS='--group Explore --trials 3'
	$(PY) -m app.eval $(EVAL_ARGS)
eval-gate:           # the gate: every task at three trials; fails when the run's pass rate is under the bar (app/eval/run.py BAR)
	$(PY) -m app.eval --trials 3

assistant-serve:     # the conversation service, on 127.0.0.1:8010; the panel reaches it through Vite's proxy
	$(PY) -m uvicorn app.assistant.service:app --host 127.0.0.1 --port 8010

mcp-serve:           # the MCP server, on 127.0.0.1:8020/mcp; the assistant reaches it when LORE_MCP_URL is set
	$(PY) -m app.mcp_server

api-serve:           # the HTTP API for the UI, on 127.0.0.1:8030; the panel reaches it through Vite's proxy
	$(PY) -m app.api

slack-serve:         # Lore in Slack: Socket Mode out to Slack, questions forwarded to the conversation service (LORE_ASSISTANT_URL)
	$(PY) -m app.channels.slack

vm-install:          # the five processes as systemd units on this VM, started on boot (deploy/vm); rerun after editing a unit
	sudo cp deploy/vm/lore-app-*.service deploy/vm/lore-app.target /etc/systemd/system/
	sudo systemctl daemon-reload
	sudo systemctl enable lore-app.target lore-app-mcp lore-app-api lore-app-assistant lore-app-slack lore-app-ui

ui:
	cd ui && npm install --no-audit --no-fund && npm run build

ui-dev:
	cd ui && npm install --no-audit --no-fund && npm run dev

lint:
	cd engine && ../$(PY) -m ruff check lore tests

test: lint
	cd engine && LORE_STORE=local ../$(PY) -m pytest -q

test-lake:
	cd engine && LORE_STORE=s3 ../$(PY) -m pytest -q

ping:
	$(LORE) ping

web:
	cd web && npm run build

serve: web
	$(LORE) serve

upload-lake:
	$(LORE) upload-lake

# Lore in a box (deploy/box): the two images with the stores Lore brings, settings in deploy/box/lore.env.
BOX := docker compose --project-directory deploy/box --env-file deploy/box/lore.env

box-build:
	$(BOX) build

box-up: box-build
	$(BOX) up -d --wait

box-down:
	$(BOX) down

box-reset:           # stops it and drops the graph and the records
	$(BOX) down -v

box-config:          # every setting in effect, with the secrets hidden
	$(BOX) config
