"""Install the Idea Capture overlay and its matching Agent Factory CLI."""

import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

PLUGIN_ID = "eugene.daily-capture"
PLUGIN_FILES = ("manifest.json", "Capture.qml", "Capture.js")
FACTORY_FILES = ("agent-factory", "research.md")


def find_previous_plugin(plugins: Path) -> Path | None:
    previous = None
    for entry in plugins.iterdir():
        try:
            manifest = json.loads((entry / "manifest.json").read_text())
        except (FileNotFoundError, NotADirectoryError, ValueError):
            continue
        if isinstance(manifest, dict) and manifest.get("id") == PLUGIN_ID:
            if previous:
                raise RuntimeError(f"Multiple installed entries use {PLUGIN_ID}: {previous.name}, {entry.name}")
            previous = entry
    return previous


def update_cli_link(executable: Path, cli_link: Path, release_dir: Path) -> None:
    cli_link.parent.mkdir(parents=True, exist_ok=True)
    if cli_link.is_symlink() and cli_link.resolve() == executable:
        return
    if cli_link.exists() or cli_link.is_symlink():
        backup = release_dir / "previous-agent-factory"
        shutil.copy2(cli_link, backup, follow_symlinks=False)
    with tempfile.TemporaryDirectory(prefix=".agent-factory-", dir=cli_link.parent) as folder:
        pending = Path(folder) / cli_link.name
        pending.symlink_to(executable)
        pending.replace(cli_link)


def install(source: Path, factory: Path, config_dir: Path, cli_link: Path) -> None:
    plugins = config_dir / "plugins"
    plugins.mkdir(parents=True, exist_ok=True)
    inputs = {name: source / name for name in PLUGIN_FILES}
    inputs.update({name: factory / name for name in FACTORY_FILES})
    with (config_dir / ".idea-capture-install.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        previous = find_previous_plugin(plugins)
        if (
            previous
            and previous.is_symlink()
            and cli_link.is_symlink()
            and cli_link.resolve() == previous.resolve() / "agent-factory"
            and os.access(previous / "agent-factory", os.X_OK)
            and all(
                (previous / name).is_file()
                and (previous / name).read_bytes() == path.read_bytes()
                for name, path in inputs.items()
            )
        ):
            print(f"Already installed: {previous}")
            return
        install_release(inputs, plugins, previous, cli_link)


def install_release(inputs: dict[str, Path], plugins: Path, previous: Path | None, cli_link: Path) -> None:
    # Each release gets a fresh Quickshell URL. Keep its files available for
    # processes launched from this release even after a later update.
    staging = Path(tempfile.mkdtemp(prefix="idea-capture-install-", dir=plugins.parent))
    release = staging / "release"
    destination = plugins / staging.name
    backup = staging / "previous-entry"
    try:
        release.mkdir()
        for name, path in inputs.items():
            shutil.copyfile(path, release / name)
        executable = release / "agent-factory"
        executable.chmod(0o755)
        subprocess.run([executable, "capture", "--help"], check=True, stdout=subprocess.DEVNULL)
        subprocess.run(["omarchy", "plugin", "validate", str(release)], check=True)
        if json.loads((release / "manifest.json").read_text()).get("id") != PLUGIN_ID:
            raise RuntimeError(f"Source manifest must use {PLUGIN_ID}")
        if previous:
            previous.rename(backup)
        try:
            destination.symlink_to(release, target_is_directory=True)
            try:
                update_cli_link(executable, cli_link, staging)
            except OSError:
                destination.unlink()
                raise
        except OSError:
            if previous:
                backup.rename(previous)
            raise
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError):
        if not destination.is_symlink() and not (backup.exists() or backup.is_symlink()):
            shutil.rmtree(staging)
        raise

    print(f"Installed: {destination}")
    print(f"Agent Factory: {cli_link} -> {executable}")
    if previous:
        print(f"Previous plugin entry ({previous.name}): {backup}")


def main() -> int:
    config_home = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config").resolve()
    try:
        install(Path(sys.argv[1]), Path(sys.argv[2]), config_home / "omarchy", Path.home() / ".local/bin/agent-factory")
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Omarchy plugin installation failed: {error}", file=sys.stderr)
        return 1

    shell = shutil.which("omarchy-shell")
    if not shell or subprocess.run([shell, "shell", "rescanPlugins"]).returncode:
        print("Plugin installed on disk. Omarchy will discover it when the shell next starts or rescans.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
