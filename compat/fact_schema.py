"""Model-bound record_fact schema. Never change generated arguments or records.

IDs are grounded in caller context, not in the model's prior generated arguments.
This is a decoding guard, not authorization: ARTEX still validates task ownership.
"""
import copy
import json
import re

FIELDS = ('summary', 'detail', 'evidence', 'confidence', 'asset_ids')
ASSIGNMENT = re.compile(
    r'【Your assigned intent \(the only task for this run: do only this, produce only facts, '
    r'and stop when finished\)】:[\s\S]*?\nIntent ID: ([1-9][0-9]*) '
    r'\(pass it when writing back with record_fact / report_finding\)')
EXPLICIT_ID = re.compile(r'"intent_id"\s*:\s*(?:"([1-9][0-9]*)"|([1-9][0-9]*))(?=\s*[,}\]])')

def positive_id(value):
    if type(value) is int and value > 0:
        return value
    if isinstance(value, str) and re.fullmatch(r'[1-9][0-9]*', value):
        return int(value)
    return None

def text_content(value):
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return '\n'.join(text_content(v) for v in value)
    if isinstance(value, dict) and value.get('type') in ('text', 'input_text', 'output_text', 'inputText'):
        return value.get('text', '')
    return ''

def intent_context(payload):
    """Return IDs explicitly supplied by the caller or successful intent tools.

    The worker's code-generated assigned-intent instruction takes precedence over
    historical graph IDs. Ordinary assistant text and arguments never grant IDs.
    Only the latest user message supplies explicit JSON intent_id values.
    """
    instructions = [text_content(payload.get('instructions'))]
    messages = payload.get('input', payload.get('messages', []))
    if isinstance(messages, str):
        messages = [{'role': 'user', 'content': messages}]
    if not isinstance(messages, list):
        messages = []
    for m in messages:
        if isinstance(m, dict) and m.get('role') in ('system', 'developer'):
            instructions.append(text_content(m.get('content')))
    assigned = {int(v) for text in instructions for v in ASSIGNMENT.findall(text)}
    if assigned:
        return sorted(assigned), 'assigned_intent'

    supplied = set()
    users = [m for m in messages if isinstance(m, dict) and m.get('role') == 'user']
    if users:
        for a, b in EXPLICIT_ID.findall(text_content(users[-1].get('content'))):
            supplied.add(int(a or b))
    calls = {}
    for m in messages:
        if not isinstance(m, dict):
            continue
        if m.get('type') == 'function_call':
            calls[m.get('call_id')] = m.get('name', '').split('.')[-1]
        for c in (m.get('tool_calls') or []):
            if isinstance(c, dict):
                calls[c.get('id')] = c.get('function', {}).get('name', '').split('.')[-1]
    for m in messages:
        if not isinstance(m, dict):
            continue
        if m.get('type') == 'function_call_output':
            name, output = calls.get(m.get('call_id')), text_content(m.get('output'))
        elif m.get('role') == 'tool':
            name, output = calls.get(m.get('tool_call_id')), text_content(m.get('content'))
        else:
            continue
        if name == 'add_intent':
            match = re.fullmatch(r'\s*intent created:\s*([1-9][0-9]*)\s*', output)
            if match:
                supplied.add(int(match.group(1)))
            try:
                data = json.loads(output)
                if isinstance(data, dict):
                    for index, value in enumerate(data.get('ids', [])):
                        ident = positive_id(value)
                        if ident and str(index) not in (data.get('errors') or {}):
                            supplied.add(ident)
            except (ValueError, TypeError):
                pass
        elif name in ('graph_overview', 'node_detail'):
            try:
                data = json.loads(output)
            except (ValueError, TypeError):
                continue
            if not isinstance(data, dict):
                continue
            candidates = []
            if name == 'node_detail':
                candidates = [data] if data.get('kind') == 'intent' else []
            else:
                # Only this task's top-level intent lists. related_tasks and
                # nested payload text are not sources of writable intent IDs.
                for key in ('open_intents','running_intents','recent_done_intents'):
                    value = data.get(key)
                    if isinstance(value,list):
                        candidates.extend(value)
            for node in candidates:
                if isinstance(node,dict) and not node.get('inherited') and not node.get('source_task_id'):
                    ident = positive_id(node.get('id'))
                    if ident:
                        supplied.add(ident)
    return sorted(supplied), 'caller_or_tool' if supplied else 'none'

def constrain_record_fact(fn, ids):
    """Canonicalize only recognized ARTEX schemas to its supported batch form."""
    schema = fn.get('parameters')
    if not isinstance(schema, dict):
        return False
    props = schema.get('properties', {})
    if not isinstance(props, dict) or not all(k in props for k in (*FIELDS, 'facts')):
        return False
    array = props['facts']
    if not isinstance(array, dict) or array.get('type') != 'array':
        return False
    items = array.get('items', {})
    if not isinstance(items, dict) or any(k in items for k in ('$ref','allOf','anyOf','oneOf')):
        return False
    fields = {k:copy.deepcopy(props[k]) for k in FIELDS}
    fields['confidence']['enum'] = ['observed', 'inferred']
    required = list(FIELDS)
    if ids:
        fields['intent_id'] = {'type':'integer', 'enum':ids,
            'description':'Use the actual intent ID supplied in this conversation. Never invent an ID.'}
        required.append('intent_id')
    fn['parameters'] = {'type':'object', 'properties':{
        'facts':{'type':'array', 'minItems':1, 'items':{
            'type':'object','properties':fields,'required':required,'additionalProperties':False}}},
        'required':['facts'], 'additionalProperties':False}
    fn['description'] = (fn.get('description','') + '\nLocalLLM serialization: use the facts array even for one fact. '
        'Include summary, detail, evidence, confidence and asset_ids in every item. '
        'Use [] when there are no related assets. Do not invent evidence. '
        + ('Every item must carry its actual intent_id from the allowed IDs. If a top-level default intent_id was requested, carry that same ID into its items.'
           if ids else 'No intent ID has been supplied in this context: omit intent_id.'))
    return True
