"""Local Responses bridge: expose only tools already discovered by Codex.
No model weights, auth settings, MCP permissions, or upstream configuration change.
"""
import argparse
import copy
import http.server
import json
import urllib.error
import urllib.request

MARKER = 'strata-codex-deferred-tools-v1'
UPSTREAM = 'http://127.0.0.1:18086'   # replaced by --upstream-port

def promote_discovered(body):
    declared = body.setdefault('tools', [])
    by_key = {(t.get('type'), t.get('name')): t for t in declared}
    for item in body.get('input', []) if isinstance(body.get('input'), list) else []:
        if item.get('type') != 'tool_search_output':
            continue
        for tool in item.get('tools', []):
            key = (tool.get('type'), tool.get('name'))
            if key not in by_key:
                tool = copy.deepcopy(tool)
                declared.append(tool)
                by_key[key] = tool
            elif tool.get('type') == 'namespace':
                members = by_key[key].setdefault('tools', [])
                seen = {t.get('name') for t in members}
                for member in tool.get('tools', []):
                    if member.get('name') not in seen:
                        members.append(copy.deepcopy(member))
                        seen.add(member.get('name'))
    return body

class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.0'
    def do_GET(self):
        if self.path == '/_local_tool_proxy_health':
            data = json.dumps({'service': MARKER, 'upstream': UPSTREAM}).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        self.forward()
    def do_POST(self):
        self.forward()
    def forward(self):
        data = None
        if self.command == 'POST':
            n = int(self.headers.get('Content-Length', 0))
            if n > 32 * 1024 * 1024:
                self.send_error(413)
                return
            data = self.rfile.read(n)
            if self.path.rstrip('/') == '/v1/responses':
                try:
                    data = json.dumps(promote_discovered(json.loads(data))).encode()
                except (ValueError, TypeError, AttributeError):
                    self.send_error(400, 'Invalid Responses request')
                    return
        req = urllib.request.Request(UPSTREAM + self.path, data=data, method=self.command,
                                     headers={'Content-Type': self.headers.get('Content-Type', 'application/json'),
                                              'Accept': self.headers.get('Accept', '*/*')})
        try:
            try:
                response = urllib.request.urlopen(req, timeout=1800)
            except urllib.error.HTTPError as err:
                response = err
        except (urllib.error.URLError, TimeoutError) as err:
            self.send_error(502, str(err))
            return
        try:
            with response:
                self.send_response(response.status)
                for key in ('Content-Type', 'Content-Length', 'Cache-Control'):
                    if response.headers.get(key):
                        self.send_header(key, response.headers[key])
                self.end_headers()
                while chunk := response.read1(8192):
                    self.wfile.write(chunk)
                    self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=18090)
    parser.add_argument('--upstream-port', type=int, default=18086)
    args = parser.parse_args()
    UPSTREAM = f'http://127.0.0.1:{args.upstream_port}'
    http.server.ThreadingHTTPServer(('127.0.0.1', args.port), Handler).serve_forever()
