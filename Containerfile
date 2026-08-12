# The OCI runtime adapter: it copies the VERIFIED artifact and serves it.
# It does not rebuild the site. `release/site` is produced by scripts/build +
# scripts/verify + scripts/package, so the image and the managed edge serve
# byte-identical content by construction rather than by coincidence.
#
#   ./scripts/build && ./scripts/package
#   docker build -t workchain-site:local .
#   docker run --rm -p 8080:8080 workchain-site:local
#
# Pin NGINX_IMAGE to a resolved digest in release CI once a version is proven.
# syntax=docker/dockerfile:1
ARG NGINX_IMAGE=nginxinc/nginx-unprivileged:1.29-alpine
FROM ${NGINX_IMAGE}

COPY --chown=101:101 release/site/ /usr/share/nginx/html/
COPY --chown=101:101 deploy/nginx/default.conf /etc/nginx/conf.d/default.conf

USER 101:101
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
  CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:8080/healthz"]
