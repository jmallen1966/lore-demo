PY := .venv/bin/python
LORE := .venv/bin/lore

.PHONY: test-lake upload-lake setup lint test serve web ping

setup:
	test -d .venv || python3 -m venv .venv
	.venv/bin/pip install -q --upgrade pip
	.venv/bin/pip install -q -e 'engine[dev,lake]'
	cd web && npm install --no-audit --no-fund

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
