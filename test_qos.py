import unittest
from qos_mikrotik import plan, apply, owned, Client

class FakeRouter:
    def __init__(self, fast=False, fail=False):
        self.rows=[]; self.fast=fast; self.fail=fail
    def queues(self): return list(self.rows)
    def request(self, method, path, body=None):
        if path=="/system/resource": return {"version":"7"}
        if path=="/ip/firewall/filter": return [{"action":"fasttrack-connection"}] if self.fast else []
        if method=="PUT":
            row=dict(body, **{".id":"*1"})
            if self.fail: row["max-limit"]="0/0"
            self.rows.append(row)
    def remove(self,row): self.rows.remove(row)

class QosTests(unittest.TestCase):
    def rules(self):
        return plan(["192.0.2.5"],"192.0.2.0/24",["192.0.2.1","192.0.2.2"],2,5)
    def test_rate_order(self):
        self.assertEqual(self.rules()[0]["max-limit"],"2000000/5000000")
    def test_protected(self):
        with self.assertRaises(ValueError):
            plan(["192.0.2.1"],"192.0.2.0/24",["192.0.2.1","192.0.2.2"],2,5)
    def test_verified_apply(self):
        r=FakeRouter()
        self.assertEqual(apply(r,self.rules()),1)
        self.assertTrue(owned(r.rows[0]))
    def test_fasttrack_block(self):
        r=FakeRouter(fast=True)
        with self.assertRaises(RuntimeError): apply(r,self.rules())
        self.assertEqual(r.rows,[])
    def test_failed_verification_rolls_back(self):
        r=FakeRouter(fail=True)
        with self.assertRaises(RuntimeError): apply(r,self.rules())
        self.assertEqual(r.rows,[])
    def test_existing_queue_not_modified(self):
        r=FakeRouter(); r.rows=[{"name":"admin-rule"}]
        with self.assertRaises(RuntimeError): apply(r,self.rules())
        self.assertEqual(r.rows,[{"name":"admin-rule"}])
    def test_http_rejected(self):
        with self.assertRaises(ValueError): Client("http://192.0.2.1","test","test")
