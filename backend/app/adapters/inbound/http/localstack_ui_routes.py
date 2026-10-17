from __future__ import annotations

import os
from typing import Any

import boto3
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel


class StorageModeToggleRequest(BaseModel):
    mode: str


def _get_localstack_endpoint(request: Request) -> str:
    media_storage = getattr(request.app.state, "media_storage", None)
    if media_storage and getattr(media_storage, "s3_endpoint_url", ""):
        return media_storage.s3_endpoint_url
    return os.getenv("S3_ENDPOINT_URL", "").strip() or "http://portfolio-localstack:4566"


def _boto_client(service: str, endpoint_url: str, region: str = "eu-central-1") -> Any:
    return boto3.client(
        service,
        endpoint_url=endpoint_url,
        region_name=region,
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID", "test"),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY", "test"),
    )


def create_localstack_ui_router() -> APIRouter:
    router = APIRouter()

    @router.get("/api/localstack/overview")
    def get_localstack_overview(request: Request) -> dict[str, Any]:
        endpoint = _get_localstack_endpoint(request)
        media_storage = getattr(request.app.state, "media_storage", None)
        region = getattr(media_storage, "aws_region", "eu-central-1") if media_storage else "eu-central-1"

        try:
            ec2 = _boto_client("ec2", endpoint, region)
            iam = _boto_client("iam", endpoint, region)
            logs = _boto_client("logs", endpoint, region)
            s3 = _boto_client("s3", endpoint, region)

            vpcs = [
                {
                    "vpc_id": v["VpcId"],
                    "cidr_block": v["CidrBlock"],
                    "state": v["State"],
                    "is_default": v.get("IsDefault", False),
                    "name": next((t["Value"] for t in v.get("Tags", []) if t["Key"] == "Name"), "-"),
                }
                for v in ec2.describe_vpcs().get("Vpcs", [])
                if not v.get("IsDefault", False)
            ]

            subnets = [
                {
                    "subnet_id": s["SubnetId"],
                    "vpc_id": s["VpcId"],
                    "cidr_block": s["CidrBlock"],
                    "az": s["AvailabilityZone"],
                    "public_ip_on_launch": s.get("MapPublicIpOnLaunch", False),
                    "name": next((t["Value"] for t in s.get("Tags", []) if t["Key"] == "Name"), "-"),
                    "tier": next((t["Value"] for t in s.get("Tags", []) if t["Key"] == "Tier"), "-"),
                }
                for s in ec2.describe_subnets().get("Subnets", [])
                if s["CidrBlock"].startswith("10.0.")
            ]

            route_tables = []
            for rt in ec2.describe_route_tables().get("RouteTables", []):
                name = next((t["Value"] for t in rt.get("Tags", []) if t["Key"] == "Name"), "")
                if not name:
                    continue
                routes = [
                    {
                        "destination": r.get("DestinationCidrBlock", ""),
                        "target": r.get("GatewayId") or r.get("NetworkInterfaceId") or r.get("InstanceId") or "local",
                        "state": r.get("State", "active"),
                    }
                    for r in rt.get("Routes", [])
                ]
                route_tables.append({"route_table_id": rt["RouteTableId"], "name": name, "routes": routes})

            security_groups = []
            for sg in ec2.describe_security_groups().get("SecurityGroups", []):
                if sg["GroupName"] == "default":
                    continue
                ingress = [
                    {
                        "protocol": p.get("IpProtocol", "-1"),
                        "port_range": "ALL"
                        if p.get("IpProtocol") == "-1"
                        else f"{p.get('FromPort', '*')}-{p.get('ToPort', '*')}",
                        "sources": [r["CidrIp"] for r in p.get("IpRanges", [])]
                        + [g["GroupId"] for g in p.get("UserIdGroupPairs", [])],
                        "description": next(
                            (r.get("Description", "") for r in p.get("IpRanges", []) if r.get("Description")),
                            next(
                                (
                                    g.get("Description", "")
                                    for g in p.get("UserIdGroupPairs", [])
                                    if g.get("Description")
                                ),
                                "",
                            ),
                        ),
                    }
                    for p in sg.get("IpPermissions", [])
                ]
                security_groups.append(
                    {
                        "group_id": sg["GroupId"],
                        "group_name": sg["GroupName"],
                        "description": sg.get("Description", ""),
                        "ingress": ingress,
                    }
                )

            eips = {
                a.get("InstanceId"): a.get("PublicIp")
                for a in ec2.describe_addresses().get("Addresses", [])
                if a.get("InstanceId")
            }

            instances = []
            for res in ec2.describe_instances().get("Reservations", []):
                for inst in res.get("Instances", []):
                    iid = inst["InstanceId"]
                    instances.append(
                        {
                            "instance_id": iid,
                            "name": next((t["Value"] for t in inst.get("Tags", []) if t["Key"] == "Name"), "-"),
                            "role": next((t["Value"] for t in inst.get("Tags", []) if t["Key"] == "Role"), "-"),
                            "instance_type": inst["InstanceType"],
                            "ami": inst["ImageId"],
                            "state": inst["State"]["Name"],
                            "private_ip": inst.get("PrivateIpAddress", "-"),
                            "public_ip": eips.get(iid) or inst.get("PublicIpAddress", "-"),
                            "subnet_id": inst.get("SubnetId", "-"),
                            "source_dest_check": inst.get("SourceDestCheck", True),
                        }
                    )

            iam_roles = [
                {
                    "role_name": r["RoleName"],
                    "arn": r["Arn"],
                    "created": r["CreateDate"].isoformat() if hasattr(r.get("CreateDate"), "isoformat") else "",
                }
                for r in iam.list_roles().get("Roles", [])
                if r["RoleName"].startswith("portfolio-")
            ]

            log_groups = [
                {
                    "name": lg["logGroupName"],
                    "retention_days": lg.get("retentionInDays", "Never expire"),
                    "arn": lg.get("arn", ""),
                }
                for lg in logs.describe_log_groups().get("logGroups", [])
            ]

            buckets_data = []
            for b in s3.list_buckets().get("Buckets", []):
                bname = b["Name"]
                objs = s3.list_objects_v2(Bucket=bname).get("Contents", [])
                total_size = sum(o.get("Size", 0) for o in objs)
                sample_objects = [
                    {
                        "key": o["Key"],
                        "size_kb": round(o.get("Size", 0) / 1024, 1),
                        "last_modified": o["LastModified"].isoformat()
                        if hasattr(o.get("LastModified"), "isoformat")
                        else "",
                        "url": f"http://localhost:4566/{bname}/{o['Key']}",
                    }
                    for o in objs
                ]
                buckets_data.append(
                    {
                        "name": bname,
                        "object_count": len(objs),
                        "total_size_mb": round(total_size / (1024 * 1024), 2),
                        "objects": sample_objects,
                    }
                )

            return {
                "status": "connected",
                "endpoint": endpoint,
                "region": region,
                "active_media_storage_mode": media_storage.storage_mode if media_storage else "repository",
                "vpcs": vpcs,
                "subnets": subnets,
                "route_tables": route_tables,
                "security_groups": security_groups,
                "instances": instances,
                "iam_roles": iam_roles,
                "log_groups": log_groups,
                "s3_buckets": buckets_data,
            }
        except Exception as exc:
            return {
                "status": "error",
                "endpoint": endpoint,
                "message": str(exc),
                "active_media_storage_mode": media_storage.storage_mode if media_storage else "repository",
            }

    @router.post("/api/localstack/storage-mode")
    def toggle_storage_mode(payload: StorageModeToggleRequest, request: Request) -> dict[str, str]:
        if payload.mode not in ("repository", "s3"):
            raise HTTPException(status_code=400, detail="Mode must be 'repository' or 's3'")
        media_storage = getattr(request.app.state, "media_storage", None)
        if media_storage is None:
            raise HTTPException(status_code=500, detail="MediaStorageAdapter not initialized")

        if payload.mode == "s3":
            media_storage.use_s3 = True
            if not media_storage.s3_bucket_name:
                media_storage.s3_bucket_name = "portfolio-media-prod-000000000000"
            if not media_storage.s3_endpoint_url:
                media_storage.s3_endpoint_url = "http://portfolio-localstack:4566"
            if not media_storage.cdn_base_url:
                media_storage.cdn_base_url = f"http://localhost:4566/{media_storage.s3_bucket_name}"
        else:
            media_storage.use_s3 = False

        return {
            "active_media_storage_mode": media_storage.storage_mode,
            "remote_base_url": media_storage.remote_base_url,
        }

    @router.get("/localstack-ui", response_class=HTMLResponse, include_in_schema=False)
    def localstack_console_ui() -> HTMLResponse:
        return HTMLResponse(_LOCALSTACK_UI_HTML)

    return router


_LOCALSTACK_UI_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>LocalStack AWS Console — Portfolio Infrastructure</title>
  <style>
    :root {
      --bg: #0f172a;
      --panel: #1e293b;
      --panel-border: #334155;
      --text: #f8fafc;
      --muted: #94a3b8;
      --accent: #f59e0b;
      --green: #10b981;
      --blue: #38bdf8;
      --purple: #a855f7;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }
    header {
      background: #090d16;
      border-bottom: 1px solid var(--panel-border);
      padding: 16px 28px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 16px;
    }
    .brand {
      display: flex;
      align-items: center;
      gap: 12px;
    }
    .brand-badge {
      background: var(--accent);
      color: #000;
      font-weight: 800;
      padding: 4px 10px;
      border-radius: 6px;
      font-size: 13px;
      letter-spacing: 0.5px;
    }
    .brand h1 {
      font-size: 18px;
      margin: 0;
      font-weight: 700;
    }
    .controls {
      display: flex;
      align-items: center;
      gap: 12px;
      flex-wrap: wrap;
    }
    .pill {
      background: var(--panel);
      border: 1px solid var(--panel-border);
      padding: 6px 12px;
      border-radius: 999px;
      font-size: 13px;
      display: inline-flex;
      align-items: center;
      gap: 8px;
    }
    .dot {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: var(--green);
      display: inline-block;
    }
    button.btn {
      background: var(--blue);
      color: #0f172a;
      border: none;
      padding: 8px 14px;
      border-radius: 6px;
      font-weight: 600;
      font-size: 13px;
      cursor: pointer;
      transition: opacity 0.15s;
    }
    button.btn:hover { opacity: 0.9; }
    button.btn-secondary {
      background: var(--panel);
      color: var(--text);
      border: 1px solid var(--panel-border);
    }
    main {
      max-width: 1560px;
      margin: 0 auto;
      padding: 24px 28px 60px;
    }
    .kpi-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
      gap: 16px;
      margin-bottom: 24px;
    }
    .kpi-card {
      background: var(--panel);
      border: 1px solid var(--panel-border);
      border-radius: 10px;
      padding: 16px 20px;
    }
    .kpi-label {
      color: var(--muted);
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: 0.6px;
    }
    .kpi-value {
      font-size: 26px;
      font-weight: 700;
      margin-top: 4px;
    }
    .kpi-sub {
      font-size: 12px;
      color: var(--muted);
      margin-top: 2px;
    }
    .section-grid {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 20px;
      margin-bottom: 24px;
    }
    @media (max-width: 1100px) {
      .section-grid { grid-template-columns: 1fr; }
    }
    .card {
      background: var(--panel);
      border: 1px solid var(--panel-border);
      border-radius: 10px;
      padding: 20px;
      margin-bottom: 20px;
    }
    .card h2 {
      margin: 0 0 14px 0;
      font-size: 16px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      border-bottom: 1px solid var(--panel-border);
      padding-bottom: 10px;
    }
    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 13px;
    }
    th, td {
      text-align: left;
      padding: 10px 8px;
      border-bottom: 1px solid rgba(255,255,255,0.06);
    }
    th {
      color: var(--muted);
      font-weight: 600;
      font-size: 12px;
      text-transform: uppercase;
    }
    code {
      background: rgba(15, 23, 42, 0.7);
      padding: 2px 6px;
      border-radius: 4px;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 12px;
      color: #38bdf8;
    }
    .tag {
      display: inline-block;
      padding: 2px 8px;
      border-radius: 4px;
      font-size: 11px;
      font-weight: 600;
    }
    .tag-green { background: rgba(16, 185, 129, 0.15); color: #34d399; }
    .tag-amber { background: rgba(245, 158, 11, 0.15); color: #fbbf24; }
    .tag-blue  { background: rgba(56, 189, 248, 0.15); color: #38bdf8; }
    .s3-gallery {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(210px, 1fr));
      gap: 14px;
      margin-top: 14px;
      max-height: 520px;
      overflow-y: auto;
      padding-right: 4px;
    }
    .s3-item {
      background: #0f172a;
      border: 1px solid var(--panel-border);
      border-radius: 8px;
      overflow: hidden;
      display: flex;
      flex-direction: column;
    }
    .s3-item img {
      width: 100%;
      height: 130px;
      object-fit: cover;
      background: #000;
    }
    .s3-meta {
      padding: 8px 10px;
      font-size: 11px;
      word-break: break-all;
    }
    .s3-meta a {
      color: var(--blue);
      text-decoration: none;
      font-weight: 600;
    }
  </style>
</head>
<body>
  <header>
    <div class="brand">
      <span class="brand-badge">AWS LOCALSTACK</span>
      <h1>Portfolio Cloud Infrastructure Explorer (eu-central-1)</h1>
    </div>
    <div class="controls">
      <span class="pill"><span class="dot"></span> <span id="conn-status">Connecting...</span></span>
      <span class="pill">Active Media Mode: <strong id="active-mode" style="color: var(--accent)">...</strong></span>
      <button class="btn" id="toggle-mode-btn" onclick="toggleStorageMode()">Switch Media Mode</button>
      <button class="btn btn-secondary" onclick="loadOverview()">↻ Refresh</button>
      <a href="/admin/analytics" style="color: var(--muted); text-decoration: none; font-size: 13px; margin-left: 8px;">← Back to Admin</a>
    </div>
  </header>

  <main>
    <div class="kpi-grid" id="kpi-grid"></div>

    <div class="section-grid">
      <div class="card">
        <h2><span>EC2 Instances (Public Bastion/NAT & Private Core)</span> <span class="tag tag-green">Terraform Managed</span></h2>
        <div id="ec2-table">Loading...</div>
      </div>

      <div class="card">
        <h2><span>VPC & Subnets (10.0.0.0/16)</span> <span class="tag tag-blue">eu-central-1a</span></h2>
        <div id="vpc-table">Loading...</div>
      </div>
    </div>

    <div class="section-grid">
      <div class="card">
        <h2><span>Route Tables (IGW & Linux NAT Instance Routing)</span></h2>
        <div id="rt-table">Loading...</div>
      </div>

      <div class="card">
        <h2><span>IAM Roles & CloudWatch Log Groups</span></h2>
        <div id="iam-logs-table">Loading...</div>
      </div>
    </div>

    <div class="card">
      <h2><span>Security Group Firewall Rules (public-sg & private-sg)</span></h2>
      <div id="sg-table">Loading...</div>
    </div>

    <div class="card">
      <h2>
        <span>S3 Bucket Browser (<code id="bucket-title">portfolio-media-prod-000000000000</code>)</span>
        <input type="text" id="s3-filter" placeholder="Filter images by filename..." oninput="renderS3Objects()" style="background:#0f172a;border:1px solid var(--panel-border);color:#fff;padding:6px 12px;border-radius:6px;font-size:13px;width:260px;" />
      </h2>
      <div id="s3-summary" style="font-size: 13px; color: var(--muted); margin-bottom: 8px;"></div>
      <div class="s3-gallery" id="s3-gallery"></div>
    </div>
  </main>

  <script>
    let currentData = null;

    async function loadOverview() {
      const res = await fetch('/api/localstack/overview');
      const data = await res.json();
      currentData = data;

      document.getElementById('conn-status').textContent =
        data.status === 'connected' ? `Connected (${data.region})` : `Error: ${data.message}`;
      document.getElementById('active-mode').textContent =
        data.active_media_storage_mode === 's3' ? 'AWS S3 (LocalStack)' : 'Repository (Local Files)';
      document.getElementById('toggle-mode-btn').textContent =
        data.active_media_storage_mode === 's3' ? 'Switch to Repository Mode' : 'Switch to S3 Mode';

      const bucket = (data.s3_buckets && data.s3_buckets[0]) || { name: '-', object_count: 0, total_size_mb: 0, objects: [] };

      document.getElementById('kpi-grid').innerHTML = `
        <div class="kpi-card"><div class="kpi-label">VPCs & Subnets</div><div class="kpi-value">${(data.vpcs||[]).length} / ${(data.subnets||[]).length}</div><div class="kpi-sub">10.0.0.0/16 (Public + Private)</div></div>
        <div class="kpi-card"><div class="kpi-label">EC2 Instances</div><div class="kpi-value">${(data.instances||[]).length}</div><div class="kpi-sub">t4g.nano Edge + t3.small Core</div></div>
        <div class="kpi-card"><div class="kpi-label">Security Groups</div><div class="kpi-value">${(data.security_groups||[]).length}</div><div class="kpi-sub">public-sg + private-sg</div></div>
        <div class="kpi-card"><div class="kpi-label">IAM & Log Groups</div><div class="kpi-value">${(data.iam_roles||[]).length} / ${(data.log_groups||[]).length}</div><div class="kpi-sub">Least-Privilege S3 + CloudWatch</div></div>
        <div class="kpi-card"><div class="kpi-label">S3 Media Objects</div><div class="kpi-value">${bucket.object_count}</div><div class="kpi-sub">${bucket.total_size_mb} MB in ${bucket.name}</div></div>
      `;

      document.getElementById('ec2-table').innerHTML = `
        <table>
          <thead><tr><th>Name</th><th>Instance ID</th><th>Type</th><th>Private IP</th><th>Public Elastic IP</th><th>NAT Source/Dest Check</th><th>State</th></tr></thead>
          <tbody>
            ${(data.instances||[]).map(i => `
              <tr>
                <td><strong>${i.name}</strong><br/><span style="color:var(--muted);font-size:11px">${i.role}</span></td>
                <td><code>${i.instance_id}</code></td>
                <td><span class="tag tag-amber">${i.instance_type}</span></td>
                <td><code>${i.private_ip}</code></td>
                <td><code>${i.public_ip}</code></td>
                <td>${i.source_dest_check ? 'Enabled' : '<span class="tag tag-green">Disabled (NAT Active)</span>'}</td>
                <td><span class="tag tag-green">${i.state}</span></td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      `;

      document.getElementById('vpc-table').innerHTML = `
        <table>
          <thead><tr><th>Subnet Name</th><th>Subnet ID</th><th>CIDR Block</th><th>Tier</th><th>Auto Public IP</th></tr></thead>
          <tbody>
            ${(data.subnets||[]).map(s => `
              <tr>
                <td><strong>${s.name}</strong></td>
                <td><code>${s.subnet_id}</code></td>
                <td><code>${s.cidr_block}</code></td>
                <td><span class="tag ${s.tier === 'Public' ? 'tag-blue' : 'tag-amber'}">${s.tier}</span></td>
                <td>${s.public_ip_on_launch ? 'Yes' : 'No (Isolated)'}</td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      `;

      document.getElementById('rt-table').innerHTML = `
        <table>
          <thead><tr><th>Route Table</th><th>ID</th><th>Routes (Destination → Target)</th></tr></thead>
          <tbody>
            ${(data.route_tables||[]).map(rt => `
              <tr>
                <td><strong>${rt.name}</strong></td>
                <td><code>${rt.route_table_id}</code></td>
                <td>${rt.routes.map(r => `<div><code>${r.destination}</code> → <code>${r.target}</code></div>`).join('')}</td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      `;

      document.getElementById('iam-logs-table').innerHTML = `
        <table>
          <thead><tr><th>Type</th><th>Name / Identifier</th><th>Details</th></tr></thead>
          <tbody>
            ${(data.iam_roles||[]).map(r => `
              <tr>
                <td><span class="tag tag-amber">IAM Role</span></td>
                <td><strong>${r.role_name}</strong></td>
                <td><code>${r.arn}</code></td>
              </tr>
            `).join('')}
            ${(data.log_groups||[]).map(lg => `
              <tr>
                <td><span class="tag tag-blue">CloudWatch Logs</span></td>
                <td><code>${lg.name}</code></td>
                <td>Retention: ${lg.retention_days} days</td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      `;

      document.getElementById('sg-table').innerHTML = `
        <table>
          <thead><tr><th>Security Group</th><th>Group ID</th><th>Inbound Rules</th></tr></thead>
          <tbody>
            ${(data.security_groups||[]).map(sg => `
              <tr>
                <td><strong>${sg.group_name}</strong><br/><span style="color:var(--muted);font-size:11px">${sg.description}</span></td>
                <td><code>${sg.group_id}</code></td>
                <td>
                  ${sg.ingress.map(r => `
                    <div style="margin-bottom:4px;">
                      <span class="tag tag-green">${r.protocol.toUpperCase()} : ${r.port_range}</span>
                      from <code>${r.sources.join(', ')}</code>
                      <span style="color:var(--muted);font-size:12px">— ${r.description}</span>
                    </div>
                  `).join('')}
                </td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      `;

      renderS3Objects();
    }

    function renderS3Objects() {
      if (!currentData || !currentData.s3_buckets || !currentData.s3_buckets[0]) return;
      const bucket = currentData.s3_buckets[0];
      const filter = (document.getElementById('s3-filter').value || '').toLowerCase();
      const objects = bucket.objects.filter(o => o.key.toLowerCase().includes(filter));

      document.getElementById('bucket-title').textContent = bucket.name;
      document.getElementById('s3-summary').textContent =
        `Showing ${objects.length} of ${bucket.object_count} objects (${bucket.total_size_mb} MB total) stored in LocalStack S3`;

      document.getElementById('s3-gallery').innerHTML = objects.map(o => `
        <div class="s3-item">
          <a href="${o.url}" target="_blank" rel="noreferrer">
            <img src="${o.url}" alt="${o.key}" loading="lazy" />
          </a>
          <div class="s3-meta">
            <a href="${o.url}" target="_blank" rel="noreferrer">${o.key.replace(/^images\\//, '')}</a>
            <div style="color:var(--muted);margin-top:2px;">${o.size_kb} KB</div>
          </div>
        </div>
      `).join('');
    }

    async function toggleStorageMode() {
      if (!currentData) return;
      const nextMode = currentData.active_media_storage_mode === 's3' ? 'repository' : 's3';
      await fetch('/api/localstack/storage-mode', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Origin': window.location.origin },
        body: JSON.stringify({ mode: nextMode })
      });
      await loadOverview();
    }

    loadOverview();
  </script>
</body>
</html>
"""
