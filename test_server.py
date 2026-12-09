import unittest
from server import normalize, ping

class DiscoveryTests(unittest.TestCase):
    def test_subnet_and_neighbors(self):
        data = {"ip":"10.20.30.4","prefix":23,"gateway":"10.20.30.1","mac":"test","neighbors":[
            {"IPAddress":"10.20.30.1","State":"Reachable"},
            {"IPAddress":"10.20.31.255"},
            {"IPAddress":"10.20.30.255"},
            {"IPAddress":"10.20.30.4"},
            {"IPAddress":"224.0.0.1"},
            {"IPAddress":"192.0.2.1"},
            {"IPAddress":"10.20.30.1"}]}
        devices=normalize(data)
        self.assertEqual([d["role"] for d in devices],["pc","router","peer"])
        self.assertEqual(devices[-1]["ip"],"10.20.30.255")
    def test_invalid_ping_target(self):
        self.assertIsNone(ping("not an ip"))

if __name__ == "__main__":
    unittest.main()
