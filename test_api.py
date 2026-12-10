import json, os, tempfile, subprocess, sys, time, urllib.request, urllib.error, http.cookiejar, unittest, socket
from pathlib import Path
class ApiTest(unittest.TestCase):
    def test_lifecycle(self):
        with tempfile.TemporaryDirectory() as d:
            with socket.socket() as sock: sock.bind(('127.0.0.1',0)); port=sock.getsockname()[1]
            env=dict(os.environ,RELIEFSWARM_PASSWORD='TestPassword123',RELIEFSWARM_DB=str(Path(d)/'test.sqlite3'))
            def start():
                p=subprocess.Popen([sys.executable,str(Path(__file__).with_name('run.py')),'--port',str(port)],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                for _ in range(60):
                    try: urllib.request.urlopen(f'http://127.0.0.1:{port}/api/health',timeout=.3).close(); return p
                    except OSError: time.sleep(.1)
                p.terminate(); raise RuntimeError('Server did not start')
            p=start(); base=f'http://127.0.0.1:{port}'; client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
            def call(path,data=None,expected=200):
                req=urllib.request.Request(base+path,data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json','X-ReliefSwarm':'1'} if data is not None else {})
                try: r=client.open(req,timeout=5)
                except urllib.error.HTTPError as e: r=e
                with r: self.assertEqual(r.code,expected); return json.loads(r.read())
            try:
                with client.open(base+'/') as response:
                    self.assertNotIn("script-src 'self' 'unsafe-inline'",response.headers['Content-Security-Policy'])
                    self.assertIn(b'/portal.js',response.read())
                with client.open(base+'/portal.js') as response:
                    self.assertIn('javascript',response.headers['Content-Type'])
                with client.open(base+'/lab') as response:
                    self.assertIn(b'Resilience Lab',response.read())
                with client.open(base+'/lab.js') as response:
                    self.assertIn('javascript',response.headers['Content-Type'])
                experiment=dict(scenario='compound',zone='Whitefield',supply='Medical kits',priority='Critical',quantity=60)
                comparison=call('/api/lab/preview',experiment)
                self.assertLess(comparison['experiment']['critical_planned'],comparison['baseline']['critical_planned'])
                call('/api/lab/preview',dict(experiment,quantity=1001),400)
                call('/api/state',expected=401); call('/api/login',{'password':'bad'},401)
                request=dict(zone='Whitefield',supply='Medical kits',qty=12,priority='Critical',note='Training')
                call('/api/request',dict(request,qty=-1),400)
                ticket=call('/api/request',request,201); id=ticket['id']; self.assertEqual(call('/api/track',{'code':ticket['code']})['status'],'Pending');call('/api/track',{'code':'bad'},404)
                call('/api/login',{'password':'TestPassword123'}); state=call('/api/state'); original=state['version']; self.assertNotIn('tracking',state['orders'][0]); initial=next(a['qty'] for a in state['stock'] if a['name']=='Medical kits')
                def action(name,**kw):
                    s=call('/api/state'); return call('/api/action',dict(action=name,version=s['version'],**kw))['state']
                action('plan',id=id); call('/api/action',dict(action='release',id=id,version=original),409); action('release',id=id); call('/api/action',dict(action='release',id=id,version=call('/api/state')['version']),409)
                action('scenario',scenario='flood'); self.assertEqual(call('/api/track',{'code':ticket['code']})['status'],'Blocked'); action('reroute',id=id); state=action('deliver',id=id); self.assertEqual(next(a['qty'] for a in state['stock'] if a['name']=='Medical kits'),initial-12); self.assertEqual(call('/api/track',{'code':ticket['code']})['status'],'Delivered')
                action('restock',supply='Medical kits',qty=12); call('/api/logout',{}); call('/api/state',expected=401)
                p.terminate();p.wait();p=start(); self.assertEqual(call('/api/track',{'code':ticket['code']})['status'],'Delivered')
            finally: p.terminate();p.wait()
if __name__=='__main__':unittest.main(verbosity=2)
