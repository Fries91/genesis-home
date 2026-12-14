"""Read-only operational telemetry. No prompts, credentials or raw images in activity tracking."""
import os,time,threading,sqlite3,shutil,subprocess,json
from contextlib import contextmanager
from pathlib import Path
lock=threading.Lock(); active={}; recent=[]; checks={}; serial=0
@contextmanager
def track(name):
 global serial
 with lock:
  serial+=1; ident=serial; start=time.time(); active[ident]={'action':name,'started':start}
 outcome='completed'
 try: yield
 except BaseException:
  outcome='failed'; raise
 finally:
  with lock:
   active.pop(ident,None); recent.append({'action':name,'outcome':outcome,'ts':time.time(),'duration_ms':round((time.time()-start)*1000)}); del recent[:-100]
def probe():
 try:
  p=subprocess.run(['tailscale','status','--json'],capture_output=True,text=True,timeout=4)
  d=json.loads(p.stdout); result='running' if p.returncode==0 and d.get('BackendState')=='Running' and d.get('Self',{}).get('Online') else 'not confirmed'
 except (OSError,ValueError,subprocess.TimeoutExpired): result='unavailable'
 with lock: checks['tailscale']={'status':result,'ts':time.time()}
def worker(stop):
 while not stop.is_set():
  probe(); stop.wait(60)
def snapshot(g):
 with lock: data={'active':list(active.values()),'recent':list(reversed(recent)),'network':dict(checks)}
 data.update(ts=time.time(),uptime=round(time.monotonic()-g.START),disk_free=shutil.disk_usage(g.DB.parent).free,model=os.environ.get('GENESIS_MODEL',''),provider='Gemini' if os.environ.get('GEMINI_API_KEY') else 'local / unconfigured')
 try:
  with sqlite3.connect(g.DB.resolve().as_uri()+'?mode=ro',uri=True,timeout=.2) as c:
   c.row_factory=sqlite3.Row
   import guardian,continuity,cognition
   data['database']='readable'; data['mode']=continuity.mode(c); data['guardian']=guardian.api(g,c,'guardian_status',{}); data['learning']=cognition.setting(c,'enabled')=='1'
   data['counts']={k:c.execute('SELECT count(*) FROM '+k).fetchone()[0] for k in ('memories','events','concepts','lessons','research')}
   data['goals']=[dict(r) for r in c.execute('SELECT id,kind,topic,status,ts FROM goals ORDER BY id DESC LIMIT 20')]
   data['cycles']=[dict(r) for r in c.execute('SELECT ts,action,detail FROM cyclelog ORDER BY id DESC LIMIT 30')]
   data['events']=[dict(r) for r in c.execute('SELECT id,ts,kind FROM events ORDER BY id DESC LIMIT 40')]
   data['journal']=[dict(r) for r in c.execute('SELECT ts,action,outcome FROM guardian_log ORDER BY id DESC LIMIT 30')]
   data['proposals']=c.execute("SELECT count(*) FROM lab_queue WHERE status='pending'").fetchone()[0]
   data['last_review']=float(continuity.get(c,'last_review'))
 except (sqlite3.Error,ValueError,OSError,KeyError): data['database']='check failed or busy'
 return data
