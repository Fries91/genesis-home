"""Genesis Living Mind V1.0 — persistent, bounded behavioral simulation.
No model calls, sensors, network requests, physical actions or permission changes.
"""
import time, uuid
import guardian, continuity, companion

VERSION = '1.0'
PROMPTS = {
    'learn': 'Could you teach me something new when you have a moment?',
    'review': 'Would you like to review something I have learned and correct any mistakes?',
    'checkin': 'Would you like to catch up, or shall I give you some space?',
}
TRAITS = ('curiosity', 'friendliness', 'patience', 'humour', 'caution')

def init(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS mind_settings(k TEXT PRIMARY KEY,v TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS mind_interactions(id INTEGER PRIMARY KEY,ts REAL NOT NULL,rating TEXT);
    CREATE TABLE IF NOT EXISTS mind_journal(id INTEGER PRIMARY KEY,ts REAL NOT NULL,kind TEXT NOT NULL,detail TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS mind_initiatives(id INTEGER PRIMARY KEY,ts REAL NOT NULL,kind TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'pending');
    """)
    defaults = {'identity':str(uuid.uuid4()), 'enabled':'0', 'last_tick':'0',
                'last_interaction':'0', 'last_initiative':'0', 'last_reflection':'0',
                'curiosity':'65', 'social':'50', 'confidence':'50', 'calm':'80', 'snooze_until':'0'}
    c.executemany('INSERT OR IGNORE INTO mind_settings VALUES(?,?)', defaults.items())

def settings(c):
    return dict(c.execute('SELECT k,v FROM mind_settings'))

def put(c,k,v):
    c.execute('UPDATE mind_settings SET v=? WHERE k=?',(str(v),k))

def change(c,k,delta):
    c.execute('UPDATE mind_settings SET v=CAST(max(0,min(100,CAST(v AS INTEGER)+?)) AS TEXT) WHERE k=?',(delta,k))

def journal(c,kind,detail,now):
    c.execute('INSERT INTO mind_journal(ts,kind,detail) VALUES(?,?,?)',(now,kind,detail))
    c.execute('DELETE FROM mind_journal WHERE id <= (SELECT max(id)-200 FROM mind_journal)')

def allowed(c):
    return settings(c)['enabled']=='1' and guardian.background(c,'evolution')

def open_to_contact(c):
    s=companion.settings(c)
    return (allowed(c) and continuity.mode(c)=='active' and continuity.get(c,'quiet')=='0'
            and s['context']=='available' and s['mode'] in ('adaptive','companion')
            and s['initiative']!='low')

def record_interaction(c):
    if not allowed(c): return None
    now=time.time()
    continuity.touch(c)
    put(c,'last_interaction',now)
    change(c,'social',-8)
    change(c,'curiosity',3)
    c.execute("UPDATE mind_initiatives SET status='superseded' WHERE status='pending'")
    return c.execute('INSERT INTO mind_interactions(ts) VALUES(?)',(now,)).lastrowid

def counts(c):
    n,days,ratings=c.execute("SELECT count(*),count(DISTINCT date(ts,'unixepoch')),count(rating) FROM mind_interactions").fetchone()
    return {'interactions':n,'active_days':days,'feedback':ratings}

def stage(n):
    for name,turns,days,feedback in [('Maturity',250,30,40),('Adolescence',100,14,15),
                                  ('Childhood',30,5,5),('Infancy',5,2,1)]:
        if n['interactions']>=turns and n['active_days']>=days and n['feedback']>=feedback: return name
    return 'Birth'

def tick(c,now=None):
    now=time.time() if now is None else now
    if not allowed(c): return
    s=settings(c)
    if now-float(s['last_tick'])<60:return
    put(c,'last_tick',now)
    # Bound changes across restart/sleep. No time-only developmental advancement.
    if continuity.mode(c)=='sleep':
        if now-float(s['last_reflection'])>=86400:
            row=c.execute('SELECT body FROM continuity_reviews ORDER BY id DESC LIMIT 1').fetchone()
            if row and now-float(continuity.get(c,'last_review'))<120:
                import json
                review=json.loads(row[0])
            else:review=continuity.review(c)
            journal(c,'reflection',f"Memory review: {review['memory_count']} records; {len(review['conflicts'])} conflicting topics. No facts changed.",now)
            put(c,'last_reflection',now)
        return
    if continuity.mode(c)!='active':return
    change(c,'curiosity',1)
    if s['last_interaction']!='0' and now-float(s['last_interaction'])>=300:
        change(c,'social',1)
    change(c,'calm',1)
    if not open_to_contact(c) or now<float(s['snooze_until']):return
    if s['last_interaction']=='0' or now-float(s['last_interaction'])<300:return
    cooldown=900 if companion.settings(c)['initiative']=='high' else 1800
    if now-float(s['last_initiative'])<cooldown:return
    c.execute("UPDATE mind_initiatives SET status='expired' WHERE status='pending' AND ts<?",(now-3600,))
    if c.execute("SELECT 1 FROM mind_initiatives WHERE status='pending'").fetchone():return
    traits=dict(c.execute('SELECT k,v FROM evo_traits'))
    state=settings(c)
    candidates={'learn':int(state['curiosity'])+traits.get('curiosity',50),
                'checkin':int(state['social'])+traits.get('friendliness',50),
                'review':100-int(state['confidence'])+traits.get('caution',50)}
    previous=c.execute('SELECT kind FROM mind_initiatives ORDER BY id DESC LIMIT 1').fetchone()
    if previous: candidates[previous[0]]-=35
    kind=max(candidates,key=candidates.get)
    c.execute('INSERT INTO mind_initiatives(ts,kind) VALUES(?,?)',(now,kind))
    put(c,'last_initiative',now)
    journal(c,'initiative','Prepared a local '+kind+' suggestion',now)
    c.execute("DELETE FROM mind_initiatives WHERE status!='pending' AND id <= (SELECT max(id)-200 FROM mind_initiatives)")

def context(c):
    s=settings(c)
    if not allowed(c):return {}
    return {'development_stage':stage(counts(c)),
            'behavioral_simulation':{k:int(s[k]) for k in ('curiosity','social','confidence','calm')},
            'communication_preferences':dict(c.execute('SELECT k,v FROM evo_traits')),
            'note':'Behavior parameters only, not subjective feelings or genuine consciousness.'}

def snapshot(c):
    s=settings(c); n=counts(c)
    pending=None
    if open_to_contact(c) and time.time()>=float(s['snooze_until']):
        r=c.execute("SELECT id,kind,ts FROM mind_initiatives WHERE status='pending' AND ts>=? ORDER BY id DESC LIMIT 1",(time.time()-3600,)).fetchone()
        if r:pending={'id':r[0],'text':PROMPTS[r[1]],'kind':r[1]}
    latest=c.execute('SELECT id FROM mind_interactions WHERE rating IS NULL ORDER BY id DESC LIMIT 1').fetchone()
    return {'version':VERSION,'identity':s['identity'],'birth':float(c.execute("SELECT v FROM meta WHERE k='birth'").fetchone()[0]),
            'enabled':s['enabled']=='1','running':allowed(c),'mode':continuity.mode(c),
            'stage':stage(n),'progress':n,'drives':{k:int(s[k]) for k in ('curiosity','social','confidence','calm')},
            'traits':dict(c.execute('SELECT k,v FROM evo_traits')),
            'initiative':pending,'feedback_id':latest[0] if latest else None,
            'journal':[dict(r) for r in c.execute('SELECT ts,kind,detail FROM mind_journal ORDER BY id DESC LIMIT 8')],
            'notice':'Simulated developmental behavior; not verified consciousness.'}

def api(c,a,d):
    now=time.time()
    if a=='mind_status':return snapshot(c)
    if a=='mind_settings':
        value=d.get('enabled')
        if type(value) is not bool:raise ValueError('Choose enable or disable')
        if value and not guardian.background(c,'evolution'):raise ValueError('Guardian evolution permission required')
        put(c,'enabled',int(value))
        if not value:c.execute("UPDATE mind_initiatives SET status='cancelled' WHERE status='pending'")
        journal(c,'setting','Living Mind '+('enabled' if value else 'disabled'),now)
        return snapshot(c)
    if not allowed(c):raise ValueError('Living Mind disabled or Guardian paused')
    if a=='mind_feedback':
        rating=d.get('rating'); iid=d.get('id')
        if rating not in ('helpful','correct_me') or type(iid) is not int:raise ValueError('Invalid feedback')
        if not c.execute('UPDATE mind_interactions SET rating=? WHERE id=? AND rating IS NULL',(rating,iid)).rowcount:raise ValueError('Interaction not found or already rated')
        good=rating=='helpful'
        change(c,'confidence',4 if good else -6)
        change(c,'curiosity',1 if good else 5)
        change(c,'calm',2 if good else -2)
        c.execute("UPDATE evo_traits SET v=max(0,min(100,v+1)) WHERE k=?",('friendliness' if good else 'caution',))
        journal(c,'feedback','Operator marked a remembered interaction '+rating,now)
    elif a=='mind_initiative':
        iid=d.get('id'); decision=d.get('decision')
        if type(iid) is not int or decision not in ('accept','dismiss','snooze'):raise ValueError('Invalid initiative response')
        if decision=='accept' and not open_to_contact(c):raise ValueError('Quiet or inactive context')
        if not c.execute("UPDATE mind_initiatives SET status=? WHERE id=? AND status='pending' AND ts>=?",(decision,iid,now-3600)).rowcount:raise ValueError('Initiative unavailable')
        if decision=='snooze':put(c,'snooze_until',now+7200)
        journal(c,'initiative','Operator chose '+decision,now)
    else:raise ValueError('Unknown Living Mind action')
    return snapshot(c)
