"""Streaming proxy for ARTEX tool schemas, with a loopback-only model upstream.

Model-bound schemas are enriched; an optional low effort cap handles clients
that explicitly request higher reasoning effort. Arguments, messages and response
bytes are never rewritten. Request/response bodies are not logged.
"""
import argparse
import copy
import gzip
import http.client
import json
import threading
import time
import urllib.parse
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from fact_schema import intent_context, constrain_record_fact

RULES = {
    'add_intent': ('intents', ('summary',)),
    'record_fact': ('facts', ('summary',)),
    'set_goals': ('goals', ('text',)),
    'set_constraints': ('constraints', ('text',)),
    'add_task_scope': ('entries', ('kind', 'value')),
}
ROUTES = {'/v1/responses', '/responses', '/v1/chat/completions', '/chat/completions'}
HOP = {'connection', 'keep-alive', 'proxy-authenticate', 'proxy-authorization',
       'te', 'trailer', 'transfer-encoding', 'upgrade'}
MAX_BODY = 64 * 1024 * 1024


def repair_payload(payload):
    result = copy.deepcopy(payload)
    patched = []
    intent_ids, _ = intent_context(result) if isinstance(result, dict) else ([], 'none')

    def visit(tools):
        if not isinstance(tools, list):
            return
        for tool in tools:
            if not isinstance(tool, dict):
                continue
            if tool.get('type') == 'namespace':
                visit(tool.get('tools'))
                continue
            if tool.get('type') != 'function':
                continue
            fn = tool.get('function', tool)
            if not isinstance(fn, dict):
                continue
            name = fn.get('name')
            if name == 'record_fact' and constrain_record_fact(fn, intent_ids):
                patched.append(name)
                continue
            if name not in RULES:
                continue
            schema = fn.get('parameters')
            if not isinstance(schema, dict):
                continue
            props = schema.get('properties')
            if not isinstance(props, dict):
                continue
            batch, required = RULES[name]
            array = props.get(batch)
            if not isinstance(array, dict) or array.get('type') != 'array':
                continue
            items = array.get('items')
            # Respect any explicitly defined or referenced schema.
            if (not isinstance(items, dict) or items.get('type') != 'object'
                    or items.get('properties') or '$ref' in items
                    or any(k in items for k in ('allOf', 'anyOf', 'oneOf'))):
                continue
            fields = {k: copy.deepcopy(v) for k, v in props.items() if k != batch
                      and (name != 'add_task_scope' or k in ('kind', 'value'))}
            if not all(k in fields for k in required):
                continue
            items['properties'] = fields
            items['required'] = list(dict.fromkeys([*items.get('required', []), *required]))
            patched.append(name)
    if isinstance(result, dict):
        visit(result.get('tools'))
    return result, patched


def cap_reasoning(payload, cap):
    """Lower explicit effort values only; preserve off and all unrelated fields.

    cap 'off' turns thinking off for every request, whatever level it names
    (Strata reads effort 'none' as no thinking on both API styles).
    """
    if not isinstance(payload, dict):
        return False
    if cap == 'off':
        before = json.dumps(payload, sort_keys=True)
        if 'messages' in payload:
            payload['reasoning_effort'] = 'none'
        if 'input' in payload or isinstance(payload.get('reasoning'), dict):
            reasoning = payload.get('reasoning')
            payload['reasoning'] = {**(reasoning if isinstance(reasoning, dict) else {}), 'effort': 'none'}
        kwargs = payload.get('chat_template_kwargs')
        if isinstance(kwargs, dict):
            if 'reasoning_effort' in kwargs:
                kwargs['reasoning_effort'] = 'none'
            if 'enable_thinking' in kwargs:
                kwargs['enable_thinking'] = False
        return json.dumps(payload, sort_keys=True) != before
    if cap != 'low':
        return False
    changed = False
    fields = [(payload, 'reasoning_effort')]
    if isinstance(payload.get('reasoning'), dict):
        fields.append((payload['reasoning'], 'effort'))
    if isinstance(payload.get('chat_template_kwargs'), dict):
        fields.append((payload['chat_template_kwargs'], 'reasoning_effort'))
    for obj, key in fields:
        value = obj.get(key)
        if isinstance(value, str) and value in ('medium', 'high', 'xhigh', 'max'):
            obj[key] = 'low'
            changed = True
    return changed


class Proxy(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, port, backend_port, host='127.0.0.1', reasoning_effort_cap='none'):
        super().__init__((host, port), Handler)
        self.backend_port = backend_port
        self.reasoning_effort_cap = reasoning_effort_cap
        self.stats_lock = threading.Lock()
        self.requests = 0
        self.patches = {}
        self.fact_contexts = {}


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    server_version = 'LocalLLMCompat/2'

    def log_message(self, *_):
        pass

    def json_reply(self, status, value):
        body = json.dumps(value).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def dispatch(self):
        path = urllib.parse.urlsplit(self.path).path
        if self.command == 'GET' and path == '/__compat/info':
            with self.server.stats_lock:
                info = {'adapter': 'local-llm-artex-compat', 'version': 2,
                        'backend_port': self.server.backend_port,
                        'reasoning_effort_cap': self.server.reasoning_effort_cap,
                        'listen_host': self.server.server_address[0],
                        'requests': self.server.requests, 'patches': dict(self.server.patches),
                        'fact_contexts': dict(self.server.fact_contexts)}
            self.json_reply(200, info)
            return
        if self.headers.get('Transfer-Encoding'):
            self.json_reply(411, {'error': {'message': 'Content-Length is required'}})
            self.close_connection = True
            return
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if length < 0 or length > MAX_BODY:
                raise ValueError('Request is too large')
            body = self.rfile.read(length)
            if len(body) != length:
                raise ValueError('Incomplete request body')
        except ValueError as exc:
            self.json_reply(400, {'error': {'message': str(exc)}})
            self.close_connection = True
            return
        patched = []
        reasoning_capped = False
        fact_source = None
        fact_id_count = 0
        encoding_removed = False
        if self.command == 'POST' and path in ROUTES:
            try:
                encoding = self.headers.get('Content-Encoding', 'identity').lower()
                if encoding == 'gzip':
                    body = gzip.decompress(body)
                elif encoding == 'deflate':
                    body = zlib.decompress(body)
                elif encoding == 'zstd':
                    from compression import zstd
                    body = zstd.decompress(body)
                elif encoding != 'identity':
                    raise ValueError('Unsupported request Content-Encoding')
                if len(body) > MAX_BODY:
                    raise ValueError('Decoded request is too large')
                payload, patched = repair_payload(json.loads(body))
                reasoning_capped = cap_reasoning(payload, self.server.reasoning_effort_cap)
                if 'record_fact' in patched:
                    ids, fact_source = intent_context(payload)
                    fact_id_count = len(ids)
                body = json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode()
                encoding_removed = True
            except (ValueError, OSError, ImportError) as exc:
                self.json_reply(400, {'error': {'message': 'Invalid JSON request or encoding: ' + type(exc).__name__}})
                return
        headers = {k: v for k, v in self.headers.items()
                   if k.lower() not in HOP | {'host', 'content-length'}
                   and not (encoding_removed and k.lower() == 'content-encoding')}
        # Preserve the browser-visible local interface authority. Otherwise http.client
        # substitutes backend :18084 and llama.cpp rejects same-origin UI POSTs.
        # Do not forward arbitrary Host values or relax upstream origin checks.
        public_host = self.headers.get('Host', '')
        interface_ip = self.connection.getsockname()[0]
        if public_host.lower() in {f'localhost:{self.server.server_port}',
                                   f'127.0.0.1:{self.server.server_port}',
                                   f'{interface_ip}:{self.server.server_port}'}:
            headers['Host'] = public_host
        if body or self.command in ('POST', 'PUT', 'PATCH'):
            headers['Content-Length'] = str(len(body))
        upstream = http.client.HTTPConnection('127.0.0.1', self.server.backend_port, timeout=900)
        started = time.monotonic()
        status = 502
        sent_headers = False
        try:
            # Forward only an origin-form path to the fixed loopback upstream.
            parsed = urllib.parse.urlsplit(self.path)
            target = parsed.path + (('?' + parsed.query) if parsed.query else '')
            upstream.request(self.command, target, body=body if body else None, headers=headers)
            response = upstream.getresponse()
            status = response.status
            self.send_response(status, response.reason)
            for key, value in response.getheaders():
                if key.lower() not in HOP | {'content-length', 'server', 'date'}:
                    self.send_header(key, value)
            no_body = self.command == 'HEAD' or status in (204, 304)
            if not no_body:
                self.send_header('Transfer-Encoding', 'chunked')
            self.end_headers()
            sent_headers = True
            if not no_body:
                while chunk := response.read1(65536):
                    self.wfile.write(f'{len(chunk):x}\r\n'.encode() + chunk + b'\r\n')
                    self.wfile.flush()
                self.wfile.write(b'0\r\n\r\n')
                self.wfile.flush()
        except (OSError, http.client.HTTPException):
            if not sent_headers:
                try:
                    self.json_reply(502, {'error': {'message': 'Local model upstream unavailable'}})
                except OSError:
                    pass
            self.close_connection = True
        finally:
            upstream.close()
            with self.server.stats_lock:
                self.server.requests += 1
                for name in patched:
                    self.server.patches[name] = self.server.patches.get(name, 0) + 1
                if fact_source:
                    self.server.fact_contexts[fact_source] = self.server.fact_contexts.get(fact_source, 0) + 1
            print(json.dumps({'method': self.command, 'route': path, 'status': status,
                              'patched_tools': patched, 'reasoning_capped': reasoning_capped,
                              'fact_intent_source': fact_source,
                              'fact_intent_count': fact_id_count,
                              'seconds': round(time.monotonic()-started, 3)}), flush=True)

    do_GET = dispatch
    do_POST = dispatch
    do_PUT = dispatch
    do_PATCH = dispatch
    do_DELETE = dispatch
    do_OPTIONS = dispatch
    do_HEAD = dispatch


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=18082)
    parser.add_argument('--backend-port', type=int, default=18084)
    parser.add_argument('--reasoning-effort-cap', choices=['none', 'low', 'off'], default='none')
    args = parser.parse_args()
    if args.port == args.backend_port:
        parser.error('public and backend ports must differ')
    print(json.dumps({'adapter': 'local-llm-artex-compat', 'listen': f'{args.host}:{args.port}',
                      'backend': f'127.0.0.1:{args.backend_port}'}), flush=True)
    Proxy(args.port, args.backend_port, args.host, args.reasoning_effort_cap).serve_forever()
