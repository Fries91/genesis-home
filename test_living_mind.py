import os, tempfile, unittest, time, json
from pathlib import Path
from unittest.mock import patch
tmp=tempfile.TemporaryDirectory()
os.environ['GENESIS_DB']=str(Path(tmp.name)/'test.sqlite3')
os.environ['GENESIS_GUARDIAN_POLICY']=str(Path(tmp.name)/'policy.json')
Path(os.environ['GENESIS_GUARDIAN_POLICY']).write_text(json.dumps(dict(camera=False,audio=False,research=False,evolution=True)))
import genesis as g
import living_mind as m
import continuity, guardian

class MindTests(unittest.TestCase):
    def setUp(self):
        self.c=g.connect()
        for table in ('mind_settings','mind_interactions','mind_initiatives','mind_journal'):
            self.c.execute('DELETE FROM '+table)
        self.c.commit()
        m.init(self.c)
        self.c.execute("UPDATE guardian_settings SET v=0 WHERE k='paused'")
        self.c.execute("UPDATE guardian_settings SET v=1 WHERE k='evolution'")
        self.c.execute("UPDATE companion_settings SET v='available' WHERE k='context'")
        self.c.execute("UPDATE companion_settings SET v='adaptive' WHERE k='mode'")
        self.c.execute("UPDATE companion_settings SET v='balanced' WHERE k='initiative'")
        continuity.put(self.c,'mode','active')
        continuity.put(self.c,'quiet','0')
        self.c.commit()
    def tearDown(self):
        self.c.rollback()
        self.c.close()
    def enable(self):return g.api(self.c,'mind_settings',{'enabled':True})
    def test_additive_identity_survives_reopen(self):
        s=g.api(self.c,'mind_status',{})
        self.assertFalse(s['enabled'])
        self.assertEqual(s['stage'],'Birth')
        self.c.commit()
        with g.connect() as second:
            m.init(second)
            self.assertEqual(m.snapshot(second)['identity'],s['identity'])
    def test_remember_and_feedback(self):
        self.enable()
        with patch.object(g.model,'ask',return_value='Test answer') as ask:
            first=g.api(self.c,'companion_chat',{'text':'hello','addressed':True,'remember':False})
            self.assertIsNone(first['mind_id'])
            self.assertEqual(m.counts(self.c)['interactions'],0)
            second=g.api(self.c,'companion_chat',{'text':'hello','addressed':True,'remember':True})
            self.assertEqual(ask.call_count,2)
            self.assertIn('living_mind',ask.call_args.args[0])
        self.assertEqual(m.counts(self.c)['interactions'],1)
        r=g.api(self.c,'mind_feedback',{'id':second['mind_id'],'rating':'helpful'})
        self.assertEqual(r['progress']['feedback'],1)
        self.assertEqual(r['drives']['confidence'],54)
        with self.assertRaises(ValueError):g.api(self.c,'mind_feedback',{'id':second['mind_id'],'rating':'helpful'})
    def test_initiative_and_quiet(self):
        self.enable(); m.record_interaction(self.c); now=time.time()
        m.put(self.c,'last_interaction',now-400)
        with patch.object(g.model,'ask',side_effect=AssertionError('No AI calls allowed')):
            m.tick(self.c,now)
            suggestion=m.snapshot(self.c)['initiative']
            self.assertIsNotNone(suggestion)
            continuity.put(self.c,'quiet','1')
            self.assertIsNone(m.snapshot(self.c)['initiative'])
            with self.assertRaises(ValueError):g.api(self.c,'mind_initiative',{'id':suggestion['id'],'decision':'accept'})
            continuity.put(self.c,'quiet','0')
            g.api(self.c,'mind_initiative',{'id':suggestion['id'],'decision':'snooze'})
            self.assertIsNone(m.snapshot(self.c)['initiative'])
            m.tick(self.c,now+1801)
            self.assertEqual(self.c.execute('SELECT count(*) FROM mind_initiatives').fetchone()[0],1)
    def test_guardian_pause_and_disable(self):
        self.enable()
        self.c.execute("UPDATE guardian_settings SET v=1 WHERE k='paused'")
        self.assertFalse(m.snapshot(self.c)['running'])
        self.assertIsNone(m.record_interaction(self.c))
        with self.assertRaises(ValueError):g.api(self.c,'mind_settings',{'enabled':True})
        self.assertFalse(g.api(self.c,'mind_settings',{'enabled':False})['enabled'])
    def test_stage_requires_multiple_days_and_ratings(self):
        self.assertEqual(m.stage({'interactions':1000,'active_days':1,'feedback':1000}),'Birth')
        self.assertEqual(m.stage({'interactions':30,'active_days':5,'feedback':5}),'Childhood')
        self.assertEqual(m.stage({'interactions':250,'active_days':30,'feedback':40}),'Maturity')
    def test_sleep_reflection_local_only(self):
        self.enable(); continuity.put(self.c,'mode','sleep')
        with patch.object(g.model,'ask',side_effect=AssertionError('No external calls')):
            m.tick(self.c,time.time())
        self.assertIsNone(m.snapshot(self.c)['initiative'])
        self.assertTrue(any(x['kind']=='reflection' for x in m.snapshot(self.c)['journal']))
    def test_policy_evolution_lock(self):
        self.enable()
        self.c.execute("UPDATE guardian_settings SET v=0 WHERE k='evolution'")
        self.assertFalse(m.snapshot(self.c)['running'])
        self.assertEqual(m.context(self.c),{})
        self.assertIsNone(m.record_interaction(self.c))
    def test_no_change_when_disabled(self):
        self.assertIsNone(m.record_interaction(self.c))
        m.tick(self.c,time.time())
        self.assertEqual(m.counts(self.c)['interactions'],0)
        self.assertEqual(m.snapshot(self.c)['journal'],[])

if __name__=='__main__':unittest.main()
