# The official Caddy runtime is retained (ACME, volume paths and entrypoint).
# The executable is built from official Caddy source at a pinned tag with
# the patched x/net module by tools/build-patched-caddy.sh on GitHub Actions.
FROM caddy:2.11.9-alpine

# Alpine fixes for the BusyBox and OpenSSL findings in the runtime image.
# Minimum versions allow later security updates from the same package repositories.
RUN apk add --no-cache \
      'busybox>=1.37.0-r32' \
      'busybox-binsh>=1.37.0-r32' \
      'ssl_client>=1.37.0-r32' \
      'libcrypto3>=3.5.10-r0' \
      'libssl3>=3.5.10-r0'

COPY --chmod=0755 deploy/caddy-patched /usr/bin/caddy
# Normalize executable mode independently of archive/artifact metadata.
# Check before and after the file capability to distinguish permission failures.
RUN chmod 0755 /usr/bin/caddy \
    && ls -l /usr/bin/caddy \
    && /usr/bin/caddy version \
    && setcap cap_net_bind_service=+ep /usr/bin/caddy \
    && getcap /usr/bin/caddy \
    && /usr/bin/caddy version
LABEL org.opencontainers.image.description="Ventry: Caddy v2.11.9 rebuilt with golang.org/x/net v0.62.0"
