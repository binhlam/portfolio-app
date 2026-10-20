"""Actual HTTP smoke and bounded concurrency; no streaming prototype injected."""
import asyncio,json,time
from pathlib import Path
import httpx
from chat_eval import CASES,ROOT
TARGET='http://portfolio-chat-eval-http:8000'
async def main():
 rows=[]
 async with httpx.AsyncClient(timeout=90) as c:
  for _ in range(50):
   try:
    if (await c.get(TARGET+'/api/health')).status_code==200:break
   except httpx.HTTPError:pass
   await asyncio.sleep(.2)
  async def one(label,q,pid=None):
   st=time.perf_counter();r=await c.post(TARGET+'/api/chat',json={'question':q,'project_id':pid});data=r.json()
   row={'label':label,'http_status':r.status_code,'total_ms':(time.perf_counter()-st)*1000,'response_bytes':len(r.content),'payload':data}
   rows.append(row);print(json.dumps({k:v for k,v in row.items() if k!='payload'}),flush=True)
  for name,q,pid in CASES:await one(name,q,pid)
  await asyncio.gather(*(one('concurrent-'+str(i),CASES[0][1]) for i in range(6)))
  await one('recovery-after-concurrency',CASES[0][1])
 (ROOT/'http.json').write_text(json.dumps(rows,indent=2,ensure_ascii=False))
asyncio.run(main())
