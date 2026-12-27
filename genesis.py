import living_mind
import command_center
import companion
import emergence, guardian, continuity
import evolution, advanced, memory, model, base64, cognition, sys, secrets, hmac
import urllib.request, urllib.parse
import json, sqlite3, re, time, os, random, threading
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
ROOT=Path(__file__).resolve().parent
DB=Path(os.environ.get('GENESIS_DB',str(ROOT/'memory.sqlite3')))
LOCK=threading.RLock()
def words(s): return re.findall(r"[a-zA-Z0-9]+(?:'[a-zA-Z]+)?",s.lower())
def connect():
 c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; return c
with connect() as c:
 c.executescript('''CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY,v TEXT); CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,ts REAL,kind TEXT,body TEXT); CREATE TABLE IF NOT EXISTS lessons(id INTEGER PRIMARY KEY,prompt TEXT,answer TEXT,score INTEGER DEFAULT 1,UNIQUE(prompt,answer)); CREATE TABLE IF NOT EXISTS vocab(word TEXT PRIMARY KEY,n INTEGER); CREATE TABLE IF NOT EXISTS edges(a TEXT,b TEXT,n INTEGER,PRIMARY KEY(a,b)); CREATE TABLE IF NOT EXISTS valueset(statement TEXT PRIMARY KEY,judgment TEXT);''')
 c.executescript('''CREATE TABLE IF NOT EXISTS curiosity(term TEXT PRIMARY KEY,status TEXT DEFAULT 'open'); CREATE TABLE IF NOT EXISTS research(term TEXT PRIMARY KEY,summary TEXT,url TEXT,ts REAL);''')
 c.execute('INSERT OR IGNORE INTO meta VALUES (?,?)',('birth',str(time.time())))
 c.execute('INSERT OR IGNORE INTO meta VALUES (?,?)',('active','0'))
with connect() as c:
 guardian.init(c); companion.init(c); continuity.init(c); memory.migrate(c); cognition.init(c); advanced.init(c); evolution.init(c); emergence.init(c); living_mind.init(c)
 c.execute("UPDATE goals SET status='failed',result='Interrupted by shutdown' WHERE status='running'")
 c.execute("UPDATE curiosity SET status='open' WHERE status='investigating'")
START=time.monotonic()
PAIR=os.environ.get("GENESIS_PAIR") or secrets.token_urlsafe(18)
with connect() as c:
 c.execute("CREATE TABLE IF NOT EXISTS visual_labels(label TEXT PRIMARY KEY, seen INTEGER DEFAULT 0, confirmed INTEGER DEFAULT 0)")

def event(c,kind,body):
 ts=time.time(); eid=c.execute('INSERT INTO events(ts,kind,body) VALUES(?,?,?)',(ts,kind,json.dumps(body))).lastrowid
 memory.index(c,eid,kind,body,ts); return eid
def absorb(c,s):
 w=words(s)
 for a in w: c.execute('INSERT INTO vocab VALUES (?,1) ON CONFLICT(word) DO UPDATE SET n=n+1',(a,))
 for a,b in zip(['^']+w,w+['$']): c.execute('INSERT INTO edges VALUES (?,?,1) ON CONFLICT(a,b) DO UPDATE SET n=n+1',(a,b))
def norm(s): return ' '.join(words(s))
def generate(c):
 out=[]; a='^'
 for _ in range(12):
  rows=c.execute('SELECT b,n FROM edges WHERE a=?',(a,)).fetchall()
  if not rows: break
  a=random.choices([r['b'] for r in rows],weights=[r['n'] for r in rows])[0]
  if a=='$': break
  out.append(a)
 return ' '.join(out)
def state(c):
 vocab=c.execute('SELECT word,n FROM vocab ORDER BY n DESC,word').fetchall(); lessons=c.execute('SELECT * FROM lessons ORDER BY id DESC').fetchall()
 return {'curiosity':[dict(r) for r in c.execute('SELECT * FROM curiosity')], 'research':[dict(r) for r in c.execute('SELECT * FROM research')], 'birth':float(c.execute("SELECT v FROM meta WHERE k='birth'").fetchone()[0]),'active':float(c.execute("SELECT v FROM meta WHERE k='active'").fetchone()[0]),'vocab':[dict(r) for r in vocab],'lessons':[dict(r) for r in lessons],'values':[dict(r) for r in c.execute('SELECT * FROM valueset')],'events':[dict(r) for r in c.execute('SELECT * FROM events ORDER BY id DESC LIMIT 60')][::-1]}
def lookup(term):
 params={'action':'query','generator':'search','gsrsearch':term,'gsrlimit':1,'prop':'extracts|info','exintro':1,'explaintext':1,'exchars':1200,'inprop':'url','format':'json','formatversion':2}
 req=urllib.request.Request('https://en.wikipedia.org/w/api.php?'+urllib.parse.urlencode(params),headers={'User-Agent':'GenesisLearningPrototype/0.2 (personal educational desktop application)'})
 try:
  with urllib.request.urlopen(req,timeout=12) as r: data=json.load(r)
  page=data.get('query',{}).get('pages',[])[0]
  return page['extract'],page['fullurl']
 except (OSError,ValueError,KeyError,IndexError) as e: raise ValueError('Research unavailable or no article found. Try a more specific topic or teach me yourself.') from e

def api(c,action,d):
 guardian.check(c,action,d)
 if action.startswith("mind_"): return living_mind.api(c,action,d)
 if action.startswith("companion_"): return companion.api(sys.modules[__name__],c,action,d)
 if action.startswith("continuity_"): return continuity.api(sys.modules[__name__],c,action,d)
 if action in ("chat","talk","teach","vision","experience","reason"): continuity.touch(c)
 if action.startswith("guardian_"): return guardian.api(sys.modules[__name__],c,action,d)
 def field(k):
  v=d.get(k,'');
  if not isinstance(v,str) or not v.strip() or len(v)>1000: raise ValueError('Enter 1–1000 characters for '+k)
  return v.strip()
 if action.startswith('em_'): return emergence.api(sys.modules[__name__],c,action,d)
 if action.startswith('evo_'): return evolution.api(sys.modules[__name__],c,action,d)
 if action=='chat': return advanced.chat(sys.modules[__name__],c,d)
 elif action=='advanced_state': return advanced.snapshot(c)
 elif action=='assess': return advanced.assess(sys.modules[__name__],c)
 elif action=='experience':
  kind=d.get('kind')
  if kind not in ('audio','location','identity'): raise ValueError('Unsupported experience')
  event(c,kind,{'text':field('text')}); return {'ok':True}
 elif action=='proposal':
  c.execute('INSERT INTO proposals(ts,body) VALUES(?,?)',(time.time(),field('text'))); return {'ok':True}
 elif action=='cognitive_state': return cognition.snapshot(c)
 elif action=='cognitive_settings':
  if not isinstance(d.get('enabled'),bool): raise ValueError('Expected boolean')
  interval=int(d.get('interval',120))
  if not 60<=interval<=3600: raise ValueError('Interval must be 60–3600 seconds')
  cognition.setval(c,'enabled',int(d['enabled'])); cognition.setval(c,'interval',interval)
 elif action=='goal':
  t=field('topic'); k=d.get('kind')
  if k not in ('research','recall'): raise ValueError('Only research and recall tasks are supported')
  if k=='research': t=cognition.topic(t)
  if not t: raise ValueError('Empty topic')
  c.execute('INSERT INTO goals(kind,topic,ts) VALUES(?,?,?)',(k,t,time.time())); event(c,'instruction',{'text':k+' '+t,'status':'queued'})
 elif action=='cancel_goal':
  c.execute("UPDATE goals SET status='cancelled' WHERE id=? AND status='pending'",(d.get('id'),))
 elif action=='memory_search':
  return {'memories':memory.search(c,field('query'))}
 elif action=='memory_overview':
  return {'counts':memory.overview(c),'links':c.execute('SELECT count(*) FROM links').fetchone()[0],'recent':[dict(r) for r in c.execute('SELECT * FROM memories ORDER BY id DESC LIMIT 30')]}
 elif action=='reason':
  q=field('text'); context=memory.search(c,q); answer=model.ask('Question: '+q+'\nRelevant memory evidence: '+json.dumps(context)[:14000]); event(c,'input',{'text':q}); event(c,'reply',{'text':answer,'mode':'model inference, unverified'}); return {'reply':answer}
 elif action=='vision':
  img=d.get('image','')
  if not isinstance(img,str) or len(img)>1500000: raise ValueError('Invalid image')
  try: base64.b64decode(img,validate=True)
  except Exception: raise ValueError('Invalid image')
  if not img or not base64.b64decode(img).startswith(b'\xff\xd8'): raise ValueError('JPEG frame required')
  answer=model.ask('Return only JSON with keys label and question. Label: one common non-person object, 1-4 words, or unknown. Question: one brief question about that object. Do not identify people or read private information.',[img]);
  try: info=json.loads(answer.strip().removeprefix('```json').removesuffix('```').strip()); label=norm(info['label']); question=str(info['question'])[:300]
  except (ValueError,KeyError,TypeError,AttributeError): raise ValueError('Vision model did not return a usable object label; try again or teach manually.')
  if not label or len(label.split())>4 or len(label)>60: raise ValueError('Invalid object label')
  prior=c.execute('SELECT seen,confirmed FROM visual_labels WHERE label=?',(label,)).fetchone()
  if d.get('remember') is False:
   return {'reply':('I recognize this label: '+label if prior else 'I may see '+label+'.')+' '+question,'label':label,'id':None,'novel':not bool(prior),'confirmed':bool(prior and prior[1])}
  c.execute('INSERT INTO visual_labels(label,seen) VALUES (?,1) ON CONFLICT(label) DO UPDATE SET seen=seen+1',(label,))
  eid=event(c,'observation',{'label':label,'mode':'model observation, unverified','question':question})
  return {'reply':('I have seen this label before: '+label if prior else 'Is this a '+label+'?')+' '+question,'label':label,'id':eid,'novel':not bool(prior),'confirmed':bool(prior and prior[1])}
 elif action=='visual_teach':
  label=field('label'); eid=d.get('id'); key=norm(label)
  row=c.execute("SELECT body FROM events WHERE id=? AND kind='observation'",(eid,)).fetchone() if eid else None
  if eid and not row: raise ValueError('Observation not found')
  if row and c.execute("SELECT 1 FROM events WHERE kind='visual_correction' AND json_extract(body,'$.observation_id')=?",(eid,)).fetchone(): raise ValueError('Already taught this observation')
  old=json.loads(row[0]).get('label','') if row else ''
  c.execute('INSERT INTO visual_labels VALUES (?,1,1) ON CONFLICT(label) DO UPDATE SET confirmed=confirmed+1',(key,))
  absorb(c,label); c.execute('INSERT OR IGNORE INTO curiosity(term) VALUES (?)',(key,))
  event(c,'lesson',{'prompt':label,'answer':'Teacher identified this object as '+label,'observation_id':eid})
  event(c,'visual_correction',{'label':label,'previous':old,'observation_id':eid})
  if old and norm(old)!=key: event(c,'reflection',{'text':'Teacher corrected object label','previous':old,'label':label})
  return {'reply':'I will remember '+label+'. What does it do?','label':label}
 elif action=='visual_status':
  return {'model':os.environ.get('GENESIS_MODEL',''),'objects':[dict(r) for r in c.execute('SELECT * FROM visual_labels ORDER BY confirmed DESC, seen DESC LIMIT 100')]}
 elif action=='instruction':
  t=field('text'); event(c,'instruction',{'text':t,'status':'recorded, not executed'}); return {'reply':'Instruction recorded; no physical action executed.'}
 elif action=='curiosity':
  rows=c.execute("SELECT term FROM curiosity WHERE status='open' ORDER BY rowid LIMIT 1").fetchone()
  return {'question': 'What does '+rows[0]+' mean?' if rows else 'Show or teach me something new.', 'term':rows[0] if rows else ''}
 elif action=='research':
  t=field('term'); key=norm(t)
  old=c.execute('SELECT summary,url FROM research WHERE term=?',(key,)).fetchone()
  if old and not d.get('refresh'): return {'summary':old[0],'url':old[1],'cached':True}
  summary,url=lookup(t)
  c.execute('INSERT OR REPLACE INTO research VALUES (?,?,?,?)',(key,summary,url,time.time()))
  c.execute("INSERT OR REPLACE INTO curiosity VALUES (?,'researched')",(key,))
  absorb(c,t); absorb(c,summary); event(c,'research',{'term':t,'summary':summary,'url':url})
  return {'summary':summary,'url':url,'cached':False}
 elif action=='observe':
  t=field('term'); absorb(c,t); c.execute('INSERT OR IGNORE INTO curiosity(term) VALUES (?)',(norm(t),)); event(c,'observation',{'label':t}); return {'question':'What is '+t+'?'}
 elif action=='teach':
  p,a=field('prompt'),field('answer'); absorb(c,p); absorb(c,a)
  c.execute('INSERT INTO lessons(prompt,answer) VALUES (?,?) ON CONFLICT(prompt,answer) DO UPDATE SET score=score+1',(norm(p),a)); event(c,'lesson',{'prompt':p,'answer':a}); c.execute("UPDATE curiosity SET status='taught' WHERE term=?",(norm(p),))
 elif action=='value':
  s=field('statement'); j=d.get('judgment');
  if j not in ('right','wrong'): raise ValueError('Invalid judgment')
  absorb(c,s); c.execute('INSERT INTO valueset VALUES (?,?) ON CONFLICT(statement) DO UPDATE SET judgment=excluded.judgment',(norm(s),j)); event(c,'value',{'statement':s,'judgment':j})
 elif action=='talk':
  s=field('text'); known={r[0] for r in c.execute('SELECT word FROM vocab')}; unknown=[w for w in words(s) if w not in known]; absorb(c,s)
  for w in set(unknown)-cognition.STOP: c.execute('INSERT OR IGNORE INTO curiosity(term) VALUES (?)',(w,))
  candidates=[]; q=set(words(s)); exact=False
  for r in c.execute('SELECT * FROM lessons WHERE score>0'):
   p=set(words(r['prompt'])); similarity=len(q&p)/max(1,len(q|p)); ex=norm(s)==r['prompt'] or (emergence.cfg(c,'strategy')=='polite' and ' '.join(w for w in words(s) if w not in ('please','kindly'))==r['prompt'])
   if ex or similarity>=0.65: candidates.append((ex,similarity,r['score'],r['id'],r['answer']))
  v=c.execute('SELECT judgment FROM valueset WHERE statement=?',(norm(s),)).fetchone()
  if v: answer='right' if v[0]=='right' else 'wrong'; mode='learned judgment'; lid=None; answer=answer if answer in known else ''
  elif candidates: ex,sim,sc,lid,answer=max(candidates); mode='exact recall' if ex else 'tentative association'
  else:
   topic=re.sub(r'^(what is|what are|who is|define|tell me about|what does) ','',norm(s)); topic=re.sub(r' mean$','',topic)
   fact=c.execute('SELECT summary,url FROM research WHERE term=?',(topic,)).fetchone()
   if fact: answer=fact[0]+'\nSource: '+fact[1]; mode='stored research (unverified)'; lid=None
   else: answer=''; lid=None; mode='unknown' 
  event(c,'input',{'text':s}); rid=event(c,'reply',{'text':answer,'mode':mode,'lesson_id':lid,'prompt':s,'unknown':unknown})
  return {'reply':answer,'mode':mode,'id':rid,'unknown':unknown}
 elif action=='feedback':
  r=c.execute("SELECT body FROM events WHERE id=? AND kind='reply'",(d.get('id'),)).fetchone(); vote=d.get('vote')
  if not r or vote not in ('yes','no'): raise ValueError('Invalid feedback')
  if c.execute("SELECT 1 FROM events WHERE kind='feedback' AND json_extract(body,'$.id')=?",(d['id'],)).fetchone(): raise ValueError('Already rated')
  b=json.loads(r[0]); lid=b.get('lesson_id');
  if lid: c.execute('UPDATE lessons SET score=score+? WHERE id=?',(1 if vote=='yes' else -1,lid))
  event(c,'feedback',{'id':d['id'],'vote':vote})
 elif action=='practice':
  s=generate(c); event(c,'practice',{'text':s}); return {'reply':s,'mode':'experimental word sequence, not a factual answer'}
 else: raise ValueError('Unknown action')
 return {'ok':True}
class Handler(BaseHTTPRequestHandler):
 def send(self,data,status=200,typ='application/json'):
  b=data.encode() if isinstance(data,str) else json.dumps(data).encode(); self.send_response(status); self.send_header('Content-Type',typ+'; charset=utf-8'); self.send_header('Cache-Control','no-store'); self.send_header('Referrer-Policy','no-referrer'); self.send_header('X-Frame-Options','DENY'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b)
 def allowed(self):
  host=self.headers.get('Host','')
  local=host in ('localhost:8765','127.0.0.1:8765')
  remote=os.environ.get('GENESIS_PHONE_HOST','').strip().lower()
  # Proxy preserves original Host. Require pairing for remote requests, and for any forwarded local-host request.
  forwarded=bool(self.headers.get('X-Forwarded-Host') or self.headers.get('X-Forwarded-Proto') or self.headers.get('Tailscale-User-Login'))
  if not local and (not remote or host.lower()!=remote): self.send({'error':'Host not allowed'},403); return False
  if self.command=='POST':
   origin=self.headers.get('Origin')
   expected=('http://' if local and not forwarded else 'https://')+host
   if origin!=expected: self.send({'error':'Origin not allowed'},403); return False
  if (not local or forwarded or os.environ.get('GENESIS_REQUIRE_PAIR')=='1') and self.path not in ('/','/manifest.webmanifest','/icon.svg'):
   if not hmac.compare_digest(self.headers.get('X-Genesis-Pair',''),PAIR): self.send({'error':'Enter pairing code shown on computer'},401); return False
  return True
 def do_GET(self):
  # Normalize query strings only for public static GET routes.
  path=urllib.parse.urlsplit(self.path).path
  if path in ('/','/manifest.webmanifest','/icon.svg'): self.path=path
  if not self.allowed(): return
  if self.path=='/': self.send((ROOT/'index.html').read_text(),typ='text/html')
  elif self.path=='/manifest.webmanifest': self.send((ROOT/'manifest.webmanifest').read_text(),typ='application/manifest+json')
  elif self.path=='/icon.svg': self.send((ROOT/'icon.svg').read_text(),typ='image/svg+xml')
  elif self.path=='/command_status': self.send(command_center.snapshot(sys.modules[__name__]))
  elif self.path=='/state':
   with LOCK,connect() as c: self.send(state(c))
  else: self.send({'error':'Not found'},404)
 def do_POST(self):
  if not self.allowed(): return
  try:
   if self.headers.get('Content-Type','').split(';')[0]!='application/json': raise ValueError('JSON required')
   n=int(self.headers.get('Content-Length','0'))
   if not 0<n<=1600000: raise ValueError('Request too large')
   d=json.loads(self.rfile.read(n));
   if not isinstance(d,dict): raise ValueError('Expected object')
   if self.path=='/cycle':
    with LOCK,connect() as c: guardian.check(c,'cycle',d)
    with command_center.track('manual learning cycle'): result={'reply':cognition.cycle(sys.modules[__name__],True)}
   else:
    with LOCK,connect() as c:
     action=self.path.lstrip('/')
     if action in guardian.READ: result=api(c,action,d)
     else:
      with command_center.track(action if re.fullmatch(r'[a-z_]{1,50}',action) else 'invalid action'): result=api(c,action,d)
     guardian.record(c,self.path,'allowed')
   self.send(result)
  except (ValueError,TypeError,sqlite3.Error,OSError) as e:
   with LOCK,connect() as c: guardian.record(c,self.path,'rejected or failed')
   self.send({'error':str(e) if isinstance(e,ValueError) else 'Request failed'},400)
def run():
 host='127.0.0.1'; server=ThreadingHTTPServer((host,8765),Handler); print('GENESIS: http://'+host+':8765',flush=True)
 print('Phone pairing configured; retrieve from protected environment file.' if os.environ.get('GENESIS_PAIR') else 'Phone pairing code: '+PAIR,flush=True)
 stop=threading.Event(); threading.Thread(target=command_center.worker,args=(stop,),daemon=True).start(); worker=threading.Thread(target=cognition.worker,args=(sys.modules[__name__],stop),daemon=True); worker.start()
 def heartbeat():
  previous=START
  while not stop.wait(10):
   now=time.monotonic()
   with LOCK,connect() as c: c.execute("UPDATE meta SET v=CAST(v AS REAL)+? WHERE k='active'",(now-previous,))
   previous=now
   try:
    with LOCK,connect() as c:
     continuity.tick(c); living_mind.tick(c); enabled=guardian.background(c,"evolution") and continuity.mode(c)=="active"
    if enabled: evolution.daily(sys.modules[__name__]); emergence.daily(sys.modules[__name__])
   except Exception as e: print("Evolution reflection:",e,flush=True)
 threading.Thread(target=heartbeat,daemon=True).start()
 try: server.serve_forever()
 except KeyboardInterrupt: pass
 finally:
  stop.set(); server.server_close()
if __name__=='__main__': run()

