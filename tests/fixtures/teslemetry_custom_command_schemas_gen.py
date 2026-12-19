"""Generates tests/fixtures/teslemetry_custom_command_schemas.json.

The fixture is the request body schema of every vehicle ``custom_command``
route in Teslemetry's openapi.yaml, with ``$ref``s resolved, so
tests/test_teslemetry_custom_command_schemas.py can check the bodies this
library sends without network access. Regenerate it when Teslemetry changes a
route, never by hand:

    curl -sSfo openapi.yaml https://api.teslemetry.com/openapi.yaml
    uv run --no-project --with pyyaml python \\
        tests/fixtures/teslemetry_custom_command_schemas_gen.py openapi.yaml \\
        > tests/fixtures/teslemetry_custom_command_schemas.json

PyYAML is needed only here, so it is not a project dependency.
"""

from __future__ import annotations

import hashlib
import json
import sys
from typing import Any

import yaml

SOURCE = "https://api.teslemetry.com/openapi.yaml"
PREFIX = "/api/1/vehicles/{vin}/custom_command/"
METHODS = ("get", "post", "put", "patch", "delete")


def resolve(node: Any, doc: dict[str, Any]) -> Any:
    if isinstance(node, dict):
        if "$ref" in node:
            target: Any = doc
            for part in node["$ref"].removeprefix("#/").split("/"):
                target = target[part]
            return resolve(target, doc)
        return {key: resolve(value, doc) for key, value in node.items()}
    if isinstance(node, list):
        return [resolve(value, doc) for value in node]
    return node


def main(path: str) -> None:
    with open(path, "rb") as file:
        raw = file.read()
    doc = yaml.safe_load(raw)
    routes: dict[str, Any] = {}
    for route_path, item in doc["paths"].items():
        if not route_path.startswith(PREFIX):
            continue
        name = route_path.removeprefix(PREFIX)
        for method in METHODS:
            if method not in item:
                continue
            body = item[method].get("requestBody")
            routes[f"{method.upper()} {name}"] = {
                "body_required": bool(body and body.get("required")),
                "schema": (
                    resolve(body["content"]["application/json"]["schema"], doc)
                    if body
                    else None
                ),
            }
    json.dump(
        {
            "_provenance": {
                "source": SOURCE,
                "info_version": doc["info"]["version"],
                "sha256": hashlib.sha256(raw).hexdigest(),
            },
            "routes": dict(sorted(routes.items())),
        },
        sys.stdout,
        indent=2,
    )
    sys.stdout.write("\n")


if __name__ == "__main__":
    main(sys.argv[1])
