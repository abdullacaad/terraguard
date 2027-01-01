SHELL := /bin/bash
ENVS := dev staging prod

.PHONY: help up down fmt fmt-check validate lint security plan-dev apply-dev destroy-dev

help:
	@echo "Targets: up down fmt fmt-check validate lint security plan-dev apply-dev destroy-dev"

up:
	docker compose up -d --wait

down:
	docker compose down

fmt:
	terraform fmt -recursive

fmt-check:
	terraform fmt -recursive -check -diff

validate:
	@set -e; for e in $(ENVS); do \
		echo "==> $$e"; \
		terraform -chdir=environments/$$e init -backend=false -input=false >/dev/null; \
		terraform -chdir=environments/$$e validate; \
	done

lint:
	@set -e; for e in $(ENVS); do \
		echo "==> $$e"; \
		tflint --chdir=environments/$$e --config="$(CURDIR)/.tflint.hcl"; \
	done

security:
	checkov --config-file .checkov.yaml

plan-dev:
	terraform -chdir=environments/dev init -input=false
	terraform -chdir=environments/dev plan -input=false -out=tfplan

apply-dev: plan-dev
	terraform -chdir=environments/dev apply -input=false tfplan

destroy-dev:
	terraform -chdir=environments/dev destroy
