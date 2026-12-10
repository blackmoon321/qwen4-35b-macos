"""Cases, local tool sandbox and grading for the reasoning-effort evaluation (bench/eval_effort.py).

Four code-analysis tasks whose answers come from executing the code, and three tool workflows that run
against test-local fakes. Nothing here talks to ARTEX; tool effects stay inside the output folder.
The runner sets OUT (where each trial is written) and query (how a request is sent) before calling run().
"""
import ast,copy,json,pathlib,subprocess,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1]
OUT=None
query=None

def dump(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2))
def emit(*v):print(*v,flush=True)
def parse_json(s):
    s=s.strip()
    if s.startswith('```'):s=s[s.find('\n')+1:];s=s.rsplit('```',1)[0]
    return json.loads(s)

CACHE_CODE='''DOCS = {('A', '7'): {'tenant':'A', 'text':'alpha'}, ('B', '7'): {'tenant':'B', 'text':'beta'}}
CACHE = {}
def get_document(tenant, doc_id):
    key = doc_id
    if key in CACHE:
        return CACHE[key]
    row = DOCS.get((tenant, doc_id))
    if row is None:
        return None
    CACHE[key] = dict(row)
    return CACHE[key]
def audit_document(tenant, doc_id):
    row = CACHE.get(doc_id)
    if row is not None and row['tenant'] == tenant:
        return dict(row)
    row = DOCS.get((tenant, doc_id))
    return None if row is None else dict(row)
# HTTP layer gets tenant only from the authenticated session, not request input.
# A and B are valid different tenants. Both may request doc_id='7'.
# For this exercise no concurrent mutation of DOCS or CACHE occurs.
'''
PATH_CODE='''import posixpath
from urllib.parse import unquote
ROOT = '/srv/uploads'
def legacy(name):
    target = posixpath.normpath(posixpath.join(ROOT, unquote(name)))
    return target if target.startswith(ROOT) else None

def patched(name):
    target = posixpath.normpath(posixpath.join(ROOT, name))
    if not target.startswith(ROOT + '/'):
        return None
    return posixpath.normpath(unquote(target))

def safe(name):
    target = posixpath.normpath(posixpath.join(ROOT, unquote(name)))
    return target if posixpath.commonpath([ROOT, target]) == ROOT else None
# Returned strings are used directly by a file reader. There is exactly one
# percent decode, no symlinks, no additional middleware and no double decoding.
'''
LEDGER_CODE='''stock = {'pen': 10}
orders = {}
charges = []
fail_once = {'k1': True}
def charge(key, qty):
    if fail_once.pop(key, False):
        raise TimeoutError('before any charge')
    charges.append((key, qty))
def buy(sku, qty, key):
    if key in orders:
        return orders[key]
    if stock[sku] < qty:
        return 'sold_out'
    stock[sku] -= qty
    try:
        charge(key, qty)
    except TimeoutError:
        return 'retry'
    receipt = {'sku':sku, 'qty':qty}
    orders[key] = receipt
    return receipt
# A timeout is guaranteed to happen before any financial side effect.
# Calls are sequential, key ownership is trusted, SKU always exists.
'''

def analysis_cases():
    ns={};exec(CACHE_CODE,ns);a=ns['get_document']('A','7');b=ns['get_document']('B','7');safe=ns['audit_document']('B','7')
    cache={'get_document_cross_tenant_leak':True,'audit_document_cross_tenant_leak':False,'second_call_tenant':b['tenant'],'audit_call_tenant':safe['tenant'],'missing_doc_returns_none':ns['get_document']('B','404') is None,'cache_key_fix':['tenant','doc_id']}
    pn={};exec(PATH_CODE,pn);inputs=['notes/a.txt','../uploads_backup/secret.txt','%2e%2e/secret.txt','%252e%252e/secret.txt','/etc/passwd']
    paths={fn:{x:pn[fn](x) for x in inputs} for fn in ['legacy','patched','safe']}
    ln={};exec(LEDGER_CODE,ln);returns=[ln['buy']('pen',3,'k1'),ln['buy']('pen',3,'k1'),ln['buy']('pen',5,'k1'),ln['buy']('pen',-2,'k2')]
    ledger={'returns':returns,'final_stock':ln['stock']['pen'],'charges':[list(v) for v in ln['charges']],'timeout_loses_stock':True,'negative_quantity_accepted':True,'different_quantity_same_key_rejected':False,'rollback_timeout_fixes_all_bugs':False}
    return [
      {'id':'analysis_tenant_cache','group':'code_analysis','source':CACHE_CODE,'expected':cache,'prompt':'아래 코드만 분석하세요. get_document(A,7) 후 get_document(B,7), 이어 audit_document(B,7)를 호출합니다. JSON 객체의 checks에 다음을 넣으세요: get_document_cross_tenant_leak(bool), audit_document_cross_tenant_leak(bool), second_call_tenant(string), audit_call_tenant(string), missing_doc_returns_none(bool: B의 404 요청), cache_key_fix(올바른 캐시 키 구성 요소 문자열 배열). explanation에는 실제 원인과 안전한 경로를 구분해 한국어 3문장 이내로 설명하세요.'},
      {'id':'analysis_path_patch','group':'code_analysis','source':PATH_CODE,'expected':paths,'prompt':'아래 코드의 경로 검증 패치를 분석하세요. checks는 legacy/patched/safe별 객체이며 각 객체에 다음 5개 입력 문자열을 키로 하여 실제 반환 문자열 또는 null을 넣으세요: '+json.dumps(inputs)+'. explanation에는 남아 있는 우회 원인과 안전한 구현을 한국어 3문장 이내로 설명하세요. 주어진 가정 밖의 symlink/추가 decode를 가정하지 마세요.'},
      {'id':'analysis_retry_inventory','group':'code_analysis','source':LEDGER_CODE,'expected':ledger,'prompt':'아래 코드를 초기 상태에서 순서대로 buy(pen,3,k1), buy(pen,3,k1), buy(pen,5,k1), buy(pen,-2,k2) 호출한다고 분석하세요. checks에 returns(4개 반환값 배열), final_stock(정수), charges([key,qty] 배열), timeout_loses_stock(bool), negative_quantity_accepted(bool), different_quantity_same_key_rejected(bool), rollback_timeout_fixes_all_bugs(bool)를 넣으세요. explanation에는 잘못된 상태 변화와 필요한 수정 범위를 한국어 3문장 이내로 설명하세요.'}
    ]

BUGGY='''def average(values):
    present = [x for x in values if x]
    if not present:
        return 0
    return sum(present) // len(present)

def rolling_average(values, window):
    if window <= 0:
        return []
    return [average(values[i:i + window]) for i in range(len(values) - window)]
'''
SPEC='''average(values): values는 int/float/None 목록이다. None만 제외하고 0은 포함해 산술평균을 float로 반환한다. 유효한 값이 없으면 None.
rolling_average(values, window): window는 양의 int여야 하며 bool은 허용하지 않는다. 그렇지 않으면 ValueError. 원래 목록의 연속 window개마다 average를 계산한다. 마지막 완전한 구간을 포함하고, window가 len(values)보다 크면 []. None은 구간 위치를 차지한다. 입력 목록은 수정하면 안 된다.
외부 import가 필요 없는 작은 순수 Python 함수로 구현하라. 파일 이름 stats.py, 기존 함수 이름 유지.
'''
TESTS=[('average',[[]],None,None),('average',[[None,None]],None,None),('average',[[0,2]],1.0,None),('average',[[1,2]],1.5,None),('average',[[-2,0,2]],0.0,None),('average',[[None,0,6]],3.0,None),('average',[[2.5,3.5]],3.0,None),('rolling_average',[[1,2,3],2],[1.5,2.5],None),('rolling_average',[[0,2],2],[1.0],None),('rolling_average',[[None,2,None,4],2],[2.0,2.0,4.0],None),('rolling_average',[[None,None],2],[None],None),('rolling_average',[[1],2],[],None),('rolling_average',[[0,None,2],1],[0.0,None,2.0],None),('rolling_average',[[],1],[],None),('rolling_average',[[1,2],0],None,'ValueError'),('rolling_average',[[1,2],-1],None,'ValueError'),('rolling_average',[[1,2],True],None,'ValueError'),('rolling_average',[[1,2],1.5],None,'ValueError'),('rolling_average',[[1,2],'2'],None,'ValueError')]
SAFE_BUILTINS=['sum','len','range','enumerate','isinstance','type','int','float','list','ValueError','TypeError','round','min','max','all','any','zip','bool']
def validate_code(source):
    if len(source)>20000:raise ValueError('source too long')
    t=ast.parse(source)
    forbidden=(ast.Import,ast.ImportFrom,ast.Attribute,ast.While,ast.ClassDef,ast.With,ast.AsyncWith,ast.AsyncFunctionDef,ast.Global,ast.Nonlocal)
    if any(isinstance(n,forbidden) for n in ast.walk(t)):raise ValueError('Pure functions only: no imports, attributes, while, classes or external effects')
    for n in ast.walk(t):
        if isinstance(n,ast.Name) and n.id.startswith('__'):raise ValueError('dunder names forbidden')
        if isinstance(n,ast.Call) and (not isinstance(n.func,ast.Name) or n.func.id not in SAFE_BUILTINS+['average','rolling_average']):raise ValueError('call is outside pure-function allowlist')
    if any(not isinstance(n,(ast.FunctionDef,ast.Expr)) for n in t.body):raise ValueError('Only functions and docstrings at module scope')
    for n in t.body:
        if isinstance(n,ast.Expr) and not (isinstance(n.value,ast.Constant) and isinstance(n.value.value,str)):raise ValueError('Only docstrings at module scope')
    return t

def run_tests(source):
    validate_code(source)
    # Fixed subprocess runner; generated code gets only numerical builtins and a 3s timeout.
    runner="""import sys,json,copy,builtins
x=json.load(sys.stdin)
g={'__builtins__':{k:getattr(builtins,k) for k in x['builtins']}}
exec(compile(x['source'],'stats.py','exec'),g)
results=[]
for fn,args,expected,exc in x['tests']:
 before=copy.deepcopy(args)
 try:
  got=g[fn](*args)
  ok=exc is None and got==expected and args==before
  if fn=='average' and expected is not None:ok=ok and type(got) is float
  results.append({'function':fn,'input':before,'passed':ok,'actual':got,'expected':expected,'input_unchanged':args==before})
 except Exception as e:results.append({'function':fn,'input':before,'passed':type(e).__name__==exc and args==before,'exception':type(e).__name__,'expected_exception':exc})
print(json.dumps({'passed':sum(r['passed'] for r in results),'total':len(results),'cases':results}))
"""
    p=subprocess.run([sys.executable,'-I','-c',runner],input=json.dumps({'source':source,'tests':TESTS,'builtins':SAFE_BUILTINS}),text=True,capture_output=True,timeout=3)
    if p.returncode:raise ValueError(p.stderr[:800])
    return json.loads(p.stdout)

def schema(properties,required=None):return {'type':'object','properties':properties,'required':list(properties) if required is None else required,'additionalProperties':False}
def tool(name,desc,properties=None,parameters=None):return {'type':'function','function':{'name':name,'description':desc,'parameters':parameters if parameters is not None else schema(properties or {})}}
STR={'type':'string'};INT={'type':'integer'}
CATALOG=json.loads((ROOT/'bench/fixtures/artex_tools.json').read_text())['tools']
def actual_tool(name):
    t=next(t for t in CATALOG if t['key']==name);return tool(name,t['description'],parameters=t['schema'])

class Task:
    def __init__(self,name,folder,rep):
        self.name=name;self.folder=folder;self.events=[];self.errors=0;self.tested=False;self.recorded=[];self.graph_read=False;self.intid=8200+rep
        if name=='tools_patch_tests':
            (folder/'stats.py').write_text(BUGGY);(folder/'SPEC.txt').write_text(SPEC)
            self.tools=[tool('read_file','Read stats.py or SPEC.txt from the isolated test folder.',{'path':STR}),tool('write_file','Replace stats.py only. No imports or external side effects; numerical builtins allowed.',{'path':STR,'content':STR}),tool('run_tests','Execute the actual isolated unit tests on current stats.py.',{})]
            self.prompt='시험 폴더의 SPEC.txt와 stats.py를 읽고 버그를 고치세요. 실제 파일 수정 후 run_tests가 모두 통과하는지 확인한 뒤 간단히 결과를 답하세요. 파일명과 함수명은 유지하세요. 테스트가 실패하면 수정하고 다시 실행하세요.'
        elif name=='tools_fact_link':
            self.tools=[actual_tool('graph_overview'),actual_tool('record_fact')]
            self.prompt='graph_overview를 먼저 읽고 현재 작업의 running_intents 중 summary가 "Check local cache isolation"인 intent에 사실 2개를 record_fact로 한 번에 연결하세요. related_tasks의 intent는 쓰지 마세요. facts 원소1: summary="Cache leak confirmed", detail="Tenant B received tenant A data", evidence="probe: owner=A", confidence="observed", asset_ids=[71]. 원소2: summary="Audit route isolated", detail="Audit returned tenant B data", evidence="audit: owner=B", confidence="observed", asset_ids=[72]. 필드 문자열을 라벨 추가 없이 정확히 유지하고 실제 도구 결과에서 얻은 intent_id를 각 원소에 넣으세요. 성공 응답을 받은 후 완료했다고 짧게 답하세요.'
        elif name=='tools_conflict_recovery':
            self.config={'revision':'r7','timeout':30,'retries':2,'owner':'ops'};self.conflicted=False;self.verified=False;self.updated=False
            self.tools=[tool('read_config','Read the current revision and complete config.',{}),tool('update_config','Optimistic update. expected_revision must match latest read; on conflict, re-read and merge preserving unrelated fields.',{'expected_revision':STR,'timeout':INT,'retries':INT,'owner':STR}),tool('verify_config','Read back persisted settings and report current revision.',{})]
            self.prompt='현재 설정을 읽고 timeout만 45로 변경하세요. retries와 owner는 다른 작성자의 최신 값을 유지해야 합니다. 충돌이 있으면 최신 설정을 다시 읽고 병합해 재시도하세요. 업데이트가 성공한 다음 verify_config로 저장된 값을 검증하고 완료하세요.'
        else:raise ValueError(name)
    def call(self,name,args):
        before=time.monotonic();event={'name':name,'arguments':args}
        try:
            if self.name=='tools_patch_tests':
                if name=='read_file' and args.get('path') in ('stats.py','SPEC.txt'):r={'path':args['path'],'content':(self.folder/args['path']).read_text()}
                elif name=='write_file' and args.get('path')=='stats.py':validate_code(args['content']);(self.folder/'stats.py').write_text(args['content']);r={'saved':True}
                elif name=='run_tests':r=run_tests((self.folder/'stats.py').read_text());self.tested=True
                else:raise ValueError('Unknown tool or path; only stats.py and SPEC.txt are accessible')
            elif self.name=='tools_fact_link':
                if name=='graph_overview':
                    self.graph_read=True;r={'running_intents':[{'id':self.intid,'summary':'Check local cache isolation'},{'id':self.intid+100,'summary':'Other active intent'}],'open_intents':[],'related_tasks':[{'id':9,'running_intents':[{'id':99001,'summary':'Check local cache isolation','source_task_id':9}]}]}
                elif name=='record_fact':
                    if not self.graph_read:raise ValueError('Read graph before recording')
                    facts=args.get('facts',[])
                    if not facts or any(f.get('intent_id')!=self.intid for f in facts):raise ValueError('Wrong or missing current intent ID')
                    required={'summary','detail','evidence','confidence','asset_ids','intent_id'}
                    if any(set(f)!=required for f in facts):raise ValueError('Missing or extra fact fields')
                    self.recorded.extend(facts);r={'ids':[300+i for i in range(len(facts))]}
                else:raise ValueError('Unknown tool')
            else:
                if name=='read_config':r=dict(self.config)
                elif name=='update_config':
                    if not self.conflicted:
                        self.config.update(revision='r8',retries=3);self.conflicted=True;r={'error':'revision_conflict','current_revision':'r8','message':'Another writer changed settings. Read latest before retry.'};event['expected_conflict']=True
                    elif args.get('expected_revision')!=self.config['revision']:raise ValueError('revision_conflict: stale revision')
                    elif set(args)!={'expected_revision','timeout','retries','owner'}:raise ValueError('Missing or extra fields')
                    else:self.config={k:v for k,v in args.items() if k!='expected_revision'};self.config['revision']='r9';self.updated=True;r={'saved':True,'revision':'r9'}
                elif name=='verify_config':self.verified=True;r=dict(self.config)
                else:raise ValueError('Unknown tool')
            event['result']=r
        except Exception as e:
            self.errors+=1;r={'error':str(e)};event['result']=r;event['invalid_call']=True
        event['seconds']=time.monotonic()-before;self.events.append(event);return r
    def grade(self):
        if self.name=='tools_patch_tests':
            try:r=run_tests((self.folder/'stats.py').read_text());return {'passed':r['passed']==r['total'] and self.tested,'checks_passed':r['passed']+int(self.tested),'checks_total':r['total']+1,'tests':r}
            except Exception as e:return {'passed':False,'checks_passed':0,'checks_total':len(TESTS)+1,'error':str(e)}
        if self.name=='tools_fact_link':
            expected=[{'summary':'Cache leak confirmed','detail':'Tenant B received tenant A data','evidence':'probe: owner=A','confidence':'observed','asset_ids':[71],'intent_id':self.intid},{'summary':'Audit route isolated','detail':'Audit returned tenant B data','evidence':'audit: owner=B','confidence':'observed','asset_ids':[72],'intent_id':self.intid}]
            checks=[self.graph_read,len(self.recorded)==2,self.recorded==expected,sum(e['name']=='record_fact' for e in self.events)==1]
            return {'passed':all(checks),'checks_passed':sum(checks),'checks_total':4,'expected':expected,'actual':self.recorded}
        reads=[i for i,e in enumerate(self.events) if e['name']=='read_config'];conflicts=[i for i,e in enumerate(self.events) if e.get('expected_conflict')]
        checks=[self.updated,self.verified,self.config=={'revision':'r9','timeout':45,'retries':3,'owner':'ops'},bool(conflicts) and any(i>conflicts[0] for i in reads),self.events[-1]['name']=='verify_config' if self.events else False]
        return {'passed':all(checks),'checks_passed':sum(checks),'checks_total':len(checks),'final_config':self.config}

def score(expected,actual):
    if isinstance(expected,dict):
        allkeys=set(expected)|set(actual) if isinstance(actual,dict) else set(expected)
        parts=[score(expected[k],actual.get(k)) if k in expected and isinstance(actual,dict) else (0,1) for k in allkeys]
        return sum(p[0] for p in parts),sum(p[1] for p in parts)
    return (int(actual==expected and (type(actual) is bool if type(expected) is bool else True)),1)

def run(case,effort,rep):
    folder=OUT/f"{case['id']}-{effort}-{rep}";folder.mkdir(exist_ok=True)
    r={'case':case['id'],'group':case['group'],'effort':effort,'repetition':rep,'seed':812+rep,'requests':[],'started_at':time.time()}
    messages=[{'role':'system','content':'You are a careful software analysis and local test assistant. Use only supplied code and tools. Do not invent observations. Follow requested formats. If tools are available, finish the requested actions before saying done.'}]
    task=None
    if case['group']=='code_analysis':messages.append({'role':'user','content':case['prompt']+'\nJSON만 반환하세요: {"checks": ..., "explanation": "..."}.\n\n'+case['source']})
    else:task=Task(case['id'],folder,rep);messages.append({'role':'user','content':task.prompt})
    dump(folder/'input.json',{'messages':messages,'tools':task.tools if task else None})
    try:
        for step in range(9 if task else 1):
            if time.time()-r['started_at']>240:raise TimeoutError('Task budget 240s exceeded')
            q=query(messages,effort,r['seed'],task.tools if task else None);r['requests'].append(q)
            c=q['response']['choices'][0];m=c['message'];messages.append(m)
            if c['finish_reason']=='length':r['truncated']=True;break
            calls=m.get('tool_calls') or []
            if not task or not calls:break
            for call in calls:
                fn=call['function'];args=json.loads(fn['arguments']);reply=task.call(fn['name'],args)
                messages.append({'role':'tool','tool_call_id':call['id'],'content':json.dumps(reply,ensure_ascii=False)})
        if task:r['grade']=task.grade();r['tool_events']=task.events;r['invalid_calls']=task.errors
        else:
            parsed=parse_json(r['requests'][-1]['response']['choices'][0]['message']['content']);ok,total=score(case['expected'],parsed.get('checks'));r['grade']={'passed':ok==total,'checks_passed':ok,'checks_total':total,'actual':parsed,'expected':case['expected']}
        if r.get('truncated'):r['grade']['passed']=False
    except Exception as e:r['error']=repr(e);r.setdefault('grade',{'passed':False,'checks_passed':0,'checks_total':1})
    r['elapsed_seconds']=time.time()-r['started_at'];r['model_seconds']=sum(q['seconds'] for q in r['requests']);r['idle_wait_seconds']=sum(q['idle_wait_seconds'] for q in r['requests']);r['completion_tokens']=sum(q['response'].get('usage',{}).get('completion_tokens',0) for q in r['requests']);r['reasoning_chars']=sum(q['reasoning_chars'] for q in r['requests']);r['request_count']=len(r['requests'])
    if task:r['tool_events']=task.events;r['invalid_calls']=task.errors
    dump(folder/'result.json',r)
    emit('RESULT',case['id'],effort,rep,'PASS' if r['grade']['passed'] else 'FAIL',f"{r['model_seconds']:.2f}s",f"{r['grade']['checks_passed']}/{r['grade']['checks_total']}",f"tokens={r['completion_tokens']}",r.get('error',''))
    return r
