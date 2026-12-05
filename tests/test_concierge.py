import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from raynsis_concierge import cli  # noqa: E402
from raynsis_concierge.hooks import guard_home_glob, memory_recall, route_prompt, session_topic  # noqa: E402


def run(module, event, env):
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.dict(os.environ, env), mock.patch("sys.stdin", io.StringIO(json.dumps(event))), redirect_stdout(out), redirect_stderr(err):
        code = module.main()
    return code, out.getvalue(), err.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.env = {"RAYNSIS_CONCIERGE_HOME": str(self.root / "hr"), "CLAUDE_CONFIG_DIR": str(self.root / "claude"), "HOME": str(self.root / "home"), "USERPROFILE": str(self.root / "home")}
        (self.root / "home").mkdir()
        (self.root / "hr").mkdir()

    def tearDown(self):
        self.tmp.cleanup()


class Route(Base):
    def test_suggests_matching_tool_and_logs_it(self):
        (self.root / "hr" / "routing.json").write_text(json.dumps([
            {"name": "invoice-chaser", "kind": "skill", "phrases": ["overdue invoice"]},
            {"name": "lawyer", "kind": "agent", "phrases": ["contract"]}]))
        code, out, _ = run(route_prompt, {"prompt": "Who has an OVERDUE   invoice this week?", "session_id": "s1"}, self.env)
        self.assertEqual(code, 0)
        self.assertIn("`invoice-chaser` (skill)", out)
        self.assertNotIn("lawyer", out)
        self.assertEqual(json.loads((self.root / "hr/log/route.jsonl").read_text().splitlines()[0])["suggested"], ["invoice-chaser"])

    def test_silent_without_match_table_or_on_slash_command(self):
        self.assertEqual(run(route_prompt, {"prompt": "hello"}, self.env)[1], "")
        (self.root / "hr" / "routing.json").write_text("not json")
        self.assertEqual(run(route_prompt, {"prompt": "contract"}, self.env)[:2], (0, ""))
        (self.root / "hr" / "routing.json").write_text(json.dumps([{"name": "x", "phrases": ["help"]}]))
        self.assertEqual(run(route_prompt, {"prompt": "/help"}, self.env)[1], "")

    def test_at_most_three_most_specific_first(self):
        table = [{"name": f"t{i}", "phrases": ["pay" + "x" * i]} for i in range(5)]
        hits = route_prompt.match("pay payx payxx payxxx payxxxx", table)
        self.assertEqual([e["name"] for e, _ in hits], ["t4", "t3", "t2"])


class Recall(Base):
    def notes(self):
        d = self.root / "claude" / "projects" / memory_recall.encode_cwd("/Users/me") / "memory"
        d.mkdir(parents=True)
        (d / "supplier_terms.md").write_text("---\nname: supplier-payment-terms\ndescription: Supplier invoices are paid on day 45\n---\nAgreed in March.")
        (d / "holiday.md").write_text("---\nname: holiday-plan\ndescription: Office closed first week of August\n---\n")
        (d / "MEMORY.md").write_text("index")
        return d

    def test_recalls_only_notes_sharing_two_words_once_per_session(self):
        self.notes()
        event = {"prompt": "When do we pay the supplier invoices?", "cwd": "/Users/me", "session_id": "s1"}
        code, out, _ = run(memory_recall, event, self.env)
        self.assertEqual(code, 0)
        self.assertIn("supplier-payment-terms", out)
        self.assertNotIn("holiday", out)
        self.assertEqual(run(memory_recall, event, self.env)[1], "")          # same session: not repeated
        self.assertIn("supplier", run(memory_recall, {**event, "session_id": "s2"}, self.env)[1])

    def test_one_shared_word_is_not_enough_and_budget_is_kept(self):
        self.notes()
        self.assertEqual(run(memory_recall, {"prompt": "Is the office open?", "cwd": "/Users/me", "session_id": "s3"}, self.env)[1], "")
        big = [({"name": "n", "description": "d" * 2000, "body": "", "file": "n.md"}, [])]
        self.assertLessEqual(len(memory_recall.render(big).splitlines()[1]), memory_recall.MAX_CHARS + len(" (n.md)"))

    def test_path_encoding_matches_claude_code(self):
        self.assertEqual(memory_recall.encode_cwd("/Users/jane.doe/my work"), "-Users-jane-doe-my-work")


class Guard(Base):
    def glob(self, tool_input, cwd=None):
        home = str((self.root / "home").resolve())
        return run(guard_home_glob, {"tool_name": "Glob", "cwd": cwd or home, "tool_input": tool_input}, self.env)

    def test_denies_search_rooted_at_home_or_above(self):
        (self.root / "home" / "work").mkdir()
        code, _, err = self.glob({"pattern": "work/**/*.md"})
        self.assertEqual(code, 2)
        self.assertIn("work", err)
        self.assertEqual(self.glob({"pattern": "**/*.md", "path": "/"})[0], 2)
        self.assertEqual(self.glob({"pattern": "~/**/notes.md"})[0], 2)

    def test_allows_search_inside_a_folder_and_other_tools(self):
        (self.root / "home" / "work").mkdir()
        self.assertEqual(self.glob({"pattern": "**/*.md", "path": str(self.root / "home" / "work")})[0], 0)
        self.assertEqual(self.glob({"pattern": "~/work/**/*.md"})[0], 0)
        self.assertEqual(run(guard_home_glob, {"tool_name": "Read", "tool_input": {}}, self.env)[0], 0)


class Topic(Base):
    def test_topic_is_three_content_words_and_survives_later_prompts(self):
        t = session_topic.topic("chase overdue invoice; the invoice is three weeks overdue")
        self.assertEqual(len(t.split()), 3)
        self.assertIn("invoice", t)
        run(session_topic, {"prompt": "chase the overdue invoice", "session_id": "abc", "cwd": "/Users/me"}, self.env)
        run(session_topic, {"prompt": "now something else entirely", "session_id": "abc", "cwd": "/Users/me"}, self.env)
        rec = json.loads((self.root / "hr/sessions/abc.json").read_text())
        self.assertEqual((rec["topic"], rec["prompts"]), ("chase overdue invoice", 2))
        self.assertEqual(session_topic.topic("???"), "untitled")


class Install(Base):
    def test_install_keeps_other_hooks_takes_backup_and_undo_restores(self):
        settings = self.root / "claude" / "settings.json"
        settings.parent.mkdir(parents=True)
        mine = {"model": "x", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo mine"}]}]}}
        settings.write_text(json.dumps(mine))
        with mock.patch.dict(os.environ, self.env), redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["install"]), 0)
            self.assertEqual(cli.main(["install"]), 0)                       # twice: no duplicates
            now = json.loads(settings.read_text())
            self.assertEqual(len(cli.installed(now)), len(cli.HOOKS))
            self.assertEqual(now["hooks"]["Stop"], mine["hooks"]["Stop"])
            self.assertTrue(list(settings.parent.glob("settings.json.raynsis-concierge-backup-*")))
            self.assertTrue((self.root / "hr" / "routing.json").exists())
            self.assertEqual(cli.main(["undo"]), 0)
        self.assertEqual(json.loads(settings.read_text()), mine)

    def test_doctor_reports_missing_install(self):
        out = io.StringIO()
        with mock.patch.dict(os.environ, self.env), redirect_stdout(out):
            self.assertEqual(cli.main(["doctor"]), 1)
        self.assertIn("missing hooks", out.getvalue())


if __name__ == "__main__":
    unittest.main()
