# Agent Factory

`agent-factory capture [--category TYPE]` reads UTF-8 from standard input, prints the path of the saved ticket, and starts background title generation. Tickets default to `$XDG_STATE_HOME/agent-factory/tickets` or `~/.local/state/agent-factory/tickets`. `agent-factory poll` picks up tickets after a restart. `agent-factory review` opens a selected result in an editor.

Run `make install-omarchy-plugin` from the repository root to install the CLI alongside the Omarchy plugin and update `~/.local/bin/agent-factory`. The CLI requires Python 3.11 or newer. Optional research uses Bubblewrap, user systemd, and a configured Codex CLI or compatible command.

Set local configuration in `$XDG_CONFIG_HOME/agent-factory/config.toml` (normally `~/.config/agent-factory/config.toml`) or through `AGENT_FACTORY_CONFIG`.

```toml
tickets = "/absolute/path/to/tickets"
editor = "nvim"
title_codex = "/absolute/path/to/codex"

[research]
wrapper = "structured-json"
agent = "codex"
vault = "/absolute/path/to/PersonalOS"
codex = "/absolute/path/to/codex"
codex_home = "/absolute/path/to/dedicated-codex-home"
# instruction = "/absolute/path/to/research.md"
```

Keep the ticket directory, vault, and dedicated Codex home separate. Research reads tickets and vault notes through Bubblewrap and writes a structured result that Agent Factory validates before updating the ticket. The default instruction ships alongside the CLI. The combined installer copies the [systemd user unit files](systemd/) to `$XDG_CONFIG_HOME/systemd/user` (normally `~/.config/systemd/user`), reloads the user manager, and enables and starts `agent-factory.timer`. The timer calls `poll` once a minute. Check it with `systemctl --user status agent-factory.timer`.

Run the CLI checks from the repository root:

```sh
python3 -m unittest discover -s tools/agent-factory/tests -v
```
