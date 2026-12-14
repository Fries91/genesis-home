"""Lightweight, bounded evolution layer. No generated code is executed."""
import time,json,random,operator
from datetime import datetime,timezone
COURSES={'mathematics':[('addition','+'),('subtraction','-'),('multiplication','*')], 'science':[('What is the solid state of water?','ice'),('What force pulls objects toward Earth?','gravity')], 'technology':[('What does CPU stand for?','central processing unit'),('What stores persistent relational data?','database')], 'language':[('Plural of child?','children'),('Opposite of hot?','cold')]}
TRAITS={'curiosity':80,'friendliness':75,'patience':80,'humour':50,'caution':90}
def init(c):
 c.executescript('''CREATE TABLE IF NOT EXISTS evo_traits(k TEXT PRIMARY KEY,v INTEGER); CREATE TABLE IF NOT EXISTS evo_exercises(id INTEGER PRIMARY KEY,subject TEXT,prompt TEXT,expected TEXT,answer TEXT,passed INTEGER,ts REAL); CREATE TABLE IF NOT EXISTS evo_notes(id INTEGER PRIMARY KEY,kind TEXT,topic TEXT,body TEXT,ts REAL); CREATE TABLE IF NOT EXISTS evo_skills(name TEXT PRIMARY KEY,steps TEXT,success INTEGER DEFAULT 0,failure INTEGER DEFAULT 0); CREATE TABLE IF NOT EXISTS evo_review(id INTEGER PRIMARY KEY,proposal_id INTEGER,decision TEXT,ts REAL);''')
 for k,v in TRAITS.items(): c.execute('INSERT OR IGNORE INTO evo_traits VALUES(?,?)',(k,v))
def snapshot(c):
 return {'traits':dict(c.execute('SELECT k,v FROM evo_traits').fetchall()),'academy':[dict(r) for r in c.execute('SELECT subject,count(passed) attempts,coalesce(sum(passed),0) correct FROM evo_exercises GROUP BY subject')], 'skills':[dict(r) for r in c.execute('SELECT * FROM evo_skills ORDER BY name LIMIT 50')], 'notes':[dict(r) for r in c.execute('SELECT * FROM evo_notes ORDER BY id DESC LIMIT 25')], 'proposals':[dict(r) for r in c.execute('SELECT * FROM proposals ORDER BY id DESC LIMIT 20')], 'research':[dict(r) for r in c.execute('SELECT topic,count(*) sources,min(ts) oldest FROM evidence GROUP BY topic ORDER BY oldest DESC LIMIT 30')], 'priorities':['Respect privacy and permissions','Preserve memory','Prefer verified evidence','Conserve resources','Ask when uncertain']}
def api(g,c,action,d):
 def field(k,n=1000):
  s=d.get(k); 
  if not isinstance(s,str) or not s.strip() or len(s)>n: raise ValueError('Invalid '+k)
  return s.strip()
 def note(kind,topic,body):
  c.execute('INSERT INTO evo_notes(kind,topic,body,ts) VALUES(?,?,?,?)',(kind,topic,body,time.time()))
  return {'reply':body}
 if action=='evo_state': return snapshot(c)
 if action=='evo_trait':
  k=field('trait'); vote=d.get('vote');
  if k not in TRAITS or vote not in (-1,1): raise ValueError('Invalid preference feedback')
  c.execute('UPDATE evo_traits SET v=max(0,min(100,v+?)) WHERE k=?',(vote*2,k)); g.event(c,'reflection',{'text':'Communication preference adjusted: '+k}); return snapshot(c)
 if action=='evo_exercise':
  s=field('subject');
  if s not in COURSES: raise ValueError('Unsupported subject')
  p,a=random.choice(COURSES[s]);
  if s=='mathematics':
   x,y=random.randint(1,20),random.randint(1,12); p=f'{x} {a} {y}'; a=str({'+':operator.add,'-':operator.sub,'*':operator.mul}[a](x,y))
  eid=c.execute('INSERT INTO evo_exercises(subject,prompt,expected,ts) VALUES(?,?,?,?)',(s,p,a,time.time())).lastrowid
  return {'id':eid,'prompt':p}
 if action=='evo_attempt':
  r=c.execute('SELECT * FROM evo_exercises WHERE id=? AND passed IS NULL',(d.get('id'),)).fetchone(); a=field('answer');
  if not r: raise ValueError('Exercise missing or already graded')
  ok=int(g.norm(a)==g.norm(r['expected']) if r['subject']!='mathematics' else a.strip()==r['expected']); c.execute('UPDATE evo_exercises SET answer=?,passed=? WHERE id=?',(a,ok,r['id'])); g.event(c,'reflection',{'text':'Academy exercise','subject':r['subject'],'passed':ok}); return {'passed':bool(ok),'expected':r['expected']}
 if action=='evo_practice':
  # Model is evaluated against a hidden reference, not shown the answer.
  ex=api(g,c,'evo_exercise',d); answer=g.model.ask('Answer this exercise with only the short answer: '+ex['prompt']); return dict(api(g,c,'evo_attempt',{'id':ex['id'],'answer':answer}),prompt=ex['prompt'],answer=answer)
 if action=='evo_skill':
  name=field('name',100); steps=field('steps'); c.execute('INSERT INTO evo_skills(name,steps) VALUES(?,?) ON CONFLICT(name) DO UPDATE SET steps=excluded.steps,success=0,failure=0',(name,steps)); g.event(c,'instruction',{'text':'Skill '+name+': '+steps,'status':'teacher recorded'}); return {'ok':True}
 if action=='evo_skill_feedback':
  name=field('name',100); ok=d.get('passed');
  if not isinstance(ok,bool): raise ValueError('Expected boolean')
  if not c.execute('UPDATE evo_skills SET success=success+?,failure=failure+? WHERE name=?',(int(ok),int(not ok),name)).rowcount: raise ValueError('Unknown skill')
  return {'ok':True}
 if action=='evo_imagine':
  topic=field('topic'); answer=g.model.ask('Hypothetical simulation only, not a real event. Compare two possible outcomes, assumptions, uncertainty and a safe test. Scenario: '+topic+'\nEvidence: '+json.dumps(g.memory.search(c,topic))[:6000]); return note('simulation',topic,answer)
 if action=='evo_reflect':
  stats=snapshot(c); conflicts=g.advanced.snapshot(c)['conflicts']; body='Practice results: '+json.dumps(stats['academy'])+'\nConflicting teachings: '+str(len(conflicts))+'\nNext: '+('Resolve conflicting lessons.' if conflicts else 'Practice the subject with the fewest graded attempts.'); return note('reflection','development',body)
 if action=='evo_propose':
  topic=field('topic'); body=g.model.ask('Suggest a small software improvement, tests, risks and rollback plan. Text proposal only; do not execute anything. Weakness: '+topic); c.execute('INSERT INTO proposals(ts,body) VALUES(?,?)',(time.time(),body)); return {'reply':body}
 if action=='evo_review':
  decision=d.get('decision'); pid=d.get('id');
  if decision not in ('accepted for manual review','rejected'): raise ValueError('Invalid decision')
  if not c.execute("UPDATE proposals SET status=? WHERE id=? AND status='pending'",(decision,pid)).rowcount: raise ValueError('Proposal unavailable')
  c.execute('INSERT INTO evo_review(proposal_id,decision,ts) VALUES(?,?,?)',(pid,decision,time.time())); return {'ok':True}
 raise ValueError('Unknown evolution action')

def daily(g):
 with g.LOCK,g.connect() as c:
  if not g.guardian.background(c,'evolution'): return
  if g.cognition.setting(c,'enabled')!='1': return
  day=datetime.now(timezone.utc).date().isoformat()
  if c.execute("SELECT 1 FROM evo_notes WHERE kind='daily reflection' AND topic=?",(day,)).fetchone(): return
  body=api(g,c,'evo_reflect',{})['reply']
  c.execute("INSERT INTO evo_notes(kind,topic,body,ts) VALUES('daily reflection',?,?,?)",(day,body,time.time()))
