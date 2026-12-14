import json,re,time,itertools
CATEGORIES=('semantic','episodic','procedural','social','values','reflective','working','visual','auditory','spatial','prospective','identity')
def init(c):
 c.executescript('''CREATE TABLE IF NOT EXISTS memories(id INTEGER PRIMARY KEY,event_id INTEGER,category TEXT,body TEXT,confidence REAL,source TEXT,ts REAL,UNIQUE(event_id,category)); CREATE TABLE IF NOT EXISTS concepts(term TEXT PRIMARY KEY); CREATE TABLE IF NOT EXISTS memory_concepts(memory_id INTEGER,term TEXT,PRIMARY KEY(memory_id,term)); CREATE TABLE IF NOT EXISTS links(a INTEGER,b INTEGER,term TEXT,PRIMARY KEY(a,b,term));''')
def route(kind,b):
 s=' '.join(str(v) for v in b.values()).lower(); cats={'episodic'}
 if kind in ('lesson','research','observation'): cats.add('semantic')
 if kind=='value': cats.add('values')
 if kind in ('feedback','reflection'): cats.add('reflective')
 if kind=='practice': cats.add('reflective')
 if kind=='lesson' and re.search(r'\b(how to|steps|first|then|instructions)\b',s): cats.add('procedural')
 if kind in ('lesson','input') and re.search(r'\b(my name is|i prefer|i like|i dislike|my favorite|my favourite)\b',s): cats.add('social')
 if kind=='instruction': cats.add('procedural')
 if kind in ('input','reply'): cats.add('working')
 if kind in ('observation','visual_correction') or b.get('observation_id'): cats.add('visual')
 if kind=='audio' or b.get('modality')=='audio': cats.add('auditory')
 if kind=='location' or re.search(r'\b(located at|left my|is located|next to)\b',s): cats.add('spatial')
 if kind=='instruction': cats.add('prospective')
 if kind=='identity' or re.search(r'\b(your name is|you are genesis)\b',s): cats.add('identity')
 return cats
def index(c,eid,kind,b,ts):
 source=b.get('url','teacher' if kind in ('lesson','value','feedback') else 'local interaction'); confidence=.5 if kind=='research' else .7 if kind=='lesson' else .4 if kind in ('practice','reply','observation') else .8
 stop=set('the a an is are it to of and in for what how i you my me this that was be source https http www'.split())
 terms=set(re.findall(r"[a-z][a-z0-9'-]{2,}", ' '.join(str(v) for k,v in b.items() if k not in ('url','unknown','mode')).lower()))-stop
 for cat in route(kind,b):
  cur=c.execute('INSERT OR IGNORE INTO memories(event_id,category,body,confidence,source,ts) VALUES(?,?,?,?,?,?)',(eid,cat,json.dumps(b),confidence,source,ts))
  if not cur.rowcount: continue
  mid=cur.lastrowid
  for term in sorted(terms)[:40]:
   c.execute('INSERT OR IGNORE INTO concepts VALUES(?)',(term,))
   for (other,) in c.execute('SELECT memory_id FROM memory_concepts WHERE term=? ORDER BY memory_id DESC LIMIT 20',(term,)).fetchall():
    c.execute('INSERT OR IGNORE INTO links VALUES(?,?,?)',(min(other,mid),max(other,mid),term))
   c.execute('INSERT OR IGNORE INTO memory_concepts VALUES(?,?)',(mid,term))
def migrate(c):
 init(c)
 for eid,ts,kind,body in c.execute('SELECT id,ts,kind,body FROM events ORDER BY id').fetchall(): index(c,eid,kind,json.loads(body),ts)
def search(c,q,limit=12):
 terms=set(re.findall(r'[a-z][a-z0-9\'-]{2,}',q.lower()))-set('the and what how about tell you can for with this that'.split())
 if not terms:return []
 sql='SELECT m.*,count(*) AS matches FROM memories m JOIN memory_concepts mc ON m.id=mc.memory_id WHERE mc.term IN ('+','.join('?' for _ in terms)+') GROUP BY m.id ORDER BY matches DESC,m.confidence DESC,m.id DESC LIMIT ?'
 return [dict(r) for r in c.execute(sql,(*terms,limit))]
def overview(c):
 return {cat:c.execute('SELECT count(*) FROM memories WHERE category=?',(cat,)).fetchone()[0] for cat in CATEGORIES}
