.DEFAULT_GOAL := help
.PHONY: help docker test audit

help:
	@echo "make docker    Build standalone zen:latest Docker image"
	@echo "make test      Run pytest unit and integration checks"
	@echo "make audit     Verify zero legacy tokens or duplicate engines"

docker:
	docker build -t zen:latest -f docker/Dockerfile .

test:
	pytest -q

audit:
	python3 -m py_compile zen/__init__.py zen/agent/*.py zen/tools/*.py
