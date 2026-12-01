# Encounter Loot Prep
#
# 100% Docker-based: the host only needs docker and make.
# Source is bind-mounted, so code and data edits apply without a rebuild.
# Rebuild (make build) only when requirements.txt changes.

.PHONY: help build serve test shell clean

DOCKER_IMAGE = encounter-loot
CONTAINER_NAME = encounter-loot
PORT ?= 8040
RUN = docker run --rm -v $(CURDIR):/app -w /app

help:
	@echo "Encounter Loot Prep (Docker-based)"
	@echo ""
	@echo "  make serve   - Run the app at http://localhost:$(PORT) with auto-reload"
	@echo "  make test    - Run all tests"
	@echo "  make build   - Build the Docker image"
	@echo "  make shell   - Open a shell in the container"
	@echo "  make clean   - Stop the container and remove the image"

build:
	docker build -t $(DOCKER_IMAGE) .

serve: build
	@echo "Serving at http://localhost:$(PORT)"
	$(RUN) --init --name $(CONTAINER_NAME) -p $(PORT):8000 $(DOCKER_IMAGE) \
		uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

test: build
	$(RUN) $(DOCKER_IMAGE) pytest

shell: build
	$(RUN) -it $(DOCKER_IMAGE) bash

clean:
	-docker stop $(CONTAINER_NAME) 2>/dev/null
	-docker rmi $(DOCKER_IMAGE) 2>/dev/null
