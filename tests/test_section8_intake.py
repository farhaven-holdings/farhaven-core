import unittest
from copy import deepcopy
from section8_underwriting import scan
from section8_intake import plan_intake,HEADER
from filter_deals import property_key
from test_section8 import property,evidence,POLICY,DAY,NOW
class IntakeTests(unittest.TestCase):
    def test_dedup_and_protect_existing(self):
        p=property();p['listing_url']='https://example.com/test';e=evidence();r=scan([p],{property_key(p):e},POLICY,DAY,NOW);r['records'][0].update(listing_url=p['listing_url'],property_facts={'city':'Detroit','bedrooms':3,'bathrooms':2})
        header=['']*76;header[0]='Property ID';header[13]='Ask Price';header[74]='Live-in caretaker';header[75]=HEADER
        plan=plan_intake(r,{property_key(p):e},POLICY,[header],{},1);self.assertEqual(plan['required_rows'],2);self.assertEqual(plan['expected'][0]['cells']['75'],True)
        row=['']*76;row[0]='CORE-existing';row[1]=p['address'];row[2]=p['city'];row[4]=p['zip'];row[13]=p['asking_price'];row[69]='Interested';row[74]=False
        plan=plan_intake(r,{property_key(p):e},POLICY,[header,row],{},2);self.assertTrue(plan['expected'][0]['existing']);self.assertNotIn('cells',plan['expected'][0]);self.assertEqual(plan['expected'][0]['id'],'CORE-existing')
        plan=plan_intake(r,{property_key(p):e},POLICY,[header,row],{'CORE-existing':'Pass'},2);self.assertFalse(plan['expected'])
        with self.assertRaises(ValueError):plan_intake(r,{property_key(p):e},POLICY,[header,row,row],{},3)
        r['records'][0]['alternatives'][0]['stress']['net_cf']+=1
        with self.assertRaises(ValueError):plan_intake(r,{property_key(p):e},POLICY,[header],{},1)
