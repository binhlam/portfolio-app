# Central monitoring stack (production host)

These files mirror `/opt/monitoring` on the private EC2 host (`portfolio-app`). The CD
workflow does not deploy them, so changes are applied by hand and kept here so a rebuilt
host gets the same configuration. The repository-root `docker-compose.yml` and
`infra/monitoring/prometheus.yml` are the separate local-development stack.

| File | On the host |
| --- | --- |
| `docker-compose.yml` | `/opt/monitoring/docker-compose.yml` |
| `prometheus.yml` | `/opt/monitoring/prometheus.yml` |
| `.env.example` | `/opt/monitoring/.env` (Grafana admin credentials; real values stay on the host) |

Grafana reads its provisioning from `/opt/Portfolio/infra/monitoring/grafana/provisioning`,
which the CD workflow keeps up to date.

## Storage limits

Prometheus keeps at most 15 days **or 3 GB**, whichever limit is reached first
(`--storage.tsdb.retention.size=3GB`). The size cap was added on 2026-11-25 after the 16 GB
root volume filled up: the Prometheus volume had grown to 6.8 GB and compaction failed with
`no space left on device`. When the cap took effect, Prometheus deleted its oldest blocks and
kept data from 2026-11-24 12:30 UTC onwards.

## Applying a change

```bash
cd /opt/monitoring
cp -p docker-compose.yml docker-compose.yml.bak-$(date +%Y%m%d)
# copy the updated file from this directory, then:
sudo docker compose config -q
sudo docker compose up -d --no-deps prometheus
```

## Disk alert

`../disk-alert/` installs a systemd timer that checks the root filesystem every 5 minutes and
emails the `portfolio-deploy-alerts` SNS topic at 85% usage or more. It runs on the host,
independently of Prometheus and Docker, so it still works when those are the services that ran out of space.
See the [disk alert notes](../disk-alert/README.md).
