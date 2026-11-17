PY := .venv/bin/python
LORE := .venv/bin/lore

.PHONY: test-lake upload-lake setup test serve web ping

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

web:
	cd web && npm run build

serve: web
	$(LORE) serve

upload-lake:
	$(LORE) upload-lake
