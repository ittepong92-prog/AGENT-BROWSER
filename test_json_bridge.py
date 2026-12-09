import unittest
from json_bridge import dispatch

class BridgeTest(unittest.TestCase):
    def test_open(self):
        result = dispatch({'action':'open','url':'https://example.com'}, lambda code: {'ok':True,'output':code})
        self.assertTrue(result['ok'])
        self.assertIn('new_tab("https://example.com")', result['output'])
    def test_health(self):
        self.assertTrue(dispatch({'action':'health'}, None)['ok'])
    def test_reject(self):
        for req in [None, {'action':'exec','code':'x'}, {'action':'open','url':'http://localhost'}, {'action':'open','url':'https://example.com','code':'x'}, {'action':'open','url':'https://example.com.evil.test'}]:
            with self.subTest(req=req):
                self.assertFalse(dispatch(req, None)['ok'])
    def test_failure(self):
        self.assertFalse(dispatch({'action':'open','url':'https://example.com'}, lambda code: {'ok':False,'error':'failed'})['ok'])

if __name__=='__main__': unittest.main()
