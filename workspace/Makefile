PYTHON ?= python

.PHONY: test clean

test:
	$(PYTHON) run_tests.py

clean:
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
	rm -rf build dist src/*.egg-info
