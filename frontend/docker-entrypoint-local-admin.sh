#!/bin/sh
set -eu
mkdir -p /etc/nginx/snippets
config=/etc/nginx/snippets/local-admin-proxy.conf
# A blank value deliberately overwrites any untrusted client-supplied header.
token=${DOCKER_LOCAL_ADMIN_PROXY_TOKEN:-}
case "$token" in
  *[!a-f0-9]*) echo "Invalid local proxy configuration" >&2; exit 1 ;;
esac
if [ -n "$token" ] && [ "${#token}" -ne 64 ]; then
  echo "Invalid local proxy configuration" >&2
  exit 1
fi
printf 'proxy_set_header X-Portfolio-Local-Proxy "%s";\n' "$token" > "$config"
chmod 600 "$config"
