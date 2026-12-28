"""Tesla's REST command and energy names, as stored and as Tesla publishes them.

The names live in ``fixtures/tesla_rest_names.json``, which
``test_rest_coverage_lock.py`` compares with the library offline. Run as a
script, weekly in CI, this fetches the sources again and exits 1 on a fetch
that is not 200, a stored name its source no longer holds, or a published name
not stored. Standard library only, so the workflow installs nothing.
"""

import html
import json
import re
import sys
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from http.client import HTTPException
from pathlib import Path

STORED = Path(__file__).parent / "fixtures" / "tesla_rest_names.json"

_DOCS = "https://developer.tesla.com/docs/fleet-api/endpoints/"
_VEHICLE_PREFIX = "/api/1/vehicles/{vin}/command/"
_ENERGY_PREFIX = "/api/1/energy_sites/{energy_site_id}/"


def docs_names(page: str) -> set[str]:
    """The endpoints of a Tesla docs page, without their site or command prefix.

    ``calendar_history`` and ``telemetry_history`` serve several endpoints, so
    their ``kind`` is part of the name.
    """
    paths = re.findall(
        r"<pre><code>(?:GET|POST|PUT|PATCH|DELETE) (/api/1/[^<]+)<", page
    )
    # Catches a new endpoint written in a markup the pattern above misses.
    if len(paths) != len(re.findall(r"<h3[ >]", page)):
        raise ValueError("the page's endpoint headings and paths do not pair up")
    names: set[str] = set()
    for path in map(html.unescape, paths):
        path, _, query = path.partition("?")
        name = path.removeprefix(_VEHICLE_PREFIX).removeprefix(_ENERGY_PREFIX)
        if kind := re.search(r"(?:^|&)kind=(\w+)", query):
            name = f"{name}?kind={kind[1]}"
        names.add(name.removeprefix("/"))
    return names


def proxy_names(source: str) -> set[str]:
    """The command names of ``ExtractCommandAction`` in the proxy's command.go."""
    body = source.partition("func ExtractCommandAction(")[2].partition("\nfunc ")[0]
    # gofmt indents the command switch's cases by one tab; deeper cases belong
    # to switches on a parameter's value.
    cases = re.findall(r"^\tcase (.+):", body, re.MULTILINE)
    return {name for case in cases for name in re.findall(r'"([^"]+)"', case)}


SOURCES: dict[str, tuple[str, Callable[[str], set[str]]]] = {
    "docs_vehicle": (f"{_DOCS}vehicle-commands", docs_names),
    "docs_energy": (f"{_DOCS}energy", docs_names),
    "proxy": (
        "https://raw.githubusercontent.com/teslamotors/vehicle-command/main/pkg/proxy/command.go",
        proxy_names,
    ),
}


def fetch(url: str) -> tuple[int, str]:
    try:
        with urllib.request.urlopen(url, timeout=60) as response:
            return response.status, response.read().decode()
    except urllib.error.HTTPError as error:
        return error.code, ""


def check(
    stored: Mapping[str, list[str]], fetch: Callable[[str], tuple[int, str]]
) -> list[str]:
    """Every difference between the stored names and the published ones."""
    problems: list[str] = []
    for source, (url, parse) in SOURCES.items():
        try:
            status, text = fetch(url)
        except (OSError, HTTPException) as error:
            # A timeout or dropped connection must not hide the other sources.
            problems.append(f"{source}: could not fetch {url}: {error!r}")
            continue
        if status != 200:
            problems.append(f"{source}: HTTP {status} from {url}")
            continue
        try:
            published = parse(text)
        except ValueError as error:
            problems.append(f"{source}: {error}: {url}")
            continue
        known = set(stored[source])
        problems += [
            f"{source}: stored name {name} is no longer at {url}"
            for name in sorted(known - published)
        ]
        problems += [
            f"{source}: new name {name} is not stored"
            for name in sorted(published - known)
        ]
    return problems


if __name__ == "__main__":
    problems = check(json.loads(STORED.read_text()), fetch)
    print("\n".join(problems) or "Stored names match Tesla's.")
    sys.exit(bool(problems))
