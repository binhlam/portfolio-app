import re
with open("backend/app/adapters/inbound/http/analytics_routes.py", "r") as f:
    content = f.read()

new_track = """
@router.post("/track")
async def track_view(request: Request, body: TrackRequest):
    ip = request.client.host if request.client else "unknown"
    
    # Check headers for real IP (Cloudflare, Ngrok, etc)
    forwarded_for = request.headers.get("x-forwarded-for")
    real_ip = request.headers.get("x-real-ip")
    cf_ip = request.headers.get("cf-connecting-ip")
    
    if cf_ip:
        ip = cf_ip
    elif real_ip:
        ip = real_ip
    elif forwarded_for:
        # x-forwarded-for can be a list of IPs, the first one is the original client
        ips = [i.strip() for i in forwarded_for.split(",")]
        # find the first non-local IP if possible
        public_ips = [i for i in ips if not i.startswith("127.") and not i.startswith("192.168.") and not i.startswith("10.")]
        if public_ips:
            ip = public_ips[0]
        else:
            ip = ips[0]

    # If it's still local and we want to simulate a public IP for testing:
    # We can fetch the machine's public IP
    if ip in ("127.0.0.1", "::1", "localhost") or ip.startswith("192.168.") or ip.startswith("10."):
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get("https://api64.ipify.org?format=json", timeout=2.0)
                ip = resp.json().get("ip", ip)
        except Exception:
            pass

    country = await get_country_from_ip(ip)

    sessions: async_sessionmaker[AsyncSession] = request.app.state.sessions
    async with sessions() as session:
"""

content = re.sub(
    r'@router.post\("/track"\)\nasync def track_view.*?async with sessions\(\) as session:',
    new_track.strip(),
    content,
    flags=re.DOTALL
)

with open("backend/app/adapters/inbound/http/analytics_routes.py", "w") as f:
    f.write(content)

