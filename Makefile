.PHONY: setup up demo stop

setup:
	python3.12 -m venv .venv
	.venv/bin/python -m pip install -r requirements.txt
	docker build -t memorynavi-course:humble .

up:
	python3 scripts/project.py up

demo:
	.venv/bin/python src/main.py

stop:
	python3 scripts/project.py stop
