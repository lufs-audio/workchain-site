"""The interpreter contract: what Python this repo's tooling promises to run on.

Why this exists: `scripts/verify` shipped a call to `pathlib.Path.is_relative_to`,
which is Python 3.9+. It ran fine on the machine that wrote it and died with an
`AttributeError` on the CI runner, 487 lines into a script whose entire job is to
be the thing you trust. A gate that only works on the author's laptop is not a
gate.

Two halves, because neither is sufficient alone:

`require()` — a runtime check every entrypoint calls before doing any work, so a
too-old interpreter produces one clear sentence naming the version it found,
instead of a traceback from the middle of a verification run.

`scan()` — a static check over this repo's own scripts for stdlib APIs newer than
the floor. It is a **denylist, not a proof**: it knows about the additions that
actually bite (new `pathlib`/`str` methods, walrus, match, builtin generics) and
nothing else. Third-party tools do not close this gap either — `vermin` reads
`scripts/verify` as 3.7-compatible because it resolves modules and members but
cannot tell that `dist.is_relative_to` is a `Path` method. The proof is running
the suite on the floor interpreter; the scan is what catches the mistake before
it gets that far.

A line may opt out with a trailing `# interpreter-ok: <reason>` comment, so a
genuine false positive is documented rather than quietly tolerated.
"""

from __future__ import annotations

import ast
import pathlib
import re
import sys

#: The declared floor. `scripts/precheck` asserts this equals the version
#: declared in site.yaml, so the manifest and the code cannot drift apart.
FLOOR = (3, 7)

OPT_OUT = re.compile(r"#\s*interpreter-ok:")

#: Attribute/method names introduced after 3.7, mapped to the version that added
#: them. Attribute-name based, so it can false-positive on an unrelated name of
#: the same spelling — that is the right trade for a fail-closed gate with an
#: opt-out. Extend this whenever the floor moves or a new trap is found.
NEWER_ATTRS = {
    # 3.8
    "link_to": (3, 8),
    "prod": (3, 8),
    # 3.9
    "is_relative_to": (3, 9),      # ← the one that shipped
    "with_stem": (3, 9),
    "readlink": (3, 9),
    "removeprefix": (3, 9),
    "removesuffix": (3, 9),
    "randbytes": (3, 9),
    # 3.10
    "hardlink_to": (3, 10),
    "pairwise": (3, 10),
    "anext": (3, 10),
    "aiter": (3, 10),
    "bit_count": (3, 10),
    # 3.11
    "add_note": (3, 11),
    "exception_group": (3, 11),
    # 3.12
    "batched": (3, 12),
    # 3.13
    "full_match": (3, 13),
}

#: Modules that do not exist at the floor.
NEWER_MODULES = {
    "importlib.metadata": (3, 8),
    "graphlib": (3, 9),
    "zoneinfo": (3, 9),
    "tomllib": (3, 11),
}

BUILTIN_GENERICS = {"list", "dict", "tuple", "set", "frozenset", "type"}


class _PreP585:
    """Stands in for a builtin that cannot be subscripted, as before PEP 585.

    Lifted from the house implementation in `lufs-audio/blog-daniel-ramirez-io`
    (`scripts/compat-check`), because it catches something a syntax check cannot:
    `def f() -> tuple[str, int]:` parses on every version but is *evaluated* at
    def-time, so it raises TypeError below 3.9. Same bug family as the one that
    broke this repo's CI, caught a different way.
    """

    def __init__(self, real):
        self._real = real

    def __getitem__(self, _item):
        raise TypeError("'type' object is not subscriptable")

    def __call__(self, *args, **kwargs):
        return self._real(*args, **kwargs)

    def __getattr__(self, name):
        return getattr(self._real, name)


def check_syntax(text: str, floor: tuple = FLOOR) -> str:
    """Reject syntax that would not parse at the floor (walrus, match, f-string =)."""
    try:
        ast.parse(text, feature_version=floor)
    except SyntaxError as exc:
        return "syntax not valid on {}.{}: {} (line {})".format(
            floor[0], floor[1], exc.msg, exc.lineno
        )
    return ""


def check_annotation_evaluation(path, floor: tuple = FLOOR) -> str:
    """Evaluate a module's definitions with builtins that refuse subscripting.

    Only imports, assignments and def/class statements are kept, so annotations
    are evaluated without running the script's module-level work. A file carrying
    `from __future__ import annotations` passes trivially — annotations stay
    strings — which is the point: this fails the moment someone removes that
    import while still writing `list[str]` in a signature.
    """
    if floor >= (3, 9):
        return ""
    text = pathlib.Path(path).read_text(encoding="utf-8")
    tree = ast.parse(text)
    keep = [
        node for node in tree.body
        if isinstance(node, (ast.Import, ast.ImportFrom, ast.FunctionDef,
                             ast.AsyncFunctionDef, ast.ClassDef, ast.Assign))
    ]
    module = ast.Module(body=keep, type_ignores=[])
    ast.fix_missing_locations(module)
    code = compile(module, str(path), "exec")

    builtins_map = __builtins__ if isinstance(__builtins__, dict) else vars(__builtins__)
    namespace = {"__name__": "compat_probe", "__file__": str(path)}
    for name in BUILTIN_GENERICS:
        namespace[name] = _PreP585(builtins_map[name])
    try:
        exec(code, namespace)  # noqa: S102 - evaluating our own definitions on purpose
    except TypeError as exc:
        if "not subscriptable" in str(exc):
            return "evaluates a PEP 585 builtin generic (needs 3.9+): {}".format(exc)
        return "TypeError while evaluating definitions: {}".format(exc)
    except Exception as exc:  # noqa: BLE001 - an import that fails here is a real problem
        return "{} while evaluating definitions: {}".format(type(exc).__name__, exc)
    return ""


def require(floor: tuple = FLOOR, tool: str = None) -> None:
    """Fail immediately, and legibly, on an interpreter below the floor."""
    if sys.version_info[:2] >= floor:
        return
    name = tool or pathlib.Path(sys.argv[0]).name or "this script"
    found = ".".join(str(part) for part in sys.version_info[:3])
    want = ".".join(str(part) for part in floor)
    sys.stderr.write(
        "{}: needs Python {} or newer; this interpreter is {} ({}).\n"
        "The repo declares its floor in site.yaml under build.toolchain.python.\n"
        "Install a newer python3, or lower the floor deliberately and re-run\n"
        "scripts/precheck to prove the scripts still hold at the lower version.\n".format(
            name, want, found, sys.executable
        )
    )
    raise SystemExit(3)


class _Visitor(ast.NodeVisitor):
    def __init__(self, floor, source_lines, future_annotations):
        self.floor = floor
        self.lines = source_lines
        self.future_annotations = future_annotations
        self.hits = []

    def _opted_out(self, node) -> bool:
        line = getattr(node, "lineno", 0)
        return bool(line and OPT_OUT.search(self.lines[line - 1]))

    def _flag(self, node, what, version) -> None:
        if version <= self.floor or self._opted_out(node):
            return
        self.hits.append(
            {
                "line": getattr(node, "lineno", 0),
                "what": what,
                "requires": ".".join(str(p) for p in version),
            }
        )

    def visit_Attribute(self, node):
        version = NEWER_ATTRS.get(node.attr)
        if version:
            self._flag(node, "." + node.attr + "()", version)
        self.generic_visit(node)

    def visit_Import(self, node):
        for alias in node.names:
            version = NEWER_MODULES.get(alias.name)
            if version:
                self._flag(node, "import " + alias.name, version)
        self.generic_visit(node)

    def visit_ImportFrom(self, node):
        version = NEWER_MODULES.get(node.module or "")
        if version:
            self._flag(node, "from " + str(node.module), version)
        self.generic_visit(node)

    def visit_NamedExpr(self, node):  # := , 3.8
        self._flag(node, "walrus operator", (3, 8))
        self.generic_visit(node)

    def visit_Subscript(self, node):
        # list[int] etc. is only a runtime expression when annotations are
        # evaluated; `from __future__ import annotations` keeps them strings.
        target = node.value
        if isinstance(target, ast.Name) and target.id in BUILTIN_GENERICS:
            if not self.future_annotations:
                self._flag(node, "builtin generic " + target.id + "[...]", (3, 9))
        self.generic_visit(node)

    def visit_FunctionDef(self, node):
        if getattr(node.args, "posonlyargs", None):
            self._flag(node, "positional-only parameters", (3, 8))
        self.generic_visit(node)


def scan_source(text: str, floor: tuple = FLOOR) -> list:
    tree = ast.parse(text)
    future = any(
        isinstance(node, ast.ImportFrom)
        and node.module == "__future__"
        and any(a.name == "annotations" for a in node.names)
        for node in tree.body
    )
    # `match` only parses on 3.10+, so a match statement in a file would fail to
    # parse below the floor anyway; flag it where the parser understands it.
    visitor = _Visitor(floor, text.splitlines(), future)
    visitor.visit(tree)
    if hasattr(ast, "Match"):
        for node in ast.walk(tree):
            if isinstance(node, ast.Match):
                visitor._flag(node, "match statement", (3, 10))
    return visitor.hits


def scan(paths, floor: tuple = FLOOR) -> dict:
    """path -> list of hits, for every path that has any."""
    problems = {}
    for path in paths:
        hits = scan_source(pathlib.Path(path).read_text(encoding="utf-8"), floor)
        if hits:
            problems[str(path)] = hits
    return problems
