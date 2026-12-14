"""Bounded world model and evolutionary strategy experiments. No arbitrary execution."""
import json,time,random,math
from datetime import datetime,timezone
PRIORITIES=('curiosity','mastery','creativity','cooperation','understanding','responsibility','efficiency','reliability')
def init(c):
 c.executescript('''CREATE TABLE IF NOT EXISTS em_world(id INTEGER PRIMARY KEY,subject TEXT,relation TEXT,object TEXT,origin TEXT,source TEXT,confidence REAL,ts REAL,UNIQUE(subject,relation,object,origin,source)); CREATE TABLE IF NOT EXISTS em_goals(id INTEGER PRIMARY KEY,parent INTEGER REFERENCES em_goals(id),title TEXT,status TEXT DEFAULT 'pending',priority INTEGER,ts REAL); CREATE TABLE IF NOT EXISTS em_trials(id INTEGER PRIMARY KEY,ts REAL,strategy TEXT,phase TEXT,correct INTEGER,total INTEGER); CREATE TABLE IF NOT EXISTS em_config(k TEXT PRIMARY KEY,v TEXT); CREATE TABLE IF NOT EXISTS em_log(id INTEGER PRIMARY KEY,ts REAL,kind TEXT,body TEXT); CREATE TABLE IF NOT EXISTS em_profiles(name TEXT PRIMARY KEY,preferences TEXT);''')
 for k in PRIORITIES:c.execute('INSERT OR IGNORE INTO em_config VALUES(?,?)',(k,'80'))
 for k,v in [('enabled','0'),('last_day',''),('strategy','exact')]:c.execute('INSERT OR IGNORE INTO em_config VALUES(?,?)',(k,v))
def cfg(c,k):return c.execute('SELECT v FROM em_config WHERE k=?',(k,)).fetchone()[0]
def setcfg(c,k,v):c.execute('UPDATE em_config SET v=? WHERE k=?',(str(v),k))
def log(c,k,b):c.execute('INSERT INTO em_log(ts,kind,body) VALUES(?,?,?)',(time.time(),k,json.dumps(b,ensure_ascii=False)))
def snapshot(c):
 return {'settings':dict(c.execute('SELECT k,v FROM em_config')),'world':[dict(r) for r in c.execute('SELECT * FROM em_world ORDER BY id DESC LIMIT 80')],'goals':[dict(r) for r in c.execute('SELECT * FROM em_goals ORDER BY priority DESC,id LIMIT 80')],'trials':[dict(r) for r in c.execute('SELECT * FROM em_trials ORDER BY id DESC LIMIT 30')],'history':[dict(r) for r in c.execute('SELECT * FROM em_log ORDER BY id DESC LIMIT 30')],'profiles':[dict(r) for r in c.execute('SELECT * FROM em_profiles LIMIT 30')],'devices':{'phone':'manual camera and browser voice','robot':'not connected; movement disabled'}}
def link(c,s,r,o,origin,source,confidence):
 c.execute('INSERT INTO em_world(subject,relation,object,origin,source,confidence,ts) VALUES(?,?,?,?,?,?,?) ON CONFLICT(subject,relation,object,origin,source) DO UPDATE SET confidence=excluded.confidence,ts=excluded.ts',(s,r,o,origin,source,confidence,time.time()))
def ingest(c):
 # Only explicit source-linked associations, not invented causal facts.
 for r in c.execute('SELECT term,url,ts FROM research ORDER BY ts DESC LIMIT 100'):
  link(c,r['term'],'researched at',r['url'],'external',r['url'],0.4)
 for r in c.execute('SELECT label,confirmed FROM visual_labels WHERE confirmed>0 LIMIT 100'):
  link(c,r['label'],'identified by','teacher','observation','confirmed label',0.7)
def experiment(g,c):
 # Compare lookup policies on distinct recorded prompts. Ambiguous prompts excluded.
 rows=c.execute('SELECT prompt,min(answer) answer FROM lessons WHERE score>0 GROUP BY prompt HAVING count(DISTINCT answer)=1 ORDER BY prompt LIMIT 300').fetchall()
 if len(rows)<12:return {'reply':'Teach at least 12 unambiguous prompts before strategy evaluation.'}
 # Synthetic punctuation/case variations and extra polite words; not a general reasoning benchmark.
 data=[(r['prompt'],r['answer']) for r in rows]; random.Random(31).shuffle(data)
 train=data[:len(data)//2]; hold=data[len(data)//2:]; bank=dict(data)
 def predict(q,mode):
  q=g.norm(q)
  if q in bank:return bank[q]
  if mode=='polite':return bank.get(' '.join(w for w in q.split() if w not in ('please','kindly')),'')
  if mode=='overlap':
   a=set(q.split()); ranked=sorted(((len(a&set(p.split()))/max(1,len(a|set(p.split()))),p) for p in bank),reverse=True)
   if ranked and ranked[0][0]>=.7 and (len(ranked)==1 or ranked[0][0]>ranked[1][0]):return bank[ranked[0][1]]
  return ''
 def score(items,mode,phase):
  cases=[('Please '+p+'!',a) for p,a in items]+[(p.upper()+'?',a) for p,a in items]+[('unrelated unknown '+str(i)+' zxq','') for i in range(len(items))]
  n=sum(predict(q,mode)==a for q,a in cases);c.execute('INSERT INTO em_trials(ts,strategy,phase,correct,total) VALUES(?,?,?,?,?)',(time.time(),mode,phase,n,len(cases)));return n
 modes=['exact','polite']; best=max(modes,key=lambda m:score(train,m,'selection')); baseline=cfg(c,'strategy'); a=score(hold,baseline,'holdout'); b=score(hold,best,'holdout');
 if b>a:setcfg(c,'strategy',best)
 result={'selected':cfg(c,'strategy'),'baseline_correct':a,'candidate_correct':b,'holdout_total':3*len(hold),'scope':'synthetic recall robustness only; repeated evaluations are not independent'};log(c,'experiment',result);return result

def api(g,c,action,d):
 def text(k,n=500):
  v=d.get(k); 
  if not isinstance(v,str) or not v.strip() or len(v)>n:raise ValueError('Invalid '+k)
  return v.strip()
 if action=='em_state':ingest(c);return snapshot(c)
 if action=='em_link':
  s,r,o=text('subject'),text('relation'),text('object');origin=d.get('origin','teacher');
  if origin not in ('teacher','inference','simulation'):raise ValueError('Invalid provenance')
  link(c,s,r,o,origin,'manual entry',.7 if origin=='teacher' else .2);log(c,'world link',{'subject':s,'relation':r,'object':o,'origin':origin});return {'ok':True}
 if action=='em_goal':
  parent=d.get('parent');p=d.get('priority',50)
  if type(p)!=int or not 0<=p<=100:raise ValueError('Invalid priority')
  if parent is not None and not c.execute('SELECT 1 FROM em_goals WHERE id=?',(parent,)).fetchone():raise ValueError('Unknown parent')
  i=c.execute('INSERT INTO em_goals(parent,title,priority,ts) VALUES(?,?,?,?)',(parent,text('title'),p,time.time())).lastrowid;return {'id':i}
 if action=='em_complete':
  i=d.get('id');
  if c.execute("SELECT 1 FROM em_goals WHERE parent=? AND status!='done'",(i,)).fetchone():raise ValueError('Finish subgoals first')
  if not c.execute("UPDATE em_goals SET status='done' WHERE id=? AND status='pending'",(i,)).rowcount:raise ValueError('Unknown pending goal')
  log(c,'goal completed',{'id':i});return {'ok':True}
 if action=='em_priority':
  k=text('key');v=d.get('value');
  if k not in PRIORITIES or type(v)!=int or not 0<=v<=100:raise ValueError('Invalid priority')
  setcfg(c,k,v);return {'ok':True}
 if action=='em_enable':
  if type(d.get('enabled'))!=bool:raise ValueError('Expected boolean')
  setcfg(c,'enabled',int(d['enabled']));return {'ok':True}
 if action=='em_profile':
  n,p=text('name',80),text('preferences');c.execute('INSERT INTO em_profiles VALUES(?,?) ON CONFLICT(name) DO UPDATE SET preferences=excluded.preferences',(n,p));return {'ok':True}
 if action=='em_experiment':return experiment(g,c)
 if action=='em_dream':return dream(g,c)
 if action=='em_invent':
  t=text('topic');r=g.model.ask('Brainstorm a safe hypothetical design. State assumptions, alternatives, evidence gaps, tests and limits. Do not claim execution. Topic: '+t);log(c,'hypothetical invention',{'topic':t,'body':r});return {'reply':r}
 if action=='em_verify':
  t=g.norm(text('topic'));rows=[dict(r) for r in c.execute('SELECT source,summary,ts FROM evidence WHERE topic=?',(t,))];return {'sources':rows,'assessment':'Multiple sources do not establish truth; compare individual claims manually.','count':len(rows)}
 raise ValueError('Unknown emergence action')
def dream(g,c):
 ingest(c);counts={k:c.execute(q).fetchone()[0] for k,q in {'world links':'SELECT count(*) FROM em_world','open questions':"SELECT count(*) FROM curiosity WHERE status='open'",'pending goals':"SELECT count(*) FROM em_goals WHERE status='pending'"}.items()}; priorities=sorted(PRIORITIES,key=lambda k:int(cfg(c,k)),reverse=True);body={'observed_counts':counts,'focus':priorities[0],'suggestion':'Review source evidence and practice weak skills; imagined outcomes are not facts.'};log(c,'reflection',body);return body
def daily(g):
 with g.LOCK,g.connect() as c:
  if not g.guardian.background(c,'evolution'): return
  if cfg(c,'enabled')!='1' or g.cognition.setting(c,'enabled')!='1':return
  day=datetime.now(timezone.utc).date().isoformat()
  if cfg(c,'last_day')==day:return
  dream(g,c);setcfg(c,'last_day',day)
