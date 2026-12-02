PREFIX ?= $(HOME)/.local

.PHONY: help test install doctor

help:
	@echo "make test      run the end-to-end suite (needs lib/aurora/aurora-core)"
	@echo "make install   install to PREFIX (default: ~/.local)"
	@echo "make doctor    check the engine and codecs"

test:
	python3 -m unittest discover -s tests -v

install:
	PREFIX=$(PREFIX) sh install.sh

doctor:
	./bin/aurora doctor
