import unittest,os
from unittest.mock import patch
import integrations as i
class RoutingTests(unittest.TestCase):
 def test_ors(self):
  raw={'type':'FeatureCollection','features':[{'geometry':{'type':'LineString','coordinates':[[77.597,13.035],[77.75,12.9698]]},'properties':{'summary':{'distance':17000,'duration':1800}}}]}
  with patch.dict(os.environ,{'ORS_API_KEY':'mock'}),patch.object(i,'fetch',return_value=raw) as f:
   r=i.route_candidate('North relief hub','Whitefield')
   self.assertEqual(r['options'][0]['distance_km'],17)
   self.assertEqual(r['options'][0]['duration_minutes'],30)
   self.assertEqual(r['source'],'openrouteservice')
   self.assertEqual(f.call_args.args[0],'https://api.heigit.org/openrouteservice/v2/directions/driving-car/geojson')
   self.assertEqual(f.call_args.args[2],{'Authorization':'mock','Accept':'application/geo+json'})
   self.assertNotIn('mock',f.call_args.args[0])
 def test_invalid_geometry(self):
  with self.assertRaises(ValueError):i._route_option(100,100,[[999,0],[1,2]])
 def test_same_location(self):
  with patch.dict(os.environ,{'ORS_API_KEY':'mock'}),patch.object(i,'fetch') as f:
   with self.assertRaises(RuntimeError):i.route_candidate('North relief hub','Hebbal')
   f.assert_not_called()
 def test_provider_failure(self):
  with patch.dict(os.environ,{'ORS_API_KEY':'mock'}),patch.object(i,'fetch',side_effect=OSError):
   with self.assertRaises(RuntimeError):i.route_candidate('North relief hub','Whitefield')
if __name__=='__main__':unittest.main()
