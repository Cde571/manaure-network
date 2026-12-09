import unittest
from qos_api import execute

ADAPTER={"ip":"192.0.2.2","gateway":"192.0.2.1","prefix":24}
DEVICES=[{"ip":"192.0.2.5","role":"peer"},{"ip":"192.0.2.2","role":"pc"},{"ip":"192.0.2.1","role":"router"}]
DATA={"action":"plan","gateway":"192.0.2.1","targets":["192.0.2.5"],"up":2,"down":5}
class ApiTests(unittest.TestCase):
    def test_plan(self):
        result=execute(DATA,ADAPTER,DEVICES)
        self.assertEqual(result["rules"][0]["max-limit"],"2000000/5000000")
        self.assertFalse(result["applied"])
    def test_protected(self):
        for target in ("192.0.2.1","192.0.2.2","192.0.2.7"):
            with self.assertRaises(ValueError):
                execute(dict(DATA,targets=[target]),ADAPTER,DEVICES)
    def test_wrong_gateway(self):
        with self.assertRaises(ValueError):
            execute(dict(DATA,gateway="192.0.2.9"),ADAPTER,DEVICES)
    def test_confirmation(self):
        with self.assertRaises(ValueError):
            execute(dict(DATA,action="apply",user="test",password="test"),ADAPTER,DEVICES)
    def test_boolean_rate(self):
        with self.assertRaises(ValueError):
            execute(dict(DATA,up=True),ADAPTER,DEVICES)
