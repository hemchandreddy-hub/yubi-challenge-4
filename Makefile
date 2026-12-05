DOCKER_IMAGE ?= yubi-auditor:1.0.0
PYTHON ?= python3

.PHONY: build test run bench-large local clean

build:
	docker build -t $(DOCKER_IMAGE) .

test:
	docker run --rm $(DOCKER_IMAGE) pytest -v

run: build
	docker run --rm $(DOCKER_IMAGE) pytest -v
	docker run --rm $(DOCKER_IMAGE) python -m src.cli --num-calls 300 --workers 2
	docker run --rm $(DOCKER_IMAGE) python -m tests.perf.benchmark --num-calls 3000 --api-calls 100 --workers 2

bench-large: build
	docker run --rm $(DOCKER_IMAGE) python -m src.cli --num-calls 20000 --workers 4

local:
	PYTHONPATH=. $(PYTHON) -m pytest -v
	PYTHONPATH=. $(PYTHON) -m src.cli --num-calls 300 --workers 2
	PYTHONPATH=. $(PYTHON) -m tests.perf.benchmark --num-calls 3000 --api-calls 100 --workers 2

clean:
	rm -rf data .pytest_cache .hypothesis
	find . -name "__pycache__" -type d -exec rm -rf {} +
