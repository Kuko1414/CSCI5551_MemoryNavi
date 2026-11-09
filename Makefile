LAYOUT ?= complete_apartment
PROFILE ?= qwen36_35b

.PHONY: bootstrap build up robot-up stop status test sensors model-start model-stop model-status venv test-local api-start api-stop api-status api-check package-client
bootstrap:
	python3 scripts/bootstrap.py
build:
	python3 scripts/project.py build
up:
	python3 scripts/project.py up --layout $(LAYOUT) --profile $(PROFILE)
robot-up:
	python3 scripts/project.py up --layout $(LAYOUT) --robot-only
stop:
	python3 scripts/project.py stop
status:
	python3 scripts/project.py status
test:
	python3 scripts/inside.py env PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest /project/tests -q
sensors:
	python3 scripts/inside.py python3 /project/scripts/check_stack.py
model-start:
	python3 scripts/model_service.py start
model-stop:
	python3 scripts/model_service.py stop
model-status:
	python3 scripts/model_service.py status
venv:
	python3 -m venv .venv
	.venv/bin/python -m pip install -r requirements.lock.txt
test-local:
	.venv/bin/python -m pytest tests clients/tests -q
api-start:
	.venv/bin/python scripts/team_api.py start
api-stop:
	.venv/bin/python scripts/team_api.py stop
api-status:
	.venv/bin/python scripts/team_api.py status
api-check:
	.venv/bin/python -m clients.qwen_client --models
package-client:
	.venv/bin/python scripts/package_client.py
