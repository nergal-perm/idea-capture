.DEFAULT_GOAL := help

.PHONY: help install-omarchy-plugin validate-omarchy-plugin

help:
	@printf '%s\n' 'install-omarchy-plugin   Install the Omarchy plugin, Agent Factory, and its user timer' \
		'validate-omarchy-plugin  Validate the Omarchy plugin manifest and entry points'

install-omarchy-plugin:
	python3 scripts/install-omarchy-plugin.py apps/omarchy tools/agent-factory

validate-omarchy-plugin:
	omarchy plugin validate apps/omarchy
