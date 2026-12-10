import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from download_models import download
ROOT=Path(__file__).resolve().parents[1]

class DownloadTests(unittest.TestCase):
    def test_resume_restart_and_corruption(self):
        content=b'verified test artifact\n'*100
        digest=hashlib.sha256(content).hexdigest()
        class Source(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_GET(self):
                start=int(self.headers.get('Range','bytes=0-')[6:-1])
                if self.path=='/ignore-range':start=0
                self.send_response(206 if start else 200)
                if start:self.send_header('Content-Range',f'bytes {start}-{len(content)-1}/{len(content)}')
                self.send_header('Content-Length',str(len(content)-start));self.end_headers();self.wfile.write(content[start:])
        server=ThreadingHTTPServer(('127.0.0.1',0),Source)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            with tempfile.TemporaryDirectory() as folder:
                for i,route in enumerate(['/range','/ignore-range']):
                    target=Path(folder)/str(i);target.with_name(target.name+'.partial').write_bytes(content[:100])
                    download(f'http://127.0.0.1:{server.server_port}{route}',target,len(content),digest)
                    self.assertEqual(target.read_bytes(),content)
                    download('http://127.0.0.1:1/not-requested',target,len(content),digest)
                target=Path(folder)/'bad'
                with self.assertRaises(ValueError):download(f'http://127.0.0.1:{server.server_port}/range',target,len(content),'0'*64)
                self.assertFalse(target.exists())
        finally:server.shutdown();server.server_close()

class ConfigurationTests(unittest.TestCase):
    def test_priority_total_context_and_literal_values(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'config').mkdir();(root/'scripts').mkdir()
            for name in ['launch-model.sh','scripts/common.sh','config/default.env']:shutil.copy2(ROOT/name,root/name)
            (root/'config/local.env').write_text('QWEN4_SLOTS=3\nQWEN4_CONTEXT=32768\nQWEN4_MODELS_DIR=/tmp/models with spaces\n')
            env={k:v for k,v in os.environ.items() if not k.startswith('QWEN4_')}
            env.update(QWEN4_SLOTS='2',QWEN4_DRY_RUN='1',QWEN4_PYTHON=sys.executable)
            out=subprocess.check_output(['/bin/bash',str(root/'launch-model.sh')],env=env,text=True)
            import json
            args=json.loads(out.splitlines()[-1]);self.assertEqual(args[args.index('-c')+1],'65536');self.assertEqual(args[args.index('-np')+1],'2')
            self.assertTrue(args[args.index('-m')+1].startswith('/tmp/models with spaces/'))
            self.assertEqual(args[args.index('--reasoning-effort')+1],'low')
            env['QWEN4_SLOTS']='0'
            r=subprocess.run(['/bin/bash',str(root/'launch-model.sh')],env=env,capture_output=True)
            self.assertNotEqual(r.returncode,0)
