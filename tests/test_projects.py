"""Multi-project switching: the recent list, open_project (configure + seed),
the osascript picker's failure/cancel paths, and the /api/projects routes.

The switching tests run against Sandbox (paths are restored per test), never
against the developer's real ~/.wxb/recent.json -- RECENT_PATH is patched."""

import json
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from tests import support

from wxb import paths, projects


class _ProjectsCase(support.Sandbox):

    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(projects, "RECENT_PATH",
                                    Path(self._tmp) / "recent.json")
        patcher.start()
        self.addCleanup(patcher.stop)


class OpenProjectTests(_ProjectsCase):

    def test_open_seeds_a_new_folder_and_switches(self):
        target = Path(self._tmp) / "mine"
        ok, detail = projects.open_project(str(target))
        self.assertTrue(ok, detail)
        self.assertEqual(str(paths.SITE), str(target))
        self.assertTrue(paths.PROJECT_PATH.is_file(), "seed did not run")
        # a NEW project starts from scratch: one empty home page, not the demo
        model = support.load_model()
        self.assertEqual([p["key"] for p in model["pages"]], ["home"])
        self.assertEqual(model["pages"][0]["blocks"], [])

    def test_open_existing_folder_keeps_its_model(self):
        target = Path(self._tmp) / "existing"
        (target / "assets").mkdir(parents=True)
        model = support.fixture_model("demo.json")
        (target / "project.json").write_text(json.dumps(model), encoding="utf-8")
        ok, _ = projects.open_project(str(target))
        self.assertTrue(ok)
        self.assertEqual(support.load_model()["meta"]["name"], model["meta"]["name"])

    def test_open_rejects_bad_paths(self):
        for bad in ("relative/dir", "", "   ", None, 42):
            ok, err = projects.open_project(bad)
            self.assertFalse(ok, bad)
            self.assertTrue(err)
        a_file = Path(self._tmp) / "afile"
        a_file.write_text("x", encoding="utf-8")
        ok, err = projects.open_project(str(a_file))
        self.assertFalse(ok)
        self.assertIn("not a directory", err)

    def test_recent_records_and_dedupes_current_first(self):
        a = Path(self._tmp) / "a"
        b = Path(self._tmp) / "b"
        projects.open_project(str(a))
        projects.open_project(str(b))             # current site is now b
        projects.add_recent(a)                    # a jumps to the front of the file
        got = projects.recent()
        self.assertEqual(str(paths.SITE), got[0])  # current is always first
        self.assertEqual(got[0], str(b))
        self.assertEqual(len(got), len(set(got)))
        self.assertIn(str(a), got)


class PickerTests(_ProjectsCase):

    def _run(self, **kwargs):
        return subprocess.CompletedProcess(
            args=[], returncode=kwargs.get("returncode", 0),
            stdout=kwargs.get("stdout", ""), stderr=kwargs.get("stderr", ""))

    def test_success_returns_posix_path(self):
        with mock.patch.object(projects.subprocess, "run",
                               return_value=self._run(stdout="/Users/x/site\n")):
            path, err = projects.pick_folder()
        self.assertEqual(path, "/Users/x/site")
        self.assertIsNone(err)

    def test_cancel_is_not_an_error(self):
        cancelled = subprocess.CompletedProcess(args=[], returncode=1,
                                                stdout="", stderr="User canceled.")
        with mock.patch.object(projects.subprocess, "run", return_value=cancelled):
            path, err = projects.pick_folder()
        self.assertIsNone(path)
        self.assertIsNone(err)

    def test_missing_osascript_explains_the_fallback(self):
        with mock.patch.object(projects.subprocess, "run",
                               side_effect=FileNotFoundError):
            path, err = projects.pick_folder()
        self.assertIsNone(path)
        self.assertIn("macOS", err)

    def test_timeout(self):
        with mock.patch.object(projects.subprocess, "run",
                               side_effect=subprocess.TimeoutExpired(cmd="osascript",
                                                                     timeout=1)):
            path, err = projects.pick_folder()
        self.assertIsNone(path)
        self.assertIn("timed out", err)


class ProjectsRouteTests(support.ServerCase):

    def test_get_projects(self):
        self.install("demo.json")
        status, body = self.get("/api/projects")
        self.assertEqual(status, 200)
        j = json.loads(body)
        self.assertTrue(j["ok"])
        self.assertEqual(j["current"], str(paths.SITE))
        self.assertIn(j["current"], j["recent"])

    def test_open_rejects_relative_path(self):
        self.install("demo.json")
        status, body = self.post("/api/projects/open",
                                 body=json.dumps({"path": "some/relative"}).encode())
        self.assertEqual(status, 400)
        self.assertIn("absolute", json.loads(body)["error"])
        # and the running site is untouched
        self.assertEqual(support.load_model()["meta"]["name"],
                         support.fixture_model("demo.json")["meta"]["name"])

    def test_pick_requires_csrf(self):
        status, _ = self.post_no_csrf("/api/projects/pick", body=b"{}")
        self.assertEqual(status, 403)


if __name__ == "__main__":
    unittest.main()