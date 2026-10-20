"""Controlled live Gemini evaluation; public frozen data; local DB/Redis only."""
import asyncio, argparse, json, time, hashlib, statistics, sys
from pathlib import Path
from dataclasses import asdict
from datetime import datetime, timezone
from sqlalchemy import create_engine, event, insert
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from google.genai import types, errors
from app.config import Settings
from app.adapters.outbound.persistence.models import ProjectRecord, AboutProfile
from app.adapters.outbound.persistence.repository import PostgresProjectRepository, PostgresProfileRepository
from app.adapters.inbound.mcp.server import create_mcp_server
from app.adapters.outbound.mcp.client import MCPToolGateway
from app.adapters.outbound.cache.redis_queries import RedisQueries
from app.adapters.outbound.ai.gemini import GeminiLanguageModel
from app.application.use_cases.projects import GetProject,ListProjects
from app.application.use_cases.profile import GetProfile
from app.application.use_cases.answer_project_question import AnswerProjectQuestion

ROOT=Path('/results/chatbot-evaluation')
CASES=[
 ('education','What is Binh studying now? Answer in two sentences.',None),
 ('python','What has Binh implemented with Python? Give two concrete examples and distinguish professional work from coursework. Answer in one short paragraph.',None),
 ('kafka','Explain how product events reach the ERP in this project, what Binh implemented, and which delivery guarantees are not established. Use three short paragraphs.','tiki-product-data-synchronization'),
 ('overview','Summarise Binh\'s backend and integration strengths, with examples, and distinguish professional work from academic projects. Use three short paragraphs.',None),
]
VARIANTS=['no_cache','redis','redis_low','redis_low_stream']
class MeasuredGemini(GeminiLanguageModel):
 def __init__(self,*a,variant,**kw):
  super().__init__(*a,**kw); self.variant=variant;self.calls=[];self.started=0;self.first_text=None
 async def _generate(self,contents,config):
  phase='selection' if config.tools else 'answer'
  if 'low' in self.variant and ('route_low' not in self.variant or phase=='selection'): config=config.model_copy(update={'thinking_config':types.ThinkingConfig(thinking_level='low')})
  for model in self.models:
   started=time.perf_counter();row={'phase':phase,'requested_model':model,'thinking':'low' if 'low' in self.variant and ('route_low' not in self.variant or phase=='selection') else 'default'}
   try:
    if phase=='answer' and 'stream' in self.variant:
     stream=await self.client.aio.models.generate_content_stream(model=model,contents=contents,config=config)
     pieces=[];usage=None;version=None;finish=None;chunks=0
     async for chunk in stream:
      chunks+=1
      if chunk.usage_metadata: usage=chunk.usage_metadata
      if chunk.model_version: version=chunk.model_version
      for candidate in chunk.candidates or []:
       if candidate.finish_reason: finish=candidate.finish_reason
       for part in candidate.content.parts if candidate.content else []:
        if part.text and not part.thought:
         if self.first_text is None: self.first_text=(time.perf_counter()-self.started)*1000
         pieces.append(part.text)
     response=types.GenerateContentResponse(candidates=[types.Candidate(content=types.Content(role='model',parts=[types.Part(text=''.join(pieces))]),finish_reason=finish)],usage_metadata=usage,model_version=version)
     row['chunks']=chunks
    else: response=await self.client.aio.models.generate_content(model=model,contents=contents,config=config)
    row.update(ms=(time.perf_counter()-started)*1000,model_version=response.model_version,usage=response.usage_metadata.model_dump(exclude_none=True) if response.usage_metadata else {},finish_reasons=[str(c.finish_reason) for c in response.candidates or []],ok=True)
    self.calls.append(row);return response
   except errors.APIError as e:
    row.update(ms=(time.perf_counter()-started)*1000,ok=False,code=e.code);self.calls.append(row)
    if e.code in (401,403,429): raise
  raise RuntimeError('All configured models failed; inspect recorded status codes')

async def main(args):
 s=Settings();assert s.postgres_db=='chat_eval'
 if args.seed:
  sync=create_engine(s.database_url.get_secret_value())
  with sync.begin() as c:
   assert c.execute(__import__('sqlalchemy').text('select count(*) from projects')).scalar()==0
   rows=json.loads((ROOT/'projects-public.json').read_text())
   allowed=set(ProjectRecord.__table__.columns.keys())
   for row in rows:
    assert row['status']=='published' and not row['archive']
    c.execute(insert(ProjectRecord).values(**{k:v for k,v in row.items() if k in allowed}))
   p=json.loads((ROOT/'profile-public.json').read_text());p.pop('photo_base64',None)
   c.execute(insert(AboutProfile).values(id='main',**p))
  print('Seeded',len(rows),'public articles into chat_eval');return
 engine=create_async_engine(s.database_url.get_secret_value(),pool_pre_ping=True)
 count=[0]
 @event.listens_for(engine.sync_engine,'before_cursor_execute')
 def sql_count(*a): count[0]+=1
 sessions=async_sessionmaker(engine);repo=PostgresProjectRepository(sessions)
 cache=RedisQueries('redis://redis:6379/1',engine,prefix='chat-eval')
 await cache.invalidate()
 gateways={}
 for label in ['no_cache','redis']:
  server=create_mcp_server(GetProject(repo),ListProjects(repo),GetProfile(PostgresProfileRepository(sessions)),cache=None if label=='no_cache' else cache)
  gateways[label]=MCPToolGateway(server,cache_discovery=label!='no_cache')
  await gateways[label].discover()
  for tool,kw in [('get_profile_info',{}),('get_skill_evidence',{'skill':'Python'}),('get_engineering_background',{}),('get_project',{'project_id':'tiki-product-data-synchronization'})]: await gateways[label].call(tool,kw)
 models=[x.strip() for x in s.gemini_models.split(',') if x.strip()]
 variants=args.variants.split(',') if args.variants else VARIANTS
 model_map=json.loads(Path(args.model_map).read_text()) if args.model_map else {}
 clients={v:MeasuredGemini(s.gemini_api_key.get_secret_value(),model_map.get(v,models),60,variant=v) for v in variants}
 out=ROOT/(args.output+'.json');rows=[]
 cases=CASES[:args.cases]
 if args.pilot: cases=[CASES[0],CASES[2]]
 variants=variants if not args.pilot else ['redis','redis_low','redis_low_stream']
 for repeat in range(args.repeats):
  for case_index,(case,question,project) in enumerate(cases):
   shift=(repeat+case_index)%len(variants);order=variants[shift:]+variants[:shift]
   for variant in order:
    model=clients[variant];model.calls=[];model.first_text=None
    gateway=gateways['no_cache' if variant=='no_cache' else 'redis']
    before=count[0];hits=cache.hits;misses=cache.misses
    row={'repeat':repeat,'case':case,'variant':variant,'question':question,'project_id':project,'at':datetime.now(timezone.utc).isoformat()}
    model.started=time.perf_counter()
    try:
     result=await AnswerProjectQuestion(model,gateway).execute(question,project)
     row.update(total_ms=(time.perf_counter()-model.started)*1000,status=result.status,answer=result.answer,sources=result.sources,trace=[asdict(t) for t in result.trace])
     row['first_text_ms']=model.first_text if model.first_text is not None else row['total_ms']
     row['response_bytes']=len(json.dumps(asdict(result),ensure_ascii=False).encode())
    except Exception as e:
     row.update(total_ms=(time.perf_counter()-model.started)*1000,error=type(e).__name__)
    row.update(provider_calls=model.calls,sql_queries=count[0]-before,cache_hits=cache.hits-hits,cache_misses=cache.misses-misses)
    rows.append(row);out.write_text(json.dumps(rows,indent=2,ensure_ascii=False))
    print(json.dumps({k:v for k,v in row.items() if k in ['case','variant','total_ms','first_text_ms','error','status','sql_queries','cache_hits','cache_misses']}),flush=True)
    if 'error' in row:
     print('Stopped after failed request',flush=True);break
   else: continue
   break
  else: continue
  break
 for client in clients.values(): await client.close()
 await cache.close();await engine.dispose()

if __name__ == "__main__":
 p=argparse.ArgumentParser();p.add_argument('--model-map');p.add_argument('--variants');p.add_argument('--seed',action='store_true');p.add_argument('--pilot',action='store_true');p.add_argument('--repeats',type=int,default=1);p.add_argument('--cases',type=int,default=4);p.add_argument('--output',default='pilot');asyncio.run(main(p.parse_args()))
