# Idea Capture for Omarchy

The plugin provides a text capture form with an optional category. It passes the text on standard input to `agent-factory capture`, with `--category` when a category is selected. The form runs the Agent Factory CLI bundled with its installed release. The form clears the draft and closes on success. A failed send keeps the draft in the form.

Open the plugin through the [menu entry](menu-entry.json) or from the shell:

```sh
omarchy-shell shell summon eugene.daily-capture '{}'
```

Install or update the plugin from the repository root:

```sh
make install-omarchy-plugin
```

The installer publishes the plugin and [Agent Factory CLI](../../tools/agent-factory/README.md) as one release under `$XDG_CONFIG_HOME/omarchy` or `~/.config/omarchy`. It updates `~/.local/bin/agent-factory`, installs the systemd user units, and enables and starts the timer that polls for tickets every minute. Run the installer from a session with a running systemd user manager. It keeps the same plugin ID and requests a shell rescan. An update saves the previous entry outside the scanned directory and prints its location. The existing menu and keybindings continue to target the same ID.

Run `make validate-omarchy-plugin` to check the manifest and entry points. Run `make` to list available commands.

The plans and specifications under `docs/superpowers/` describe earlier plugin designs.
