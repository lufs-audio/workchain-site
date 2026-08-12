# Deployment adapters

A host is an adapter, not an identity. Each lane below consumes the same verified
`release/site` directory; none of them rebuilds the source.

| Lane | Target | Mechanism |
|---|---|---|
| 1 — primary managed edge | Cloudflare Pages | Git integration watching the **`site` branch** |
| 2 — retained shadow release | CI artifact / any S3-compatible bucket | `release/` retained off-host, 90 days |
| 3 — warm OCI standby | exe.dev or a VPS | `Containerfile` + `compose.yaml`, deployed by image digest |
| 4 — local certification | homelab | the same image on the other architecture, run quarterly |

## The `site` branch is the interface

This is the house output-branch adapter, the same one
`lufs-audio/blog-daniel-ramirez-io` and the rest of the `*.daniel-ramirez.io`
family use. CI builds once, proves the artifact, and force-pushes it to **`site`**.
Whatever is watching that branch deploys it.

```
main (source)  --CI: build -> verify -> package-->  site (verified output)  --pull-->  host
```

There is **no provider API call anywhere in this repo**: no `wrangler`, no
`CLOUDFLARE_API_TOKEN`, no third-party deploy action. `scripts/publish-site` uses
git and nothing else, authenticated by the workflow's own `GITHUB_TOKEN`. That is
the whole point — swapping hosts, or running two in parallel, changes nothing here.

### Cloudflare Pages settings

Create the project from the repository and set:

| Setting | Value |
|---|---|
| Production branch | `site` |
| Framework preset | None |
| Build command | *(empty)* |
| Build output directory | `/` |
| Root directory | `/` |

Then add `workchain.lufs.audio` as a custom domain. Nothing else — the branch
already contains the built site, `_headers`, `_redirects`, `.nojekyll` and
`build.json`.

Confirm the deploy by identity rather than by eye:

```bash
curl -s https://workchain.lufs.audio/build.json | python3 -c 'import json,sys; print(json.load(sys.stdin)["source_sha"])'
git rev-parse origin/main       # the two should agree
```

### Auditing production without trusting the pipeline

Because `publish-site` is a pure copy, the tree on `site` is byte-identical to the
tree the verifier proved. So production can be re-audited from scratch:

```bash
git clone --branch site https://github.com/lufs-audio/workchain-site /tmp/live
python3 scripts/verify /tmp/live          # 27/27, digest matches the release
```

`scripts/verify` ignores `.git/`, so a checkout verifies in place. If that passes,
the bytes a visitor receives are the bytes that were proven — no CI log required.

### Rollback

The `site` branch is disposable build output, so a rollback is a redeploy of a
known-good build, never a rebuild of old source:

- **Preferred:** Actions → `site-release` → *Run workflow* on the known-good commit.
  It rebuilds, re-verifies, and force-pushes that artifact to `site`.
- **Faster:** roll `site` back to its previous commit (`git push -f origin <prev>:site`)
  and let the host redeploy. The artifact is retained as a CI artifact for 90 days too.
- Cloudflare Pages also keeps its own deployment history; promoting a previous Pages
  deployment is a third option, and the fastest of the three.

### Other hosts, unchanged

- **Hostinger and other pull hosts:** point the Git auto-deploy webhook at `site`.
- **Anything at all:** `git clone --branch site --depth 1` into a docroot.

### Expect the edge to rewrite bytes

Cloudflare may modify responses at request time — managed `robots.txt` prepending
is the one most likely to apply here. Per
`website-portability/10-served-provenance-and-edge-rewrites`, that is the feature
working, not a defect:

- keep `robots.txt` in the repository regardless; it is served verbatim beneath
  any managed block, and it is what moves to the next host;
- audit `robots.txt` **semantically** (resolve both per RFC 9309 and compare
  per-agent decisions), never by byte comparison;
- use `build.json` for identity, because it is static and is not a rewrite target;
- record which transform features are enabled on the zone, so a later audit can
  tell injection from regression.

## OCI standby

```bash
./scripts/build && ./scripts/package
docker build -t ghcr.io/lufs-audio/workchain-site:"$(git rev-parse --short HEAD)" .
docker run --rm -p 8080:8080 ghcr.io/lufs-audio/workchain-site:"$(git rev-parse --short HEAD)"
./scripts/smoke --url http://127.0.0.1:8080/
```

Publish multi-arch (`linux/amd64` for exe.dev and VPS hosts, `linux/arm64` for
the Pis and Apple Silicon) and record the resulting digest next to the release.

## Adapter conformance

Two adapters serving the same release must agree. The cheap version of the
conformance test in `website-portability/08`:

```bash
./scripts/smoke --url https://workchain.lufs.audio/ --expect-sha "$SHA"
./scripts/smoke --url http://127.0.0.1:8080/        --expect-sha "$SHA"
diff <(curl -s https://workchain.lufs.audio/build.json) <(curl -s http://127.0.0.1:8080/build.json)
```

Identical `build.json` on both origins proves they are serving the same
deployment — which is also the fastest way to confirm a DNS cutover has landed.
