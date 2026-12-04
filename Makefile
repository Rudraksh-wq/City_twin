.PHONY: setup dev demo test lint

setup:
	npm install
	npm run setup

dev:
	npm run dev

test:
	npm run test

lint:
	npm run lint

demo:
	uv run python scripts/run_demo.py
