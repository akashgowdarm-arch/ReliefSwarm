import unittest, tempfile, subprocess, sys, os, socket, time, urllib.request, urllib.error, http.cookiejar, json
from pathlib import Path
from unittest.mock import patch
import integrations
class V3(unittest.TestCase):
 def test_roles_gps_and_security(self):
  with tempfile.TemporaryDirectory() as td:
   with socket.socket() as sock: sock.bind(('127.0.0.1',0)); port=sock.getsockname()[1]
   base=f'http://127.0.0.1:{port}'; env=dict(os.environ,RELIEFSWARM_DB=td+'/db.sqlite',RELIEFSWARM_PASSWORD='TestPassword123456',GEMINI_API_KEY='',OSRM_BASE_URL='',ORS_API_KEY='')
   p=subprocess.Popen([sys.executable,'run.py','--port',str(port)],cwd=Path(__file__).parent,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
   def client(): return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
   op,ngo,driver,other=client(),client(),client(),client()
   def call(c,path,data=None,expected=200,headers=None):
    h={'Content-Type':'application/json','X-ReliefSwarm':'1'} if data is not None else {};h.update(headers or {})
    try:r=c.open(urllib.request.Request(base+path,data=json.dumps(data).encode() if data is not None else None,headers=h),timeout=8)
    except urllib.error.HTTPError as e:r=e
    with r:
     body=json.loads(r.read());self.assertEqual(r.code,expected,(path,body));return body
   try:
    for _ in range(60):
     try:call(op,'/api/health');break
     except OSError:time.sleep(.1)
    call(op,'/api/login',{'password':env['RELIEFSWARM_PASSWORD']});call(ngo,'/api/accounts',expected=401)
    def provision(u,role,vehicle=None):call(op,'/api/accounts',dict(username=u,password='PartnerTest1234',role=role,label=u,vehicle=vehicle),201)
    provision('ngo-one','ngo');provision('ngo-two','ngo')
    for c,u in [(ngo,'ngo-one'),(other,'ngo-two')]:call(c,'/api/partner/login',dict(username=u,password='PartnerTest1234'))
    request=dict(zone='Whitefield',supply='Medical kits',qty=12,priority='Critical',note='Training')
    o=call(ngo,'/api/partner/request',request,201);mid=o['id'];self.assertEqual(len(call(ngo,'/api/partner/me')['requests']),1);self.assertEqual(call(other,'/api/partner/me')['requests'],[])
    call(ngo,'/api/live/gps',expected=401);call(ngo,'/api/partner/gps',{},403)
    def action(a):return call(op,'/api/action',dict(action=a,id=mid,version=call(op,'/api/state')['version']))['state']
    s=action('plan');vid=next(x['vehicle'] for x in s['orders'] if x['id']==mid);provision('driver-one','driver',vid);call(driver,'/api/partner/login',dict(username='driver-one',password='PartnerTest1234'));call(driver,'/api/partner/request',request,403)
    gps=dict(mission=mid,lat=12.9,lon=77.6,accuracy=12);call(driver,'/api/partner/gps',gps,409);action('release');call(driver,'/api/partner/gps',dict(gps,lat=100),400);call(driver,'/api/partner/gps',dict(gps,mission='RS-999'),409);call(driver,'/api/partner/gps',gps);self.assertEqual(call(op,'/api/live/gps')['locations'][0]['status'],'fresh');call(driver,'/api/partner/gps/stop',{});self.assertEqual(call(op,'/api/live/gps')['locations'],[])
    call(driver,'/api/partner/report',{'mission':mid});arrival_version=call(op,'/api/state')['version'];call(driver,'/api/partner/report',{'mission':mid});self.assertEqual(call(op,'/api/state')['version'],arrival_version);self.assertTrue(call(driver,'/api/partner/me')['reported']);self.assertEqual(call(op,'/api/track',{'code':o['code']})['status'],'En route');action('deliver');call(driver,'/api/partner/gps',gps,409)
    call(op,'/api/accounts/revoke',{'username':'driver-one'});call(driver,'/api/partner/me',expected=401)
    call(op,'/api/accounts/reset',{'username':'driver-one','password':'NewPassword1234'});call(driver,'/api/partner/login',dict(username='driver-one',password='NewPassword1234'))
    call(op,'/api/live/ai',{},503);call(op,'/api/live/route',dict(hub='North relief hub',zone='Whitefield'),503);call(op,'/api/accounts',{},403,{'Origin':'https://evil.example'})
   finally:p.terminate();p.wait()
 def test_provider_adapters(self):
  rows=[{'current':dict(temperature_2m=22,precipitation=7,weather_code=95,wind_speed_10m=12,time=integrations.utc())} for _ in integrations.ZONES]
  with patch.object(integrations,'fetch',return_value=rows),patch.object(integrations,'_weather',None),patch.object(integrations,'_fetched',0),patch.object(integrations,'_failed',0):
   r=integrations.weather();self.assertEqual(r['status'],'live');self.assertEqual(r['zones'][0]['advisory'],'Review')
   integrations._fetched=0
   with patch.object(integrations,'fetch',side_effect=OSError):self.assertEqual(integrations.weather()['status'],'stale')
  with patch.dict(os.environ,{'GEMINI_API_KEY':'mock-key'}),patch.object(integrations,'fetch',return_value={'candidates':[{'content':{'parts':[{'text':'Review weather uncertainty.'}]}}]}):self.assertEqual(integrations.ai_review({})['status'],'generated')
  with patch.dict(os.environ,{'OSRM_BASE_URL':'https://mock.example'}),patch.object(integrations,'fetch',return_value={'code':'Ok','routes':[{'distance':1200,'duration':300}]}):self.assertEqual(integrations.route_candidate('North relief hub','Whitefield')['options'][0]['distance_km'],1.2)
if __name__=='__main__':unittest.main(verbosity=2)
