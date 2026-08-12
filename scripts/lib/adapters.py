"""Render the neutral header/redirect manifests into platform adapter files.

site/headers.yaml and site/redirects.yaml are authoritative. Cloudflare's
`_headers` and `_redirects` are *generated* from them, so the platform files are
adapter output rather than the only record of required behaviour. If Cloudflare
disappears tomorrow, the intent survives in the manifests and the nginx/Caddy
adapters in deploy/ express the same thing.

The renderer fails on semantics it cannot express instead of silently weakening
them — the rule the contract sets for adapters.

Both scripts/deploy-adapter (which writes the files) and scripts/verify (which
proves the shipped files still match the manifests) call in here, so generated
output can never drift from its source.
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import manifest  # noqa: E402

BANNER = "# GENERATED from site/{source} by scripts/deploy-adapter. Do not edit.\n"

# Cloudflare Pages supports 301/302/303/307/308 in _redirects.
PAGES_REDIRECT_STATUS = {301, 302, 303, 307, 308}


class AdapterError(Exception):
    pass


def load_headers(site_dir: pathlib.Path) -> list[dict]:
    doc = manifest.load(site_dir / "headers.yaml") or {}
    rules = doc.get("headers") or []
    for rule in rules:
        if "path" not in rule or "values" not in rule:
            raise AdapterError("headers.yaml: every rule needs `path` and `values`")
        if not isinstance(rule["values"], dict):
            raise AdapterError(f"headers.yaml: values for {rule['path']} must be a mapping")
    return rules


def load_redirects(site_dir: pathlib.Path) -> list[dict]:
    doc = manifest.load(site_dir / "redirects.yaml") or {}
    rules = doc.get("redirects") or []
    seen = set()
    for rule in rules:
        for key in ("from", "to", "status"):
            if key not in rule:
                raise AdapterError(f"redirects.yaml: every rule needs `{key}`")
        if rule["from"] in seen:
            raise AdapterError(f"redirects.yaml: duplicate source path {rule['from']}")
        seen.add(rule["from"])
        if rule["from"] == rule["to"]:
            raise AdapterError(f"redirects.yaml: {rule['from']} redirects to itself")
        if int(rule["status"]) not in PAGES_REDIRECT_STATUS:
            raise AdapterError(
                f"redirects.yaml: status {rule['status']} for {rule['from']} is not "
                "expressible in a Cloudflare _redirects file"
            )
    # a redirect chain that returns to an earlier source is a loop
    graph = {r["from"]: r["to"] for r in rules}
    for start in graph:
        seen_path, node = {start}, graph[start]
        while node in graph:
            if node in seen_path:
                raise AdapterError(f"redirects.yaml: redirect loop through {node}")
            seen_path.add(node)
            node = graph[node]
    return rules


def render_pages_headers(rules: list[dict]) -> str:
    out = [BANNER.format(source="headers.yaml")]
    for rule in rules:
        out.append(f"\n{rule['path']}\n")
        for name, value in rule["values"].items():
            out.append(f"  {name}: {value}\n")
    return "".join(out)


def render_pages_redirects(rules: list[dict]) -> str:
    out = [BANNER.format(source="redirects.yaml")]
    for rule in rules:
        source = rule["from"]
        if rule.get("preserve_query") is False:
            raise AdapterError(
                f"redirects.yaml: {source} asks to drop the query string, which a "
                "Cloudflare _redirects rule cannot express"
            )
        out.append(f"{source} {rule['to']} {int(rule['status'])}\n")
    if len(out) == 1:
        out.append("# (no redirects declared)\n")
    return "".join(out)


def render_all(site_dir: pathlib.Path) -> dict:
    """Adapter file name -> content, for the managed-static target.

    `.nojekyll` is adapter output too, and it is load-bearing rather than
    decorative: the artifact carries `_headers` and `_redirects` at its root, and a
    Jekyll pass on a static host drops underscore-prefixed paths — silently
    removing every security and caching header. It is written during the build, so
    the tree a host pulls from the `site` branch is byte-identical to the tree the
    verifier proved.
    """
    return {
        "_headers": render_pages_headers(load_headers(site_dir)),
        "_redirects": render_pages_redirects(load_redirects(site_dir)),
        ".nojekyll": "",
    }
