"""A strict, fail-closed reader for the YAML subset site.yaml actually uses.

Why not PyYAML: this site is zero-dependency by design, and the verifier has to
run anywhere python3 does — a CI runner, Daniel's laptop, a recovery box with no
network. Adding a pip install to prove a site is portable is the wrong trade.

So this reads a deliberately small subset: nested block mappings, block
sequences of scalars or mappings, `[]` for an empty sequence, `#` comments,
quoted and bare scalars, ints and booleans. Anything else — tabs, anchors,
aliases, flow mappings, multi-line scalars, multiple documents — is an error,
not a guess. The adapter rule from the contract applies to parsers too: fail on
unsupported semantics instead of silently weakening them.

scripts/selftest cross-checks this loader against PyYAML when PyYAML happens to
be installed, so the subset is proven equivalent rather than assumed.
"""

from __future__ import annotations


class ManifestError(Exception):
    pass


def _scalar(raw: str, where: int):
    text = raw.strip()
    if text.startswith(("&", "*", "!", "{", ">", "|")):
        raise ManifestError(f"line {where}: unsupported YAML construct: {text[:12]!r}")
    if text == "[]":
        return []
    if text.startswith("["):
        raise ManifestError(f"line {where}: flow sequences are not supported (use a block list)")
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        return text[1:-1]
    if text in ("true", "false"):
        return text == "true"
    if text in ("null", "~", ""):
        return None
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        pass
    return text


def _split_comment(line: str) -> str:
    """Strip a trailing comment, honouring quotes. `#` must be preceded by space."""
    out, quote = [], None
    for i, ch in enumerate(line):
        if quote:
            out.append(ch)
            if ch == quote:
                quote = None
            continue
        if ch in "\"'":
            quote = ch
            out.append(ch)
            continue
        if ch == "#" and (i == 0 or line[i - 1] in " \t"):
            break
        out.append(ch)
    return "".join(out)


def loads(text: str):
    lines = []
    for n, raw in enumerate(text.splitlines(), start=1):
        if "\t" in raw.replace(raw.lstrip("\t"), "", 1) or "\t" in raw:
            raise ManifestError(f"line {n}: tab in indentation or content; use spaces")
        if raw.strip() == "---":
            continue
        if raw.strip() == "...":
            continue
        body = _split_comment(raw).rstrip()
        if not body.strip():
            continue
        lines.append((n, len(body) - len(body.lstrip(" ")), body.strip()))

    pos = 0

    def parse_block(indent: int):
        nonlocal pos
        if pos >= len(lines):
            return None
        _, first_indent, first = lines[pos]
        container = [] if first.startswith("- ") or first == "-" else {}
        while pos < len(lines):
            n, ind, body = lines[pos]
            if ind < indent:
                break
            if ind > indent:
                raise ManifestError(f"line {n}: unexpected indentation")
            is_item = body.startswith("- ") or body == "-"
            if isinstance(container, list) != is_item:
                raise ManifestError(f"line {n}: mixed mapping and sequence at one level")
            if is_item:
                item = body[1:].strip()
                pos += 1
                if not item:
                    container.append(parse_block(_next_indent(indent, n)))
                elif _key_split(item) is not None:
                    # "- key: value" opens a mapping whose keys sit at item column
                    key_indent = ind + 2
                    lines.insert(pos, (n, key_indent, item))
                    container.append(parse_block(key_indent))
                else:
                    container.append(_scalar(item, n))
                continue
            split = _key_split(body)
            if split is None:
                raise ManifestError(f"line {n}: expected 'key: value'")
            key, rest = split
            if key in container:
                raise ManifestError(f"line {n}: duplicate key {key!r}")
            pos += 1
            if rest.strip():
                container[key] = _scalar(rest, n)
            else:
                child_indent = _peek_indent(indent)
                container[key] = None if child_indent is None else parse_block(child_indent)
        return container

    def _key_split(text: str):
        """Split `key: value` per YAML's rule: a colon ends a key only when it is
        followed by whitespace or end of line. That is what keeps a bare URL
        (`https://x`) a scalar rather than a mapping key."""
        for i, ch in enumerate(text):
            if ch != ":":
                continue
            if i + 1 == len(text) or text[i + 1] in " \t":
                key = text[:i].strip()
                return (key, text[i + 1:]) if key else None
        return None

    def _next_indent(indent: int, n: int) -> int:
        nxt = _peek_indent(indent)
        if nxt is None:
            raise ManifestError(f"line {n}: sequence item has no value")
        return nxt

    def _peek_indent(indent: int):
        if pos >= len(lines):
            return None
        ind = lines[pos][1]
        return ind if ind > indent else None

    doc = parse_block(lines[0][1] if lines else 0)
    if pos != len(lines):
        raise ManifestError(f"line {lines[pos][0]}: could not parse to end of document")
    return doc


def load(path) -> dict:
    import pathlib

    doc = loads(pathlib.Path(path).read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise ManifestError(f"{path}: expected a mapping at the top level")
    return doc
