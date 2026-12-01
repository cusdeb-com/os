REPO_DIR := $(CURDIR)
PACKAGE_DIR ?= .xembed-build/packages
DOCKER ?= docker
BUILD_IMAGE ?= cdex-xembed-buildenv:trixie

.PHONY: all build image
all: build

build: image
	$(DOCKER) run --rm \
		--mount "type=bind,src=$(REPO_DIR),dst=/workspace" \
		--user "$$(id -u):$$(id -g)" \
		--workdir /workspace \
		--env "PACKAGE_DIR=$(PACKAGE_DIR)" \
		"$(BUILD_IMAGE)" sh -ec 'dh_clean; fakeroot debian/rules binary; dh_clean'

image:
	$(DOCKER) build --network=host --tag "$(BUILD_IMAGE)" \
		--file "$(REPO_DIR)/Dockerfile" "$(REPO_DIR)"
