import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
WRAPPER = os.path.join(os.path.dirname(HERE), "agy_write.py")
FAKE = os.path.join(HERE, "fake_agy.py")
CONTRACT = os.path.join(os.path.dirname(WRAPPER), "report_contract.md")


class WrapperTest(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.root = os.path.join(self.tmp, "proj")
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(self.root)
        os.makedirs(self.home)
        if os.name == "nt":
            launcher = os.path.join(self.tmp, "agy.cmd")
            with open(launcher, "w") as f:
                f.write(f'@"{sys.executable}" "{FAKE}" %*\n')
        else:
            launcher = os.path.join(self.tmp, "agy")
            with open(launcher, "w") as f:
                f.write(f'#!/bin/sh\nexec "{sys.executable}" "{FAKE}" "$@"\n')
            os.chmod(launcher, 0o755)
        self.log = os.path.join(self.tmp, "call.json")
        self.env = dict(os.environ, HOME=self.home, USERPROFILE=self.home, AGY_BIN=launcher, FAKE_AGY_LOG=self.log)
        self.brief = os.path.join(self.tmp, "brief.md")
        with open(self.brief, "w", encoding="utf-8") as f:
            f.write("写一段话。\n")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_w(self, *args, env=None):
        if "--effort" not in args:
            args = ("--effort", "high") + args
        return subprocess.run([sys.executable, WRAPPER, "--root", self.root, "--prompt-file", self.brief, *args],
                              capture_output=True, text=True, env=dict(self.env, **(env or {})))

    def call(self):
        with open(self.log, encoding="utf-8") as f:
            return json.load(f)

    def assert_contract(self, task):
        content = json.loads(self.call()["stdin"])["message"]["content"]
        with open(CONTRACT, encoding="utf-8") as f:
            contract = f.read()
        self.assertEqual(content.count("--- REPORT FORMAT"), 1)
        self.assertTrue(content.endswith(task + "\n\n" + contract))

    def meta(self, out):
        run_dir = [l for l in out.splitlines() if l.startswith("RUN_DIR: ")][0][9:]
        with open(os.path.join(run_dir, "meta.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_default_run(self):
        r = self.run_w("--name", "t1")
        self.assertEqual(r.returncode, 0, r.stderr)
        argv = self.call()["argv"]
        self.assertEqual(argv[argv.index("--model") + 1], "gemini-4-neon-high")
        self.assertEqual(argv[argv.index("--effort") + 1], "high")
        self.assertEqual(argv[argv.index("--mode") + 1], "accept-edits")
        self.assertIn("--sandbox", argv)
        self.assertIn("WROTE out.md PREAMBLE", r.stdout)
        m = self.meta(r.stdout)
        self.assertEqual(m["status"], "SUCCESS")
        self.assertEqual(m["conversation_id"], "conv-1")
        self.assertEqual(m["changed_files"], ["out.md"])
        self.assertEqual(len(m["files_written_by_agy"]), 1)
        self.assertEqual(m["denied_actions"], [{"action": "command"}])
        self.assertEqual(m["tool_errors"][0]["tool"], "run_command")
        self.assertIn("STATUS: SUCCESS\nOUTCOME: MISSING\n", r.stdout)
        for key in ("outcome", "outcome_raw", "question", "options", "reported_files",
                    "unreported_changes", "reported_not_detected"):
            self.assertIsNone(m[key])

    def test_done_report(self):
        response = ("- **Outcome:** DoNe\n* `FILES`: `.\\drafts\\out.md`\n"
                    "QUESTION: ignored\nOPTIONS: one | two\nOUTCOME: blocked\nFILES: none")
        r = self.run_w("--name", "done", env={"FAKE_AGY_RESPONSE": response, "FAKE_AGY_WRITE": "drafts/out.md"})
        self.assertEqual(r.returncode, 0, r.stderr)
        m = self.meta(r.stdout)
        self.assertEqual(m["outcome"], "done")
        self.assertEqual(m["outcome_raw"], "DoNe")
        self.assertIsNone(m["question"])
        self.assertIsNone(m["options"])
        self.assertEqual(m["reported_files"], ["drafts/out.md"])
        self.assertEqual(m["unreported_changes"], [])
        self.assertEqual(m["reported_not_detected"], [])
        self.assertIn("STATUS: SUCCESS\nOUTCOME: done\nCONVERSATION_ID:", r.stdout)

    def test_blocked_report(self):
        response = ("OUTCOME: blocked\nFILES: out.md\n**QUESTION**: Which draft?\n"
                    "`Options:` first |  second | third\n\nQUESTION: ignored\nOPTIONS: ignored")
        r = self.run_w("--name", "blocked", env={"FAKE_AGY_RESPONSE": response})
        self.assertEqual(r.returncode, 0, r.stderr)
        m = self.meta(r.stdout)
        self.assertEqual(m["outcome"], "blocked")
        self.assertEqual(m["question"], "Which draft?")
        self.assertEqual(m["options"], ["first", "second", "third"])
        self.assertIn('STATUS: SUCCESS\nOUTCOME: blocked\nQUESTION: Which draft?\n'
                      'OPTIONS: ["first", "second", "third"]\n', r.stdout)

    def test_invalid_outcome(self):
        r = self.run_w("--name", "invalid", env={"FAKE_AGY_RESPONSE": "OUTCOME: Unsure\nOUTCOME: done"})
        self.assertEqual(r.returncode, 0, r.stderr)
        m = self.meta(r.stdout)
        self.assertIsNone(m["outcome"])
        self.assertEqual(m["outcome_raw"], "Unsure")
        self.assertIn("OUTCOME: INVALID (Unsure)\n", r.stdout)

    def test_unreported_changes(self):
        for value in ("NONE", "-"):
            r = self.run_w("--name", "unreported", env={"FAKE_AGY_RESPONSE": f"OUTCOME: failed\nFILES: {value}"})
            self.assertEqual(r.returncode, 0, r.stderr)
            m = self.meta(r.stdout)
            self.assertEqual(m["outcome"], "failed")
            self.assertEqual(m["reported_files"], [])
            self.assertEqual(m["unreported_changes"], ["out.md"])
            self.assertIn('UNREPORTED_CHANGES: ["out.md"]\n', r.stdout)
            self.assertNotIn("REPORTED_NOT_DETECTED:", r.stdout)

    def test_reported_not_detected(self):
        with open(os.path.join(self.root, ".agy-writer.json"), "w") as f:
            json.dump({"runs_dir": "logs", "exclude_from_changes": ["skip/"]}, f)
        target = os.path.join(self.root, "out.md")
        response = f"""OUTCOME: done
FILES: "{target}"; 'z.md'; skip/x; ./logs/y; skip2/a.md"""
        r = self.run_w("--name", "extra", env={"FAKE_AGY_RESPONSE": response})
        self.assertEqual(r.returncode, 0, r.stderr)
        m = self.meta(r.stdout)
        self.assertEqual(m["reported_files"], ["out.md", "z.md", "skip/x", "logs/y", "skip2/a.md"])
        self.assertEqual(m["reported_not_detected"], ["skip2/a.md", "z.md"])
        self.assertIn('REPORTED_NOT_DETECTED: ["skip2/a.md", "z.md"]\n', r.stdout)
        self.assertNotIn("UNREPORTED_CHANGES:", r.stdout)

    def test_external_write_without_scan(self):
        with open(os.path.join(self.root, ".agy-writer.json"), "w") as f:
            json.dump({"track_changes": False}, f)
        target = os.path.join(self.tmp, "external.md")
        response = f"OUTCOME: done\nFILES: {target}; {target}.missing"
        r = self.run_w("--name", "external", env={"FAKE_AGY_WRITE": target, "FAKE_AGY_RESPONSE": response})
        self.assertEqual(r.returncode, 0, r.stderr)
        m = self.meta(r.stdout)
        self.assertIsNone(m["changed_files"])
        self.assertEqual(m["unreported_changes"], [])
        self.assertEqual(m["reported_not_detected"], [target.replace("\\", "/") + ".missing"])

    def test_custom_preamble_and_resume(self):
        with open(os.path.join(self.root, "custom.md"), "w") as f:
            f.write("Custom instructions\n")
        with open(os.path.join(self.root, ".agy-writer.json"), "w") as f:
            json.dump({"preamble": "custom.md"}, f)
        r = self.run_w("--name", "custom", "--resume", "conv-9")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(json.loads(self.call()["stdin"])["message"]["content"].startswith("Custom instructions\n\n"))
        self.assert_contract("写一段话。")

    def test_missing_contract(self):
        wrapper = shutil.copy(WRAPPER, self.tmp)
        shutil.copy(os.path.join(os.path.dirname(WRAPPER), "preamble.md"), self.tmp)
        r = subprocess.run([sys.executable, wrapper, "--root", self.root, "--name", "missing", "--effort", "low",
                            "--prompt-file", self.brief], capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, 2)
        self.assertIn("report_contract.md", r.stderr)
        self.assertFalse(os.path.exists(self.log))

    def test_effort_and_model_policy(self):
        r = self.run_w("--name", "t2", "--effort", "xhigh")
        self.assertEqual(r.returncode, 0, r.stderr)
        argv = self.call()["argv"]
        self.assertEqual(argv[argv.index("--model") + 1], "gemini-4-neon-xhigh")
        self.assertEqual(argv[argv.index("--effort") + 1], "xhigh")
        r = self.run_w("--name", "t5", "--model", "gemini-4-hydrogen", "--effort", "low")
        argv = self.call()["argv"]
        self.assertEqual(argv[argv.index("--model") + 1], "gemini-4-hydrogen-low")
        r = self.run_w("--name", "t6", "--model", "gemini-3.8-flash", "--effort", "low")
        self.assertEqual(r.returncode, 2)          # flash was removed
        self.assertIn("not permitted", r.stderr)
        r = subprocess.run([sys.executable, WRAPPER, "--root", self.root, "--prompt-file", self.brief, "--name", "t4"],
                           capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, 2)          # --effort is required
        self.assertIn("--effort", r.stderr)
        r = self.run_w("--name", "t3", "--model", "gpt-x")
        self.assertEqual(r.returncode, 2)
        self.assertIn("not permitted", r.stderr)

    def test_continue(self):
        r = self.run_w("--name", "c", "--continue")
        self.assertEqual(r.returncode, 2)
        self.run_w("--name", "c", env={"FAKE_AGY_CONV": "42"})
        r = self.run_w("--name", "c", "--continue")
        self.assertEqual(r.returncode, 0, r.stderr)
        argv = self.call()["argv"]
        self.assertEqual(argv[argv.index("--conversation") + 1], "conv-42")
        self.assert_contract("写一段话。")

    def test_failed_status_gives_nonzero(self):
        r = self.run_w("--name", "f", env={"FAKE_AGY_STATUS": "ERROR"})
        self.assertEqual(r.returncode, 1)
        r = self.run_w("--name", "g", env={"FAKE_AGY_RC": "3"})
        self.assertEqual(r.returncode, 3)

    def test_empty_prompt_and_bad_name(self):
        open(self.brief, "w").close()
        self.assertEqual(self.run_w("--name", "e").returncode, 2)
        self.assertEqual(self.run_w("--name", "bad name").returncode, 2)

    def test_concurrency_slots(self):
        cfg_dir = os.path.join(self.home, ".agy-writer")
        os.makedirs(os.path.join(cfg_dir, "locks", "slot1.lock"))
        with open(os.path.join(cfg_dir, "locks", "slot1.lock", "owner.json"), "w") as f:
            json.dump({"pid": os.getpid()}, f)          # alive: busy
        with open(os.path.join(cfg_dir, "config.json"), "w") as f:
            json.dump({"max_concurrent": 1}, f)
        self.assertEqual(self.run_w("--name", "s").returncode, 75)
        with open(os.path.join(cfg_dir, "locks", "slot1.lock", "owner.json"), "w") as f:
            json.dump({"pid": 999999}, f)               # dead: reclaimed
        self.assertEqual(self.run_w("--name", "s").returncode, 0)

    def test_stdin_prompt_and_extra_preamble(self):
        with open(os.path.join(self.root, "STYLE.md"), "w", encoding="utf-8") as f:
            f.write("STYLE RULES\n")
        with open(os.path.join(self.root, ".agy-writer.json"), "w") as f:
            json.dump({"extra_preambles": {"style": "STYLE.md"}}, f)
        r = subprocess.run([sys.executable, WRAPPER, "--root", self.root, "--name", "x", "--effort", "medium", "--with", "style"],
                           input="从标准输入来的任务", capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        content = json.loads(self.call()["stdin"])["message"]["content"]
        self.assertIn("STYLE RULES", content)
        self.assert_contract("从标准输入来的任务")


if __name__ == "__main__":
    unittest.main()
