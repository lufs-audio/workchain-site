# Deployment adapters

A host is an adapter, not an identity. Each lane below consumes the same verified
`release/site` directory; none of them rebuilds the source.

| Lane | Target | Mechanism |
|---|---|---|
| 1 — primary managed edge | Cloudflare Pages | Direct Upload of `release/site` via Wrangler, from CI |
| 2 — retained shadow release | any S3-compatible bucket | versioned `releases/<digest>/` prefix + pointer |
| 3 — warm OCI standby | exe.dev or a VPS | `Containerfile` + `compose.yaml`, deployed by image digest |
| 4 — local certification | homelab | the same image on the other architecture, run quarterly |

## Cloudflare Pages — read this before creating the project

**Create the Pages project in Direct Upload mode.** Cloudflare documents that a
Git-integrated Pages project cannot later be converted to Direct Upload. Choosing
the mode is therefore a one-way decision, and the portability contract wants
production to consume the artifact CI verified rather than bytes a platform built
from source on its own.

Two ways to create it:

```bash
# preferred: create by uploading the first verified release
./scripts/build && ./scripts/package
npx wrangler@4 pages project create workchain-site --production-branch main
npx wrangler@4 pages deploy release/site --project-name workchain-site --branch main
```

Then add `workchain.lufs.audio` as a custom domain on the project, and confirm the
deploy with the identity check rather than by eye:

```bash
./scripts/smoke --url https://workchain.lufs.audio/ --expect-sha "$(git rev-parse HEAD)"
```

CI needs two repository secrets to publish: `CLOUDFLARE_API_TOKEN` (scoped to
*Cloudflare Pages: Edit* on this account only) and `CLOUDFLARE_ACCOUNT_ID`.

`_headers` and `_redirects` are already inside the artifact — they are generated
from `site/headers.yaml` and `site/redirects.yaml` by `scripts/deploy-adapter`,
which `scripts/build` runs. Do not configure headers or redirects in the
Cloudflare dashboard: a rule that exists only in a dashboard does not survive a
move, and `scripts/verify` cannot prove it.

### Transition alternative: an output branch

If Git-integrated Pages is preferred for previews, keep production on the
artifact and disable automatic production builds, or publish the verified output
to a deploy branch that the platform pulls. That is the `output-branch` adapter
from the `hosting-provider-static-deploy` skill; it exists for pull-based hosts
such as Hostinger and works here too. Direct Upload is cleaner for this repo
because there is no build to preview.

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
