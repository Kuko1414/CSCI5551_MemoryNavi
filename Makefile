UV ?= uv
QWEN_UNIT = csci5551-qwen36.service

.PHONY: bootstrap venv build up robot-up evaluation stop status sensors test test-local test-ros model-start model-stop model-status

bootstrap:
	python3 scripts/bootstrap.py

venv:
	$(UV) sync --locked

build:
	python3 scripts/project.py build

up robot-up:
	python3 scripts/project.py up

evaluation:
	python3 scripts/project.py evaluation

stop:
	python3 scripts/project.py stop

status:
	python3 scripts/project.py status

sensors:
	python3 scripts/inside.py python3 /project/scripts/check_stack.py

test: test-local test-ros

test-local:
	.venv/bin/python -m pytest -q tests

test-ros:
	python3 scripts/inside.py env PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest -q \
		tests/test_observation_headers.py tests/test_spatial_export_geometry.py \
		tests/test_spatial_memory.py tests/test_official_apartment.py

model-start:
	systemctl --user start $(QWEN_UNIT)

model-stop:
	systemctl --user stop $(QWEN_UNIT)

model-status:
	systemctl --user --no-pager status $(QWEN_UNIT)
