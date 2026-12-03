# Encounter Loot Prep
#
# 100% Docker-based: the host only needs docker and make.
# Source is bind-mounted, so code and data edits apply without a rebuild
# (restart `make serve` after editing data files; data loads at startup).
# `make serve` imports the source sheets at run time and keeps the last good import in .cache/.
# Rebuild (make build) only when requirements change.

.PHONY: help build build-browser serve stop test test-unit test-browser import-equipment import-loot shell clean

DOCKER_IMAGE = encounter-loot
BROWSER_IMAGE = encounter-loot-browser
CONTAINER_NAME = encounter-loot
PORT ?= 8040
VARLYN_REPO ?= $(CURDIR)/../dnd
RUN = docker run --rm -v $(CURDIR):/app -w /app
VERSION := $(shell git describe --tags --always --dirty 2>/dev/null || echo dev)

help:
	@echo "Encounter Loot Prep (Docker-based)"
	@echo ""
	@echo "  make serve         - Run the app at http://localhost:$(PORT) with auto-reload and run-time import"
	@echo "  make stop          - Stop the running app container"
	@echo "  make test          - Run all tests (unit/API + browser)"
	@echo "  make test-unit     - Run unit and API tests only (fast)"
	@echo "  make test-browser  - Run Playwright browser tests only"
	@echo "  make import-equipment - Re-import items from the Varlyn equipment sheet"
	@echo "  make import-loot   - Re-import the loot generator sheets (pockets, loot, magic, quirks, wonder)"
	@echo "  make build         - Build the app Docker image"
	@echo "  make shell         - Open a shell in the app container"
	@echo "  make clean         - Stop the container and remove the images"

build:
	docker build --target app --build-arg APP_VERSION=$(VERSION) -t $(DOCKER_IMAGE) .

build-browser:
	docker build --target browser -t $(BROWSER_IMAGE) .

serve: build stop
	@echo "Serving at http://localhost:$(PORT)"
	$(RUN) --init --name $(CONTAINER_NAME) -p $(PORT):8000 \
		-e IMPORT_AT_RUNTIME=1 -e IMPORT_CACHE_DIR=/app/.cache -e APP_VERSION=$(VERSION) $(DOCKER_IMAGE) \
		uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

test: test-unit test-browser

test-unit: build
	$(RUN) $(DOCKER_IMAGE) pytest --ignore=tests/browser

test-browser: build-browser
	$(RUN) --ipc=host $(BROWSER_IMAGE) pytest tests/browser

import-equipment: build
	$(RUN) -v $(VARLYN_REPO):/varlyn:ro $(DOCKER_IMAGE) python tools/import_equipment.py

import-loot: build
	$(RUN) $(DOCKER_IMAGE) python tools/import_loot.py

# Waits until the container is gone too (--rm removes it just after it stops), so serve can reuse the name.
stop:
	@docker stop $(CONTAINER_NAME) >/dev/null 2>&1 && echo "Stopped $(CONTAINER_NAME)" || true
	@while docker inspect --type container $(CONTAINER_NAME) >/dev/null 2>&1; do sleep 0.2; done

shell: build
	$(RUN) -it $(DOCKER_IMAGE) bash

clean: stop
	-docker rmi $(DOCKER_IMAGE) $(BROWSER_IMAGE) 2>/dev/null
