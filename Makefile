.DEFAULT_GOAL := test
.NOTPARALLEL:
.PHONY: wifi-kernel vm-wifi vm-wifi-tailnet reference-dt tail-builder vm-tailnet verify-kernel usb-kernel vm-usb pstore runtime-test provider-test test builder lint health dtb kernel initramfs early bootstrap rootfs clients vm vm-clients

test:
	python3 -m unittest discover -s tests -v

.PHONY: test-builder
test-builder:
	tools/builder python3 -m unittest discover -s tests -v

builder:
	docker build --tag r8q-lab:trixie buildenv

lint:
	tools/builder shellcheck tools/phone-qrtr tools/phone-workload tools/phone-console tools/phone-hub config/phone/hub config/phone/phone-supabase config/phone/90-r8q-hub.sh config/phone/r8q-trial config/phone/r8q-power
	tools/builder bash -c 'shellcheck tools/builder tools/kona-{build,make} tools/rescue-{build,make} tools/phone-{root,clients,sources} kernel/r8q-{gadget,init,root} config/phone/r8q-{users,admin,radio} tools/kernel tools/kernel-release tools/verify-kernel tools/verify-regdb tools/fetch-reference tools/lineage-dt tools/fetch tools/health tools/headless-dtb tools/initramfs kernel/init tests/*.sh tools/bootstrap tools/clients tools/pack-* lab/bootstrap lab/seed lab/guest/install lab/guest/end lab/handset-runtime lab/pstore-init tools/pstore tools/timer-reset lab/timer-init tools/early-usb lab/early-usb-init lab/guest/usb-test lab/guest/usb-networkd lab/guest/peer-ssh tools/tail-builder lab/guest/tailnet-test lab/guest/wifi-setup lab/guest/wifi-test lab/guest/wifi-tunnel lab/guest/session-test tools/test-bindings src/bindings src/idle lab/bindings-init tools/test-ufs src/ufs lab/ufs-init'

verify-kernel:
	tools/verify-kernel

.PHONY: verify-releases
verify-releases:
	tools/fetch server
	tools/fetch clients
	python3 tools/verify_releases.py

health:
	tools/builder tools/health

dtb:
	tools/fetch kernel
	tools/builder tools/kernel --dtb-only
	tools/builder tools/headless-dtb

kernel:
	tools/fetch kernel
	tools/builder tools/kernel
	tools/builder tools/headless-dtb

.PHONY: board-kernel board-audit board-early vm-board-clients
board-kernel:
	tools/fetch kernel
	tools/builder tools/kernel --board-lab
	tools/builder tools/headless-dtb --board-lab
	$(MAKE) board-audit

board-audit:
	tools/builder bash -ec 'cd /work/board-kernel; sha256sum -c SHA256SUMS headless.sha256; \
		/repo/tests/board-kernel.sh .; /repo/tests/headless.sh sm8250-samsung-r8q-headless.dtb; \
		python3 /repo/tools/driver_audit.py'

board-early: board-audit initramfs
	tools/builder python3 lab/vm.py board-early

.PHONY: schema-builder board-schemas
schema-builder:
	docker build --pull=false -f buildenv/schema.Dockerfile -t r8q-schema:trixie buildenv

board-schemas: board-audit
	tools/fetch schemas
	tools/builder --schemas python3 tools/board_schemas.py

.PHONY: board-idle
board-idle: board-audit
	tools/builder bash -ec 'for ref in /work/{reference,aucb}/candidate-{03,06}.dtb; do \
		/repo/tests/idle.sh /work/board-kernel/sm8250-samsung-r8q-headless.dtb "$$ref"; \
	done; /repo/tests/idle-negative.sh'

.PHONY: board-ufs
board-ufs: board-audit
	tools/builder bash -ec '/repo/tests/ufs-wiring.sh /work/board-kernel/sm8250-samsung-r8q-headless.dtb board; \
		for ref in /work/{reference,aucb}/candidate-{03,06}.dtb; do \
		/repo/tests/ufs-wiring.sh "$$ref" downstream; done; /repo/tests/ufs-wiring-negative.sh'

.PHONY: board-sensors
board-sensors: board-audit
	tools/builder bash -ec 'python3 tools/charge_sensors.py /work/board-kernel/sm8250-samsung-r8q-headless.dtb \
		/work/{reference,aucb}/candidate-{03,06}.dtb; bash tests/charge-sensors-negative.sh'

.PHONY: vm-handoff
vm-handoff: board-audit initramfs
	tools/builder python3 lab/handoff.py

.PHONY: vm-bindings
vm-bindings: board-audit initramfs
	tools/builder tools/test-bindings

vm-board-clients: board-audit health clients
	tools/fetch server
	tools/builder python3 lab/acceptance.py --clients --board --minutes "$(MINUTES)"

reference-dt:
	tools/fetch-reference
	tools/builder tools/lineage-dt

.PHONY: downstream-history
downstream-history: reference-dt
	tools/fetch-reference aucb
	tools/builder tools/lineage-dt aucb
	tools/builder python3 tools/reference_delta.py

wifi-kernel:
	tools/fetch kernel
	tools/builder tools/kernel --wifi-lab

usb-kernel:
	tools/fetch kernel
	tools/builder tools/kernel --usb-lab

.PHONY: verify-regdb
verify-regdb:
	tools/fetch regdb
	tools/builder tools/verify-regdb

.PHONY: vm-wifi-clock
vm-wifi-clock: health verify-regdb
	tools/fetch server
	tools/builder python3 lab/acceptance.py --wifi-clock

vm-wifi: health verify-regdb
	tools/fetch server
	tools/builder python3 lab/acceptance.py --wifi

vm-usb: health
	tools/fetch server
	tools/builder python3 lab/acceptance.py --usb

tail-builder:
	tools/tail-builder

vm-wifi-tailnet: health verify-regdb tail-builder
	tools/fetch server
	tools/builder python3 lab/acceptance.py --wifi-tailnet

vm-tailnet: health tail-builder
	tools/fetch server
	tools/builder python3 lab/acceptance.py --tailnet

initramfs: health
	tools/fetch kernel
	tools/builder tools/initramfs

early: initramfs
	tools/builder python3 lab/vm.py early

.PHONY: early-usb
early-usb: initramfs
	tools/builder tools/early-usb

pstore: initramfs
	tools/builder tools/pstore

.PHONY: ufs-kernel vm-ufs
ufs-kernel:
	tools/fetch kernel
	tools/builder tools/kernel --ufs-lab

vm-ufs: initramfs
	tools/builder tools/test-ufs

.PHONY: timer-kernel vm-timer-reset
timer-kernel:
	tools/fetch kernel
	tools/builder tools/kernel --timer-lab

vm-timer-reset: initramfs
	tools/builder tools/timer-reset

bootstrap:
	tools/bootstrap
	tools/builder fakeroot tools/pack-base

rootfs: bootstrap
	tools/builder python3 lab/vm.py bootstrap

clients:
	tools/fetch clients
	tools/clients

MINUTES ?= 0
vm: health
	tools/fetch server
	tools/builder python3 lab/acceptance.py --minutes "$(MINUTES)"

.PHONY: vm-native vm-python
vm-native: board-audit health
	tools/fetch server
	python3 tools/native_packages.py --fetch
	tools/builder python3 lab/native.py native

vm-python: board-audit health
	tools/fetch server
	python3 tools/native_packages.py --python --fetch
	tools/builder python3 lab/native.py python

.PHONY: vm-workspace
vm-workspace: board-audit health clients
	tools/fetch server
	tools/builder python3 lab/workspace.py

.PHONY: vm-watchdog
vm-watchdog: board-audit health clients
	tools/fetch server
	tools/builder python3 lab/native.py watchdog

.PHONY: vm-interrupt
vm-interrupt: board-audit health
	tools/fetch server
	tools/builder python3 lab/interruption.py

.PHONY: vm-restore
vm-restore: health
	tools/fetch server
	tools/builder python3 lab/restore.py

vm-clients: health clients
	tools/fetch server
	tools/builder python3 lab/acceptance.py --clients --minutes "$(MINUTES)"

runtime-test provider-test: clients
	tools/bootstrap
	tools/fetch server
	python3 tools/handset_runtime.py $(if $(filter provider-test,$@),--providers)

.PHONY: memory-map
memory-map:
	tools/builder sh -ec 'tests/headless.sh /work/kernel/sm8250-samsung-r8q-headless.dtb; tests/reference.sh /work/reference; python3 tests/test_memory_map.py; python3 tools/memory_map.py'

.PHONY: check-board
check-board: memory-map
	tools/builder sh -ec 'tests/reference-negative.sh /work/reference; python3 tests/thermal.py /work/kernel/sm8250-samsung-r8q-headless.dtb; tests/thermal-negative.sh /work/kernel/sm8250-samsung-r8q-headless.dtb'
	tools/builder python3 tests/dtbo.py
	tools/builder python3 tests/boot.py
	tools/builder python3 tests/stock_map.py
	tools/builder python3 -m unittest discover -s tests -p 'test_stock*.py'
	tools/builder python3 -m unittest discover -s tests -p test_inspect_pit.py

.PHONY: verify-artifacts
verify-artifacts:
	tools/builder sh -ec 'cd /work; sha256sum --check --strict /repo/lab/reproduction.sha256'
