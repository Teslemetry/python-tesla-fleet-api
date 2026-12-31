"""Intent: merging a version-bump PR publishes it, no version publishes twice, and
the library publishes only from main (SCR-1077, SM-1)."""

import os
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import TestCase

SCRIPT = Path(__file__).parents[1] / ".github" / "scripts" / "release_plan.py"
# Runs the script as the workflow does, with only PyPI's address replaced.
RUN = "import runpy, sys; m = runpy.run_path(sys.argv[1]); m['main'].__globals__['PYPI_JSON'] = sys.argv[2]; m['main']()"


class ReleasePlanTests(TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name) / "repo"
        self.output = Path(temp.name) / "output"
        self.repo.mkdir()
        self.published: dict[str, int] = {"/tesla_fleet_api/2.2.0/json": 200}
        published = self.published

        class PyPI(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                self.send_response(published.get(self.path, 404))
                self.end_headers()

            def log_message(self, format: str, *args: object) -> None:
                pass

        server = HTTPServer(("127.0.0.1", 0), PyPI)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.pypi = f"http://127.0.0.1:{server.server_port}"

        self.git("init", "-q")
        self.git("remote", "add", "origin", str(self.repo))
        self.git(
            *("-c", "user.name=Test", "-c", "user.email=test@example.com"),
            *("-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty"),
            *("-m", "Bump version to 2.2.0"),
        )

    def git(self, *args: str) -> None:
        subprocess.run(["git", *args], cwd=self.repo, check=True)

    def plan(
        self, version: str, ref: str = "refs/heads/main", published_commit: str = ""
    ) -> tuple[int, str]:
        (self.repo / "pyproject.toml").write_text(
            f'[project]\nname = "tesla_fleet_api"\nversion = "{version}"\n'
        )
        self.output.write_text("")
        result = subprocess.run(
            [sys.executable, "-c", RUN, str(SCRIPT), self.pypi],
            cwd=self.repo,
            env={
                **os.environ,
                "GITHUB_REF": ref,
                "GITHUB_SHA": "acbbbe60d82b60c8013e2c884141847d18e82ac6",
                "PUBLISHED_COMMIT": published_commit,
                "GITHUB_OUTPUT": str(self.output),
            },
            capture_output=True,
        )
        return result.returncode, self.output.read_text()

    def test_main_stops_when_the_version_is_tagged(self) -> None:
        self.git("tag", "v2.2.0")
        self.assertEqual(self.plan("2.2.0"), (0, "release=false\ntag=v2.2.0\n"))

    def test_main_releases_a_version_without_a_tag(self) -> None:
        # v2.3.0 must not be taken for v2.3.
        self.git("tag", "v2.3.0")
        self.assertEqual(self.plan("2.3"), (0, "release=true\ntag=v2.3\n"))

    def test_main_never_republishes_an_untagged_version(self) -> None:
        self.assertEqual(self.plan("2.2.0"), (1, ""))

    def test_main_stops_when_a_lookup_fails(self) -> None:
        self.published["/tesla_fleet_api/2.3.0/json"] = 503
        self.assertEqual(self.plan("2.3.0"), (1, ""))
        self.git("remote", "set-url", "origin", str(self.repo / "missing"))
        self.published["/tesla_fleet_api/2.3.0/json"] = 404
        self.assertEqual(self.plan("2.3.0"), (1, ""))

    def test_only_main_releases(self) -> None:
        self.assertEqual(self.plan("2.3.0", "refs/tags/v2.3.0"), (1, ""))
        self.assertEqual(self.plan("2.3.0", "refs/heads/fix"), (1, ""))

    def test_hand_run_finishes_only_the_published_commit(self) -> None:
        main = "refs/heads/main"
        other = "142b3c85262ded5e01dca96fb2abe5a203069fae"
        self.assertEqual(self.plan("2.2.0", main, other), (1, ""))
        self.assertEqual(
            self.plan("2.2.0", main, "acbbbe60d82b60c8013e2c884141847d18e82ac6"),
            (0, "release=true\ntag=v2.2.0\n"),
        )
