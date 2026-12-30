"""Decide whether a release.yml run releases the version in pyproject.toml.

Writes `release` and `tag` to $GITHUB_OUTPUT; every later job depends on them.
"""

import os
import subprocess
import sys
import tomllib
import urllib.error
import urllib.request
from pathlib import Path

PYPI_JSON = "https://pypi.org/pypi"


def tag_exists(tag: str) -> bool:
    # A failed lookup must stop the run: read as "no tag", it would start a release.
    refs = subprocess.run(
        ["git", "ls-remote", "origin", f"refs/tags/{tag}"],
        check=True,
        stdout=subprocess.PIPE,
        text=True,
    )
    return bool(refs.stdout.strip())


def on_pypi(name: str, version: str) -> bool:
    try:
        with urllib.request.urlopen(f"{PYPI_JSON}/{name}/{version}/json", timeout=30):
            return True
    except urllib.error.HTTPError as err:
        if err.code == 404:
            return False
        raise


def should_release(name: str, version: str, ref_type: str, ref_name: str) -> bool:
    tag = f"v{version}"
    if ref_type == "tag":
        if ref_name != tag:
            sys.exit(f"::error::Tag {ref_name} does not match version {version}.")
        return True
    if tag_exists(tag):
        print(f"{tag} is already tagged: nothing to release.")
        return False
    if on_pypi(name, version):
        # This commit may be newer than the published one, so tagging it could
        # mislabel the release.
        sys.exit(
            f"::error::{version} is on PyPI but {tag} does not exist. Push {tag} "
            "on the commit that was published to finish the release."
        )
    print(f"{version} has no tag: releasing it.")
    return True


def main() -> None:
    project = tomllib.loads(Path("pyproject.toml").read_text())["project"]
    version = project["version"]
    release = should_release(
        project["name"],
        version,
        os.environ["GITHUB_REF_TYPE"],
        os.environ["GITHUB_REF_NAME"],
    )
    with open(os.environ["GITHUB_OUTPUT"], "a") as output:
        output.write(f"release={str(release).lower()}\ntag=v{version}\n")


if __name__ == "__main__":
    main()
