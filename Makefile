PY := .venv/bin/python
LORE := .venv/bin/lore

.PHONY: extract test-lake upload-lake setup test generate validate baseline patterns precompute reset-demo serve web cleanup-managed demo-check ping

setup:
	test -d .venv || python3 -m venv .venv
	.venv/bin/pip install -q --upgrade pip
	.venv/bin/pip install -q -e 'engine[dev,lake]'
	cd web && npm install --no-audit --no-fund

test:
	cd engine && LORE_STORE=local ../$(PY) -m pytest -q

test-lake:
	cd engine && LORE_STORE=s3 ../$(PY) -m pytest -q

ping:
	$(LORE) ping

generate:
	$(LORE) generate

validate:
	$(LORE) validate

baseline:
	$(LORE) replay --split working --condition baseline

patterns:
	$(LORE) patterns

precompute:
	$(LORE) precompute

reset-demo:
	$(LORE) reset-demo

web:
	cd web && npm run build

serve: web
	$(LORE) serve

demo-check:
	$(PY) scripts/demo_check.py

cleanup-managed:
	$(LORE) cleanup-managed

upload-lake:
	$(LORE) upload-lake

extract:
	$(LORE) extract
