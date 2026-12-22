.DEFAULT_GOAL := test
.NOTPARALLEL:
.PHONY: test builder lint health dtb kernel

test:
	python3 -m unittest discover -s tests -v

builder:
	docker build --tag r8q-lab:trixie buildenv

lint:
	tools/builder bash -c 'shellcheck tools/builder tools/kernel tools/fetch tools/health tests/*.sh'

health:
	tools/builder tools/health

dtb:
	tools/fetch kernel
	tools/builder tools/kernel --dtb-only

kernel:
	tools/fetch kernel
	tools/builder tools/kernel
