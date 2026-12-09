PY ?= python
export PYTHONPATH := src

.PHONY: setup auto check api run morning verify privacy opsec doctor bootstrap test lint docs tasks detect repair db multi

setup:
	$(PY) -m pip install -e ".[dev,tools]"

repair:
	$(PY) -m sportrun.cli repair --yes

detect:
	$(PY) -m sportrun.cli detect

db:
	$(PY) -m sportrun.cli db info

multi:
	$(PY) -m sportrun.cli multi --dry-run

auto:
	$(PY) -m sportrun.cli

check:
	$(PY) -m sportrun.cli run --check

api:
	$(PY) -m sportrun.cli api --smoke

run:
	$(PY) -m sportrun.cli run --run --campus shangchuan

morning:
	$(PY) -m sportrun.cli morning --watch

verify:
	$(PY) -m sportrun.cli verify --compare

privacy:
	$(PY) -m sportrun.cli privacy --check

opsec:
	$(PY) -m sportrun.cli opsec --check

doctor:
	$(PY) -m sportrun.cli doctor

bootstrap:
	$(PY) -m sportrun.cli bootstrap

test:
	$(PY) -m pytest

lint:
	$(PY) -m ruff check src tests

docs:
	$(PY) tools/gen_api_doc.py

tasks:
	pwsh -NoProfile -File scripts/install_tasks.ps1
