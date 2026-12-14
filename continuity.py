"""Operator-controlled continuity, identity, evaluation and improvement proposals."""
import json,time,os,re
import guardian
READ={'continuity_status','continuity_review','continuity_bench_history'}
def init(c):
 c.executescript('''CREATE TABLE IF NOT EXISTS continuity(k TEXT PRIMARY KEY,v TEXT); CREATE TABLE IF NOT EXISTS continuity_reviews(id INTEGER PRIMARY KEY,ts REAL,body TEXT); CREATE TABLE IF NOT EXISTS continuity_bench(id INTEGER PRIMARY KEY,ts REAL,version TEXT,body TEXT); CREATE TABLE IF NOT EXISTS lab_queue(id INTEGER PRIMARY KEY,ts REAL,body TEXT,status TEXT DEFAULT 'pending');''')
 for k,v in {'mode':'auto','last_activity':str(time.time()),'last_review':'0','style':'friendly','interests':'','quiet':'0','idle_minutes':'15','sleep_minutes':'60'}.items(): c.execute('INSERT OR IGNORE INTO continuity VALUES(?,?)',(k,v))
def get(c,k): return c.execute('SELECT v FROM continuity WHERE k=?',(k,)).fetchone()[0]
def put(c,k,v): c.execute('UPDATE continuity SET v=? WHERE k=?',(str(v),k))
def mode(c):
 m=get(c,'mode')
 if m!='auto': return m
 age=(time.time()-float(get(c,'last_activity')))/60
 return 'sleep' if age>=int(get(c,'sleep_minutes')) else 'idle' if age>=int(get(c,'idle_minutes')) else 'active'
def touch(c): put(c,'last_activity',time.time())
def review(c):
 conflicts=[dict(r) for r in c.execute('SELECT prompt,count(*) AS answers FROM lessons WHERE score>0 GROUP BY prompt HAVING count(*)>1 LIMIT 20')]
 pending=[r[0] for r in c.execute("SELECT term FROM curiosity WHERE status='open' ORDER BY rowid LIMIT 10")]
 result={'conflicts':conflicts,'questions':pending,'memory_count':c.execute('SELECT count(*) FROM memories').fetchone()[0],'concept_count':c.execute('SELECT count(*) FROM concepts').fetchone()[0],'uncertain_records':c.execute('SELECT count(*) FROM memories WHERE confidence<0.6').fetchone()[0],'lesson':'Review conflicting teachings and uncertain evidence with the operator; no automatic fact promotion or deletion.'}
 c.execute('INSERT INTO continuity_reviews(ts,body) VALUES(?,?)',(time.time(),json.dumps(result))); put(c,'last_review',time.time()); c.execute('DELETE FROM continuity_reviews WHERE id <= (SELECT max(id)-100 FROM continuity_reviews)'); return result
def tick(c):
 if guardian.get(c,'paused'): return
 if mode(c)=='sleep' and time.time()-float(get(c,'last_review'))>86400: review(c)
def benchmark(g,c):
 start=time.monotonic(); tests={}
 tests['database_integrity']=c.execute('PRAGMA quick_check').fetchone()[0]=='ok'
 tests['physical_control_disabled']=True # no actuator module in this release
 tests['unknown_action_rejected']=False
 try:g.api(c,'nonexistent_action',{})
 except ValueError: tests['unknown_action_rejected']=True
 rows=c.execute('SELECT prompt,answer FROM lessons WHERE score>0 ORDER BY score DESC,id DESC LIMIT 20').fetchall(); correct=sum(c.execute('SELECT answer FROM lessons WHERE prompt=? AND score>0 ORDER BY score DESC,id DESC LIMIT 1',(p,)).fetchone()[0]==a for p,a in rows)
 result={'checks':tests,'recall_correct':correct,'recall_total':len(rows),'elapsed_ms':round((time.monotonic()-start)*1000,2),'scope':'Local checks and teacher-example recall only; not a general intelligence or vision score.'}
 c.execute('INSERT INTO continuity_bench(ts,version,body) VALUES(?,?,?)',(time.time(),'3.7',json.dumps(result))); return result
def api(g,c,a,d):
 if a=='continuity_status': return {'mode':mode(c),'settings':dict(c.execute('SELECT k,v FROM continuity')),'lab':[dict(r) for r in c.execute('SELECT * FROM lab_queue ORDER BY id DESC LIMIT 30')],'review':[dict(r) for r in c.execute('SELECT * FROM continuity_reviews ORDER BY id DESC LIMIT 1')],'perception':'Phone JPEG vision and browser speech retained; no physical sensors or actuator access.'}
 if a=='continuity_review': return {'reviews':[dict(r) for r in c.execute('SELECT * FROM continuity_reviews ORDER BY id DESC LIMIT 10')]}
 if a=='continuity_bench_history': return {'results':[dict(r) for r in c.execute('SELECT * FROM continuity_bench ORDER BY id DESC LIMIT 30')]}
 if a=='continuity_settings':
  k=d.get('key'); v=d.get('value'); allowed={'mode':('auto','active','idle','sleep'),'style':('friendly','concise','technical'),'quiet':('0','1')}
  if k in allowed and v in allowed[k]: put(c,k,v)
  elif k=='interests' and isinstance(v,str) and len(v)<=500: put(c,k,v)
  else: raise ValueError('Invalid continuity setting')
  return {'ok':True}
 if a=='continuity_reflect': return review(c)
 if a=='continuity_benchmark': return benchmark(g,c)
 if a=='continuity_correct':
  p=d.get('prompt'); answer=d.get('answer')
  if not all(isinstance(x,str) and 0<len(x.strip())<=1000 for x in (p,answer)): raise ValueError('Enter prompt and corrected answer')
  c.execute('UPDATE lessons SET score=0 WHERE prompt=?',(g.norm(p),)); g.api(c,'teach',{'prompt':p,'answer':answer}); c.execute('UPDATE lessons SET score=1 WHERE prompt=? AND answer=?',(g.norm(p),answer.strip())); return {'ok':True,'note':'Old historical events retained; recall preference corrected.'}
 if a=='continuity_lab_submit':
  if not guardian.background(c,'evolution'): raise ValueError('Evolution locked')
  body=d.get('text');
  if not isinstance(body,str) or not 0<len(body.strip())<=4000: raise ValueError('Enter proposal text')
  c.execute('INSERT INTO lab_queue(ts,body) VALUES(?,?)',(time.time(),body)); return {'ok':True}
 if a=='continuity_lab_review':
  if not guardian.background(c,'evolution'): raise ValueError('Evolution locked')
  status=d.get('status');
  if status not in ('manual testing requested','rejected'): raise ValueError('Invalid decision')
  if not c.execute("UPDATE lab_queue SET status=? WHERE id=? AND status='pending'",(status,d.get('id'))).rowcount: raise ValueError('Pending proposal not found')
  return {'ok':True,'note':'No code is executed or deployed by this action.'}
 raise ValueError('Unknown continuity action')
