import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "compat"))
import copy
import http.client
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from proxy import Proxy, cap_reasoning

class ReasoningPolicyTests(unittest.TestCase):
    def test_off_and_unrelated_fields_preserved(self):
        for value in ['off', 'none', 'low', None]:
            p={'reasoning_effort':value,'chat_template_kwargs':{'enable_thinking':False},'messages':[{'role':'user','content':'high'}],'tools':[]}
            original=copy.deepcopy(p)
            self.assertFalse(cap_reasoning(p,'low'));self.assertEqual(p,original)
        p={'reasoning':{'effort':'high'}};self.assertFalse(cap_reasoning(p,'none'));self.assertEqual(p['reasoning']['effort'],'high')
    def test_off_cap_turns_thinking_off_on_both_api_styles(self):
        chat={'messages':[{'role':'user','content':'high'}],'reasoning_effort':'high','chat_template_kwargs':{'reasoning_effort':'high','enable_thinking':True},'tools':[]}
        self.assertTrue(cap_reasoning(chat,'off'))
        self.assertEqual(chat['reasoning_effort'],'none');self.assertEqual(chat['chat_template_kwargs'],{'reasoning_effort':'none','enable_thinking':False})
        self.assertEqual(chat['messages'],[{'role':'user','content':'high'}]);self.assertNotIn('reasoning',chat)
        plain={'messages':[{'role':'user','content':'x'}]};self.assertTrue(cap_reasoning(plain,'off'));self.assertEqual(plain['reasoning_effort'],'none')
        responses={'input':'test','reasoning':{'effort':'low','summary':'auto'}}
        self.assertTrue(cap_reasoning(responses,'off'));self.assertEqual(responses,{'input':'test','reasoning':{'effort':'none','summary':'auto'}})
        bare={'input':'test'};self.assertTrue(cap_reasoning(bare,'off'));self.assertEqual(bare['reasoning'],{'effort':'none'})
        already={'input':'test','reasoning':{'effort':'none'}};self.assertFalse(cap_reasoning(already,'off'))
        self.assertFalse(cap_reasoning(['not','a','dict'],'off'))
    def test_real_proxy_forwards_capped_chat_and_responses(self):
        seen=[]
        class Capture(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                seen.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
                self.send_response(200);self.send_header('Content-Length','2');self.end_headers();self.wfile.write(b'{}')
        upstream=ThreadingHTTPServer(('127.0.0.1',0),Capture)
        proxy=Proxy(0,upstream.server_port,reasoning_effort_cap='low')
        for server in [upstream,proxy]:threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            cases=[('/v1/chat/completions',{'messages':[{'role':'user','content':'test'}],'reasoning_effort':'high','chat_template_kwargs':{'reasoning_effort':'high','enable_thinking':True}}),('/v1/responses',{'input':'test','reasoning':{'effort':'high','summary':'auto'}})]
            for route,payload in cases:
                conn=http.client.HTTPConnection('127.0.0.1',proxy.server_port,timeout=5)
                conn.request('POST',route,json.dumps(payload),{'Content-Type':'application/json'});r=conn.getresponse();self.assertEqual(r.status,200);r.read();conn.close()
            self.assertEqual(seen[0]['reasoning_effort'],'low');self.assertEqual(seen[0]['chat_template_kwargs'],{'reasoning_effort':'low','enable_thinking':True})
            self.assertEqual(seen[0]['messages'],cases[0][1]['messages']);self.assertEqual(seen[1],{'input':'test','reasoning':{'effort':'low','summary':'auto'}})
        finally:
            for server in [proxy,upstream]:server.shutdown();server.server_close()
