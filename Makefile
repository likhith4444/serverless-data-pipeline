.PHONY: install test lint format plan deploy destroy

install:
	pip install -r requirements-dev.txt

test:
	pytest --cov=pipeline --cov-report=term-missing

lint:
	ruff check .
	ruff format --check .
	terraform -chdir=infra fmt -check -recursive

format:
	ruff check --fix .
	ruff format .
	terraform -chdir=infra fmt -recursive

plan:
	terraform -chdir=infra init
	terraform -chdir=infra plan

deploy:
	terraform -chdir=infra init
	terraform -chdir=infra apply

destroy:
	terraform -chdir=infra destroy
