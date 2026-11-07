LAYOUT ?= layout_a
PROFILE ?= existing_flash

.PHONY: bootstrap build up stop status test sensors
bootstrap:
	python3 scripts/bootstrap.py
build:
	python3 scripts/project.py build
up:
	python3 scripts/project.py up --layout $(LAYOUT) --profile $(PROFILE)
stop:
	python3 scripts/project.py stop
status:
	python3 scripts/project.py status
test:
	python3 scripts/inside.py env PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest /project/tests -q
sensors:
	python3 scripts/inside.py python3 /project/scripts/check_stack.py
