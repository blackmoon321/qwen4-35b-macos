import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "compat"))
import copy
import http.client
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from proxy import Proxy, RULES, repair_payload

def tool(name, batch, required):
    fields = {k: {'type': 'string'} for k in required}
    fields[batch] = {'type': 'array', 'items': {'type': 'object'}}
    return {'type': 'function', 'name': name, 'parameters': {'type': 'object', 'properties': fields}}

class SchemaTests(unittest.TestCase):
    def test_five_batch_schemas_and_input_unchanged(self):
        original = {'tools': [tool(n,b,r) for n,(b,r) in RULES.items()], 'input': 'untouched'}
        saved = copy.deepcopy(original)
        result, patched = repair_payload(original)
        self.assertEqual(set(patched), set(RULES))
        self.assertEqual(original, saved)
        for item in result['tools']:
            batch, required = RULES[item['name']]
            schema = item['parameters']['properties'][batch]['items']
            self.assertEqual(schema['required'], list(required))
            self.assertTrue(all(k in schema['properties'] for k in required))

    def test_existing_unknown_referenced_schemas_unchanged(self):
        for change in ({'properties': {'custom': {'type':'number'}}}, {'$ref':'#/$defs/x'}, {'oneOf':[]}):
            item = tool('set_goals','goals',('text',))
            item['parameters']['properties']['goals']['items'].update(change)
            payload = {'tools':[item]}
            self.assertEqual(repair_payload(payload), (payload, []))
        payload = {'tools':[tool('unknown','goals',('text',))]}
        self.assertEqual(repair_payload(payload), (payload, []))

    def test_chat_namespace_scope(self):
        item = tool('add_task_scope','entries',('kind','value'))
        item['parameters']['properties']['reason'] = {'type':'string'}
        nested = {'type':'function','function':{k:v for k,v in item.items() if k != 'type'}}
        result, patched = repair_payload({'tools':[{'type':'namespace','tools':[nested]}]})
        self.assertEqual(patched,['add_task_scope'])
        fields = result['tools'][0]['tools'][0]['function']['parameters']['properties']['entries']['items']['properties']
        self.assertEqual(set(fields),{'kind','value'})

class StreamingTests(unittest.TestCase):
    def test_browser_origin_preserved_without_allowing_foreign_origins(self):
        seen=[]
        class Upstream(BaseHTTPRequestHandler):
            def log_message(self,*args): pass
            def do_POST(self):
                self.rfile.read(int(self.headers.get('Content-Length','0')))
                seen.append((self.headers.get('Host'),self.headers.get('Origin')))
                ok=self.headers.get('Origin')=='http://'+self.headers.get('Host','')
                self.send_response(200 if ok else 403)
                self.send_header('Content-Length','0');self.end_headers()
        upstream=ThreadingHTTPServer(('127.0.0.1',0),Upstream)
        proxy=Proxy(0,upstream.server_port)
        for server in (upstream,proxy):
            threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            for host,origin,status in [
                (f'localhost:{proxy.server_port}',f'http://localhost:{proxy.server_port}',200),
                (f'127.0.0.1:{proxy.server_port}',f'http://127.0.0.1:{proxy.server_port}',200),
                (f'localhost:{proxy.server_port}','https://foreign.invalid',403),
                ('foreign.invalid','http://foreign.invalid',403),
            ]:
                conn=http.client.HTTPConnection('127.0.0.1',proxy.server_port,timeout=2)
                conn.request('POST','/v1/streams/lookup',b'{}',{'Host':host,'Origin':origin})
                response=conn.getresponse();self.assertEqual(response.status,status);response.read();conn.close()
            self.assertEqual(seen[0][0],f'localhost:{proxy.server_port}')
            self.assertNotEqual(seen[-1][0],'foreign.invalid')
        finally:
            for server in (proxy,upstream):server.shutdown();server.server_close()

    def test_stream_preserved_and_first_event_not_buffered(self):
        release = threading.Event()
        received = []
        first = b'event: response.created\ndata: {"id":"test"}\n\n'
        second = b'event: response.completed\ndata: {"status":"completed"}\n\n'
        class Upstream(BaseHTTPRequestHandler):
            def log_message(self,*args): pass
            def do_POST(self):
                received.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
                self.send_response(200)
                self.send_header('Content-Type','text/event-stream')
                self.end_headers()
                self.wfile.write(first); self.wfile.flush()
                release.wait(5)
                self.wfile.write(second); self.wfile.flush()
        upstream = ThreadingHTTPServer(('127.0.0.1',0),Upstream)
        proxy = Proxy(0, upstream.server_port)
        for server in (upstream,proxy):
            threading.Thread(target=server.serve_forever,daemon=True).start()
        conn = http.client.HTTPConnection('127.0.0.1',proxy.server_port,timeout=2)
        try:
            conn.request('POST','/v1/responses',json.dumps({'tools':[tool('set_goals','goals',('text',))]}),{'Content-Type':'application/json'})
            response = conn.getresponse()
            self.assertEqual(response.read(len(first)),first)
            self.assertFalse(release.is_set())
            release.set()
            self.assertEqual(response.read(),second)
            self.assertEqual(response.getheader('Content-Type'),'text/event-stream')
            self.assertIn('text',received[0]['tools'][0]['parameters']['properties']['goals']['items']['properties'])
        finally:
            release.set(); conn.close()
            for server in (proxy,upstream):
                server.shutdown(); server.server_close()

if __name__ == '__main__': unittest.main()
