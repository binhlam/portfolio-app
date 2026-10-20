import json,statistics,collections,pathlib
root=pathlib.Path('.local/results/chatbot-evaluation')
report={}
for filename in ['controlled','routing-stream']:
 rows=json.loads((root/(filename+'.json')).read_text());groups={}
 for variant in dict.fromkeys(r['variant'] for r in rows):
  x=[r for r in rows if r['variant']==variant]; tool=[]
  for r in x:
   trace={t['step']:t['elapsed_ms'] for t in r['trace']};tool.append(trace['tool_result']-trace['tool_call'])
  groups[variant]={'n':len(x),'total_median_ms':statistics.median(r['total_ms'] for r in x),'total_min_ms':min(r['total_ms'] for r in x),'total_max_ms':max(r['total_ms'] for r in x),'first_text_median_ms':statistics.median(r['first_text_ms'] for r in x),'selection_median_ms':statistics.median(next(c['ms'] for c in r['provider_calls'] if c['phase']=='selection') for r in x),'answer_median_ms':statistics.median(next(c['ms'] for c in r['provider_calls'] if c['phase']=='answer') for r in x),'mcp_median_ms':statistics.median(tool),'sql_queries':sum(r['sql_queries'] for r in x),'hits':sum(r['cache_hits'] for r in x),'misses':sum(r['cache_misses'] for r in x),'provider_fraction_median':statistics.median(sum(c['ms'] for c in r['provider_calls'])/r['total_ms'] for r in x),'per_case':{case:{'total_median_ms':statistics.median(r['total_ms'] for r in x if r['case']==case),'first_text_median_ms':statistics.median(r['first_text_ms'] for r in x if r['case']==case)} for case in dict.fromkeys(r['case'] for r in x)}}
 report[filename]=groups
model_counts=collections.Counter();tokens=collections.Counter();finish=collections.Counter()
for fn in ['pilot','controlled','routing-stream','quality','deduplication']:
 p=root/(fn+'.json')
 if not p.exists():continue
 for row in json.loads(p.read_text()):
  for c in row['provider_calls']:
   model_counts[c.get('model_version','failed')]+=1
   for k in ['prompt_token_count','candidates_token_count','thoughts_token_count','cached_content_token_count']:tokens[k]+=c.get('usage',{}).get(k,0) or 0
   finish.update(c.get('finish_reasons',[]))
report.update(recorded_model_counts=dict(model_counts),recorded_tokens=dict(tokens),finish_reasons=dict(finish),note='Deduplication selection calls and actual HTTP probes do not record token usage; totals are not an invoice or complete API usage count.')
p=root/'deduplication.json'
if p.exists():
 d=json.loads(p.read_text());report['deduplication']={v:{'n':len([r for r in d if r['variant']==v]),'median_answer_ms':statistics.median(r['answer_ms'] for r in d if r['variant']==v),'median_input_tokens':statistics.median(r['provider_calls'][0]['usage']['prompt_token_count'] for r in d if r['variant']==v),'median_bytes':statistics.median(r['payload_bytes'] for r in d if r['variant']==v)} for v in set(r['variant'] for r in d)}
(root/'summary.json').write_text(json.dumps(report,indent=2))
print(json.dumps({k:v for k,v in report.items() if k not in ['controlled','routing-stream']},indent=2))
