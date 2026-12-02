import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

CLI = Path(__file__).resolve().parents[1] / "agent-factory"


class CycleTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.tickets = self.root / "tickets"
        self.env = os.environ | {
            "XDG_STATE_HOME": str(self.root),
            "AGENT_FACTORY_CONFIG": str(self.root / "config.toml"),
        }
        self.tickets.mkdir()
        (self.root / "config.toml").write_text(f'tickets = "{self.tickets}"\ntitle_codex = "/bin/false"\n')

        if os.environ.get("FACTORY_TEST_SYSTEMD") != "1":
            systemd_run = self.root / "systemd-run"
            systemd_run.write_text("""#!/usr/bin/env python3
import subprocess
import sys

assert "--no-block" in sys.argv
subprocess.Popen(sys.argv[-3:], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                 stderr=subprocess.DEVNULL, start_new_session=True)
""")
            systemd_run.chmod(0o700)
            self.env["PATH"] = str(self.root) + os.pathsep + os.environ["PATH"]

    def cli(self, *args, input=None):
        return subprocess.run([CLI, *args], input=input, text=True, capture_output=True,
                              env=self.env, check=True, timeout=3)

    def test_capture_preserves_source_and_falls_back_to_first_five_words(self):
        source = "  Первая вторая третья четвёртая пятая шестая\n\n---\n"
        ticket = Path(self.cli("capture", input=source).stdout.strip())
        self.assertEqual(ticket.parent, self.tickets)
        for _ in range(100):
            content = ticket.read_text()
            if 'status: "ready-for-agent"' in content:
                break
            time.sleep(.02)
        self.assertIn('status: "ready-for-agent"', content)
        self.assertIn('title: "Первая вторая третья четвёртая пятая"', content)
        self.assertTrue(content.endswith(source))

    def test_slow_title_does_not_delay_capture_and_poll_skips_live_worker(self):
        title = self.root / "slow-title"
        started = self.root / "started"
        title.write_text(f'#!/bin/sh\ncat >/dev/null\ntouch "{started}"\nexec sleep 20\n')
        title.chmod(0o700)
        (self.root / "config.toml").write_text(f'tickets = "{self.tickets}"\ntitle_codex = "{title}"\n')
        ticket = Path(self.cli("capture", input="one two three four five six").stdout.strip())
        for _ in range(100):
            if started.exists():
                break
            time.sleep(.02)
        self.assertTrue(started.exists())
        self.cli("poll")
        self.assertIn('status: "pending-title"', ticket.read_text())
        for _ in range(450):
            if 'status: "ready-for-agent"' in ticket.read_text():
                break
            time.sleep(.02)
        self.assertIn('status: "ready-for-agent"', ticket.read_text())
        self.assertIn('title: "one two three four five"', ticket.read_text())

    def test_research_recovers_orphan_enforces_read_only_and_opens_selected_ticket(self):
        vault = self.root / "vault"
        vault.mkdir()
        note = vault / "existing.md"
        note.write_text("Relevant context")
        home = self.root / "codex"
        home.mkdir()
        agent = self.root / "research-codex"
        agent.write_text("""#!/usr/bin/env python3
import errno
import json
from pathlib import Path
import sys
import time

prompt = sys.stdin.read()
ticket = Path(prompt.splitlines()[0].removeprefix("Assigned ticket: "))
note = Path(prompt.splitlines()[1].removeprefix("PersonalOS: ")) / "existing.md"
assert note.read_text() == "Relevant context"
for readonly in (note, ticket):
    try:
        readonly.write_text("Must not be written")
    except OSError as error:
        assert error.errno == errno.EROFS
    else:
        raise AssertionError("Research input is writable")

output = Path(sys.argv[sys.argv.index("--output-last-message") + 1])
schema = Path(sys.argv[sys.argv.index("--output-schema") + 1])
assert len(json.loads(schema.read_text())["properties"]["result"]["anyOf"]) == 2
home = output.parent.parent
text = ticket.read_bytes()
assert b'status: "in-progress"' in text and b'outcome: ""' in text
(home / ticket.with_suffix(".started").name).touch()
deadline = time.monotonic() + 10
while not (home / "release-workers").exists():
    assert time.monotonic() < deadline
    time.sleep(.02)
if b"Unfinished research" in text:
    result = {"outcome": "completed", "recommendation_id": "missing", "options": []}
elif b"No justified change" in text:
    result = {"outcome": "no-recommendation", "checked_context": ["existing.md"],
              "explanation": "The existing note covers the idea."}
else:
    assert b"## Capture details" in text and b"Type: question" in text
    assert b"category:" not in text.split(b"\\n---\\n", 1)[0]
    result = {
        "outcome": "completed", "recommendation_id": "private-recommended",
        "options": [
            {"id": "private-alternative", "title": "Write a new note", "rationale": "Can stand alone.",
             "changes": [{"operation": "create", "path": "new.md", "proposal": "Add an explanation."}]},
            {"id": "private-recommended", "title": "Extend the existing note", "rationale": "Fits the context.",
             "changes": [{"operation": "update", "path": "existing.md", "proposal": "Add a paragraph."}]}
        ]
    }
output.write_text(json.dumps({"result": result}))

""")
        agent.chmod(0o700)
        config = self.root / "config.toml"
        config.write_text(config.read_text() + f'editor = "/bin/echo"\n[research]\nvault = "{vault}"\n'
                          f'codex_home = "{home}"\ncodex = "{agent}"\n')
        second = Path(self.cli("capture", input="Unfinished research").stdout.strip())
        first = Path(self.cli("capture", "--category", "question", input="Research this idea").stdout.strip())
        no_change = Path(self.cli("capture", input="No justified change").stdout.strip())
        for _ in range(100):
            if all('status: "ready-for-agent"' in path.read_text() for path in (first, second, no_change)):
                break
            time.sleep(.02)
        first.write_text(first.read_text().replace("ready-for-agent", "pending-title"))
        self.cli("poll")
        for _ in range(150):
            if all((home / path.with_suffix(".started").name).exists() for path in (first, second, no_change)):
                break
            time.sleep(.02)
        self.assertTrue(all((home / path.with_suffix(".started").name).exists() for path in (first, second, no_change)))
        self.assertTrue(all('status: "in-progress"' in path.read_text() for path in (first, second, no_change)))
        old_second = second.read_bytes()
        self.cli("poll")
        self.assertEqual(second.read_bytes(), old_second)

        (home / "release-workers").touch()
        for _ in range(150):
            self.cli("poll")
            if all('status: "ready-for-human"' in path.read_text() for path in (first, no_change)):
                break
            time.sleep(.02)
        self.assertIn('status: "ready-for-human"', first.read_text())
        self.assertIn("Research this idea\n\n## Capture details\n\nType: question\n\n## Research result", first.read_text())
        result = first.read_text()
        self.assertLess(result.index("Extend the existing note"), result.index("Write a new note"))
        self.assertNotIn("private-recommended", result)
        self.assertNotIn("private-alternative", result)
        self.assertIn('status: "ready-for-human"', no_change.read_text())
        self.assertIn('outcome: "no-recommendation"', no_change.read_text())
        self.assertIn("The existing note covers the idea.", no_change.read_text())
        self.assertEqual(second.read_bytes(), old_second)
        self.assertEqual(note.read_text(), "Relevant context")
        number = str(1 + sorted((first, no_change)).index(first))
        review = self.cli("review", input=number + "\n")
        self.assertIn(f"{number}. Research this idea — Рекомендация готова", review.stdout)
        self.assertIn(str(first), review.stdout)
