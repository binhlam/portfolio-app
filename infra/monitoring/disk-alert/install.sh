#!/usr/bin/env bash
# Install or update the disk alert on the current host. Run with sudo from this directory.
# Keeps an existing /etc/portfolio-disk-alert.env so local threshold changes survive updates.
set -euo pipefail
cd "$(dirname "$0")"
install -m 0755 portfolio-disk-alert.sh /usr/local/bin/portfolio-disk-alert
install -m 0644 portfolio-disk-alert.service portfolio-disk-alert.timer /etc/systemd/system/
if [[ ! -f /etc/portfolio-disk-alert.env ]]; then
  install -m 0644 portfolio-disk-alert.env.example /etc/portfolio-disk-alert.env
fi
systemctl daemon-reload
systemctl enable --now portfolio-disk-alert.timer
systemctl list-timers portfolio-disk-alert.timer --no-pager
