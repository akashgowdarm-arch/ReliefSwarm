import os,unittest,time
from unittest.mock import patch
import integrations as i
class WeatherTests(unittest.TestCase):
 def setUp(self):
  for k,v in [('_weather',None),('_fetched',0),('_failed',0)]:
   p=patch.object(i,k,v);p.start();self.addCleanup(p.stop)
 def test_primary(self):
  rows=[{'current':dict(temperature_2m=25,precipitation=0,weather_code=0,wind_speed_10m=8,time=i.utc())} for _ in i.ZONES]
  with patch.object(i,'fetch',return_value=rows) as f:
   self.assertEqual(i.weather()['status'],'live');self.assertEqual(len(i.weather()['zones']),4);self.assertEqual(f.call_count,1)
 def test_fallback(self):
  def request(url,**kw):
   if 'open-meteo' in url:raise OSError('private URL not logged')
   return {'current':dict(temp_c=23,precip_mm=7,wind_kph=41,last_updated_epoch=int(time.time()),condition={'text':'Heavy rain'})}
  with patch.dict(os.environ,{'WEATHERAPI_KEY':'mock'}),patch.object(i,'fetch',side_effect=request):
   r=i.weather();self.assertEqual(r['status'],'live');self.assertEqual(len(r['zones']),4);self.assertEqual(r['zones'][0]['advisory'],'Review')
 def test_partial(self):
  with patch.dict(os.environ,{'WEATHERAPI_KEY':'mock'}),patch.object(i,'_open_meteo',side_effect=OSError),patch.object(i,'_weatherapi_zone',side_effect=lambda name,coords,key: {'zone':name} if name=='Hebbal' else (_ for _ in ()).throw(OSError())):
   r=i.weather();self.assertEqual(r['status'],'partial');self.assertIn('Whitefield',r['message'])
 def test_invalid_values(self):
  with self.assertRaises(ValueError):i._check_values(float('nan'),0,0)
 def test_unavailable(self):
  with patch.dict(os.environ,{'WEATHERAPI_KEY':''}),patch.object(i,'_open_meteo',side_effect=OSError):
   self.assertEqual(i.weather()['status'],'unavailable')
if __name__=='__main__':unittest.main()
