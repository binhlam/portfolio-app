# Host disk alert

A systemd timer on the private EC2 host runs `portfolio-disk-alert.sh` every 5 minutes.
When the root filesystem reaches `DISK_ALERT_THRESHOLD` (85%), it publishes to the
`portfolio-deploy-alerts` SNS topic, which emails the subscribed address. While usage stays
high it repeats at most every 6 hours, and it sends one recovery message when usage drops
below the threshold. It uses the instance role's existing `sns:Publish` permission and does
not depend on Prometheus, Grafana or Docker.

## Install or update (on the host)

```bash
cd /opt/Portfolio/infra/monitoring/disk-alert
sudo ./install.sh
```

`install.sh` copies the script and units and enables the timer. It creates
`/etc/portfolio-disk-alert.env` from the example only if that file does not exist yet.

## Check it

```bash
systemctl list-timers portfolio-disk-alert.timer
journalctl -u portfolio-disk-alert.service -n 20
# Show what would be sent without publishing, using a threshold the disk already exceeds:
sudo env DISK_ALERT_DRY_RUN=1 DISK_ALERT_THRESHOLD=1 DISK_ALERT_STATE_DIR=/tmp/disk-alert-dry /usr/local/bin/portfolio-disk-alert
```

## Test

`test_disk_alert.sh` replaces `df`, `aws` and `docker` with stubs and checks the alert,
repeat suppression, recovery and dry-run paths. It never calls AWS.
