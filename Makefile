# Aurora Media Engine — all targets are convenience wrappers.

PREFIX ?= /usr/local
DESTDIR ?=
VERSION ?= 1.1.0
ENGINE ?= ./aurora-core
PROBE ?= ./aurora-probe
PYTHON ?= python3

.PHONY: all check test doctor install dist clean

all: check

check:
	$(PYTHON) -m py_compile aurora
	sh -n install.sh scripts/package.sh
	./aurora --version
	./aurora presets >/dev/null

test: check
	@test -x "$(ENGINE)" || { echo "set ENGINE=/path/to/aurora-core (or place it in the repo root)"; exit 2; }
	@test -x "$(PROBE)" || { echo "set PROBE=/path/to/aurora-probe"; exit 2; }
	./tests/cli-contract.sh --cli ./aurora --engine "$(ENGINE)" --probe "$(PROBE)" --brand
	./tests/e2e.sh --engine "$(ENGINE)" --probe "$(PROBE)" --brand
	AURORA_CORE="$(ENGINE)" AURORA_PROBE="$(PROBE)" $(PYTHON) -m unittest discover -s tests -p 'test_*.py'

doctor:
	./aurora doctor

install:
	./install.sh --prefix "$(DESTDIR)$(PREFIX)"

dist:
	VERSION="$(VERSION)" ./scripts/package.sh

clean:
	rm -rf dist __pycache__ tests/__pycache__
