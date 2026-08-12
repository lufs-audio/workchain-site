# AGENTS.md — workchain-site

The project site for LUFS Workchain. Zero-build static HTML, host-neutral output,
canonical `https://workchain.lufs.audio/`.

**If this file and a memory disagree, this file wins.**

## The rule that matters

`./scripts/verify` is the definition of done. "It renders" is not the same claim
as "it is correct", and this repo is the landing page for an engine whose whole
argument is that exiting zero proves nothing. Do not merge a change that has not
been through the gate:

```bash
python3 scripts/precheck && python3 scripts/build && python3 scripts/verify &&
python3 scripts/smoke && python3 scripts/selftest
```

(Files committed through the GitHub API land non-executable, so the scripts are
invoked through `python3` here and in CI. `chmod +x scripts/*` once if you prefer
`./scripts/build`.)

`scripts/precheck` runs first because the gate was once broken by the *environment*
rather than the artifact: `scripts/verify` shipped a `Path.is_relative_to` call
(3.9+) and died on an older runner. The interpreter floor is declared in
`site.yaml` under `build.toolchain.python`, enforced at runtime by
`interpreter.require()` in every entrypoint, and enforced statically by a scan over
this repo's own scripts. **Python 3.7 is the floor** — proven by running the whole
suite under a real 3.8 and a real 3.9 and confirming both produce a byte-identical
artifact, not inferred from a tool.

If you need an API newer than the floor, either raise the floor deliberately (both
`site.yaml` and `interpreter.FLOOR`, then re-prove on the floor interpreter) or mark
the line `# interpreter-ok: <reason>`. The scan is a denylist, not a proof — it
knows the traps that have actually bitten us. `vermin` reads the shipped bug as
3.7-compatible, so do not treat a third-party tool as the gate either.

`scripts/selftest` exists so the verifier itself stays honest: it breaks the
artifact sixteen different ways and asserts the verifier rejects each one *for the
right reason*. If you add a check, add its fixture.

## Design constraints the verifier enforces

Do not work around these. If one genuinely has to change, change it deliberately
and update both `site.yaml` and the check.

1. **The hero face must be Space Mono, really loaded.** The canvas measures and
   draws glyphs in it; a fallback has different advance widths and the mark's
   density shifts. Faces are self-hosted and inlined in `assets/fonts.css`
   (generated — see below), and the page gates its first real paint on
   availability, recording `data-hero-font` on `<html>`.
2. **The mask stays an inlined data URI.** An externally referenced image taints
   the canvas over `file://` and `getImageData` throws.
   `src/mask/logo-outline-mask.png.b64` is the committed source; the verifier proves
   the inlined payload matches it exactly and decodes to a real PNG.
3. **Every internal reference stays relative.** No leading `/`, so the site works
   under a subpath as well as at a domain root.
4. **The footer seal is a real `lufs-vh` mark bound to the canonical URL** — with
   the trailing slash, which is load-bearing. If the canonical URL changes, the
   mark must be **re-rendered** from the new payload by its author. Never edit the
   SVG, never hand-draw a substitute.
5. **The advertised install command is declared in `site.yaml`**, not only written
   into the page. Change `install.package` / `install.command` there and in
   `index.html` together; the verifier fails if they disagree, if the page drops
   `-g` from a CLI install, or if the command is missing from the page. Flip
   `install.published` when the npm release lands, and check it with
   `scripts/smoke --check-install`.
6. **No third-party requests.** `external_origins` in `site.yaml` is empty and the
   verifier fails if any subresource origin appears.

## Things that are generated — never hand-edit

| File | Generated from | By |
|---|---|---|
| `assets/fonts.css` | `src/fonts/*.woff2.b64` + `faces.json` | `scripts/gen-fonts` |
| `dist/_headers`, `dist/_redirects`, `dist/.nojekyll` | `site/headers.yaml`, `site/redirects.yaml` | `scripts/deploy-adapter`, run by `scripts/build` |
| `dist/build.json` | the artifact + the commit | `scripts/build` |
| `dist/`, `release/` | everything above | `scripts/build`, `scripts/package` |

The verifier re-derives each of these and fails closed on drift, so hand-editing
generated output does not get you a green build — it gets you a specific error.

## Working here

- Branch off `main`; never push straight to it. Open a PR and merge when
  `mergeable_state` is `clean`.
- Zero-build is a feature. If a change seems to need a bundler, a framework or an
  npm install, say so and argue for it — do not add one quietly.
- `site.yaml` is the source of truth for what ships. A new top-level file only
  reaches the artifact if it is listed under `build.publish`.
- Adding a `verification.contract` assertion the verifier does not implement is a
  hard failure by design. Implement it or do not declare it.
- CI YAML lives in `ci/` because the cloud GitHub App has no `workflow` scope. It
  is placed into `.github/workflows` by the webhookd `place-workflows` handler, and
  it must satisfy that handler's contract: `runs-on: [self-hosted, lufs]`, no
  python setup action (no arm64 prebuild for the Pis), every `uses:` SHA-pinned,
  secrets only via `${{ secrets.* }}`.
- The fleet is private-repos-only. **If this repo is ever made public, move the
  workflow to GitHub-hosted runners first** — a fork PR would otherwise run on our
  hardware.

## Deploying

CI pushes the verified artifact to the **`site` branch**; the host watches that
branch. Same output-branch adapter as `blog-daniel-ramirez-io` and the other
`*.daniel-ramirez.io` sites. **Do not add a provider API call to this repo** — no
`wrangler`, no deploy token, no third-party deploy action. If a host needs
something new, it goes in `deploy/adapters/`, not in the release path.

`scripts/build` records `source_dirty` in the stamp, and both `scripts/verify
--expect-sha` and `scripts/publish-site` refuse an artifact built from a dirty
worktree — a stamp that names a commit while the tree carries uncommitted edits is
a provenance lie. Local iteration without `--expect-sha` is unaffected.

`scripts/publish-site` is a pure copy of `dist/`, deliberately: the tree on `site`
is byte-identical to the tree the verifier proved, so production can be re-audited
with `git clone --branch site` + `scripts/verify <checkout>`. Anything that adds,
strips or rewrites a file at publish time breaks that property — don't.

## Related

- `danialrami/agent-knowledge` → `docs/infra/website-portability/` — the contract
  this repo implements (pages 01, 02, 03, 08, 10 are the load-bearing ones).
- `lufs-audio/visual-process` → `references/workchain-site-hero/` — the hero's
  process, banked with a runnable recipe.
- `lufs-audio/visual-hashes` — the CLI that renders and attests the footer seal.
