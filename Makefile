.PHONY: test

test:
	@set -eu; \
	version=$$(python3 -c 'import json, urllib.request; print(json.load(urllib.request.urlopen("https://pypi.org/pypi/homeassistant/json", timeout=20))["info"]["version"])'); \
	echo "Testing Home Assistant Core $$version"; \
	if [ ! -x .venv-stable/bin/python ]; then uv venv --python 3.14 .venv-stable; fi; \
	uv pip install --quiet --python .venv-stable/bin/python "homeassistant==$$version" pytest; \
	.venv-stable/bin/python -m pytest -q
