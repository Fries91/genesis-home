"""Bounded cognitive scheduler. No arbitrary commands or model-driven tool execution."""
import guardian
import time,json,re,urllib.request,urllib.parse,threading
STOP=set('what who why how when where is are was were the a an of to in and or it this that you me my i do does can please tell about mean'.split())
def init(c):
 c.executescript('''CREATE TABLE IF NOT EXISTS goals(id INTEGER PRIMARY KEY,kind TEXT,topic TEXT,status TEXT DEFAULT 'pending',result TEXT DEFAULT '',ts REAL); CREATE TABLE IF NOT EXISTS cyclelog(id INTEGER PRIMARY KEY,ts REAL,action TEXT,detail TEXT); CREATE TABLE IF NOT EXISTS evidence(id INTEGER PRIMARY KEY,topic TEXT,source TEXT,summary TEXT,ts REAL,UNIQUE(topic,source)); CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY,v TEXT);''')
 for k,v in [('enabled','0'),('interval','120'),('last','0')]: c.execute('INSERT OR IGNORE INTO settings VALUES (?,?)',(k,v))
def setting(c,k): return c.execute('SELECT v FROM settings WHERE k=?',(k,)).fetchone()[0]
def setval(c,k,v): c.execute('UPDATE settings SET v=? WHERE k=?',(str(v),k))
def log(c,a,d): c.execute('INSERT INTO cyclelog(ts,action,detail) VALUES(?,?,?)',(time.time(),a,d))
def topic(s): return re.sub(r'\s+mean$','',re.sub(r'^(what is|what are|who is|define|tell me about|what does|find out about|research)\s+','',s.strip().lower())).strip(' ?.!')
def second_source(t):
 # Wiktionary, independently maintained lexical entries, not a universal corroboration source.
 url='https://en.wiktionary.org/w/api.php?'+urllib.parse.urlencode({'action':'query','titles':t,'prop':'extracts','explaintext':1,'exchars':1200,'format':'json','formatversion':2})
 req=urllib.request.Request(url,headers={'User-Agent':'GenesisLearningPrototype/0.4 (educational desktop application)'})
 with urllib.request.urlopen(req,timeout=10) as r: p=json.load(r)['query']['pages'][0]
 if p.get('missing') or not p.get('extract'): raise ValueError('No dictionary entry')
 return p['extract'],'https://en.wiktionary.org/wiki/'+urllib.parse.quote(t,safe='')
def snapshot(c):
 return {'enabled':setting(c,'enabled')=='1','interval':int(setting(c,'interval')),'goals':[dict(r) for r in c.execute('SELECT * FROM goals ORDER BY id DESC LIMIT 50')],'log':[dict(r) for r in c.execute('SELECT * FROM cyclelog ORDER BY id DESC LIMIT 30')],'evidence':[dict(r) for r in c.execute('SELECT * FROM evidence ORDER BY id DESC LIMIT 30')],'stats':{k:c.execute(q).fetchone()[0] for k,q in {'experiences':'SELECT count(*) FROM events','objects':"SELECT count(DISTINCT json_extract(body,'$.label')) FROM events WHERE kind='observation'",'questions':'SELECT count(*) FROM curiosity','completed':"SELECT count(*) FROM goals WHERE status='done'",'corrections':"SELECT count(*) FROM events WHERE kind='feedback'",'concepts':'SELECT count(*) FROM concepts'}.items()}}
def cycle(g,manual=False):
 # Reserve work transactionally, then release the database lock during network operations.
 with g.LOCK,g.connect() as c:
  if not guardian.background(c,'research'): return 'Guardian paused or research disabled'
  if not manual and (setting(c,'enabled')!='1' or g.continuity.mode(c)!='active'): return 'Paused'
  if time.time()-float(setting(c,'last'))<int(setting(c,'interval')): return 'Cooling down'
  setval(c,'last',time.time())
  row=c.execute("SELECT id,kind,topic FROM goals WHERE status='pending' ORDER BY id LIMIT 1").fetchone()
  if row: gid,kind,t=row; c.execute("UPDATE goals SET status='running' WHERE id=?",(gid,))
  else:
   gid=None; kind='research'; row=c.execute("SELECT term FROM curiosity WHERE status='open' ORDER BY rowid LIMIT 1").fetchone(); t=row[0] if row else ''
  if not t:
   log(c,'reflection','No open questions. Awaiting new experiences.'); return 'No open questions'
  if kind=='research': c.execute("UPDATE curiosity SET status='investigating' WHERE term=?",(t,))
  log(c,kind,t)
 try:
  if kind=='recall':
   with g.LOCK,g.connect() as c: result=json.dumps(g.memory.search(c,t),ensure_ascii=False)[:12000]
  elif kind=='research':
   with g.LOCK,g.connect() as c: cached=c.execute('SELECT summary,url FROM research WHERE term=?',(t,)).fetchone()
   
   with __import__("command_center").track("background research"):
    summary,url=tuple(cached) if cached else g.lookup(t)
   sources=[(summary,url)]
   try: sources.append(second_source(t))
   except Exception: pass
   with g.LOCK,g.connect() as c:
    for s,u in sources: c.execute('INSERT OR REPLACE INTO evidence(topic,source,summary,ts) VALUES(?,?,?,?)',(t,u,s,time.time()))
    if not cached:
     c.execute('INSERT OR REPLACE INTO research VALUES(?,?,?,?)',(t,summary,url,time.time())); g.absorb(c,summary); g.event(c,'research',{'term':t,'summary':summary,'url':url})
    c.execute("INSERT OR REPLACE INTO curiosity VALUES (?,'researched')",(t,))
    result=summary+'\nSources: '+', '.join(u for s,u in sources)+'\nEvidence collected; agreement and accuracy not established.'
  else: raise ValueError('Unsupported task')
  with g.LOCK,g.connect() as c:
   if gid: c.execute("UPDATE goals SET status='done',result=? WHERE id=?",(result,gid))
   log(c,'completed',t); g.event(c,'reflection',{'text':'Reviewed '+t,'result':'Evidence collected' if kind=='research' else 'Memory retrieved'})
  return result
 except Exception as e:
  with g.LOCK,g.connect() as c:
   if gid: c.execute("UPDATE goals SET status='failed',result=? WHERE id=?",(str(e),gid))
   if kind=='research': c.execute("UPDATE curiosity SET status='failed' WHERE term=?",(t,))
   log(c,'failed',str(e))
  return str(e)
def worker(g,stop):
 while not stop.wait(5):
  try: cycle(g)
  except Exception as e: print('Cognitive cycle:',e,flush=True)
