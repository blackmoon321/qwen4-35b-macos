import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "compat"))
import copy
import json
from pathlib import Path
import unittest
from fact_schema import intent_context, FIELDS
from proxy import repair_payload

ROOT = Path(__file__).resolve().parents[1]
def real_tool():
    return json.loads((ROOT/'tests/fixtures/record_fact.json').read_text())


def assignment(ident):
    return ('【Your assigned intent (the only task for this run: do only this, produce only facts, and stop when finished)】:\n'
            '{}\nIntent ID: '+str(ident)+' (pass it when writing back with record_fact / report_finding)')

class FactSchemaTests(unittest.TestCase):
    def schema(self, payload):
        payload['tools']=[real_tool()]
        before=copy.deepcopy(payload)
        result,names=repair_payload(payload)
        self.assertEqual(payload,before)
        self.assertEqual(names,['record_fact'])
        s=result['tools'][0]['parameters']
        self.assertEqual(s['required'],['facts'])
        self.assertEqual(set(s['properties']),{'facts'})
        return s['properties']['facts']['items']

    def test_no_id_and_all_fields_required(self):
        s=self.schema({'input':[{'role':'user','content':'Record the supplied synthetic observation.'}]})
        self.assertEqual(set(s['properties']),set(FIELDS))
        self.assertEqual(set(s['required']),set(FIELDS))
        self.assertFalse(s['additionalProperties'])

    def test_worker_assignment_overrides_user_id_and_history(self):
        p={'instructions':assignment(986),'input':[{'role':'user','content':'Use {"intent_id":999999}'}]}
        s=self.schema(p)
        self.assertEqual(s['properties']['intent_id']['enum'],[986])
        self.assertIn('intent_id',s['required'])

    def test_batch_and_top_level_default_ids(self):
        for content,expected in [('{"intent_id":986,"facts":[{}]}',[986]),
                                 ('{"facts":[{"intent_id":986},{"intent_id":"987"}]}',[986,987])]:
            s=self.schema({'input':[{'role':'user','content':content}]})
            self.assertEqual(s['properties']['intent_id']['enum'],expected)

    def test_assistant_generated_ids_do_not_authorize(self):
        s=self.schema({'input':[{'type':'function_call','name':'record_fact','call_id':'x','arguments':'{"intent_id":999}'},
                                {'role':'assistant','content':'Intent ID: 999 {"intent_id":999}'}]})
        self.assertNotIn('intent_id',s['properties'])

    def test_successful_creation_only(self):
        p={'input':[{'type':'function_call','name':'add_intent','call_id':'x','arguments':'{}'},
                    {'type':'function_call_output','call_id':'x','output':'{"ids":[986,0,987],"errors":{"1":"failed"}}'}]}
        s=self.schema(p)
        self.assertEqual(s['properties']['intent_id']['enum'],[986,987])
        p['input'][0]['name']='Bash'
        self.assertNotIn('intent_id',self.schema(p)['properties'])

    def test_chat_and_namespace(self):
        t=real_tool()
        p={'messages':[{'role':'system','content':assignment(986)}],
           'tools':[{'type':'namespace','name':'functions','tools':[{'type':'function','function':{k:v for k,v in t.items() if k!='type'}}]}]}
        r,n=repair_payload(p)
        s=r['tools'][0]['tools'][0]['function']['parameters']['properties']['facts']['items']
        self.assertEqual(s['properties']['intent_id']['enum'],[986])
        self.assertEqual(n,['record_fact'])

    def test_inherited_intent_not_authorized(self):
        p={'input':[{'type':'function_call','call_id':'x','name':'node_detail'},
                    {'type':'function_call_output','call_id':'x','output':json.dumps({'kind':'intent','id':987,'inherited':True})}]}
        self.assertEqual(intent_context(p)[0],[])
        p['input'][1]['output']=json.dumps({'kind':'intent','id':'986'})
        self.assertEqual(intent_context(p)[0],[986])

    def test_graph_only_current_task_intents(self):
        output={'open_intents':[{'id':986}], 'running_intents':[{'id':'987'}],
                'related_tasks':[{'open_intents':[{'id':999}]}],
                'recent_done_intents':[{'id':888,'inherited':True}]}
        p={'input':[{'type':'function_call','call_id':'x','name':'graph_overview'},
                    {'type':'function_call_output','call_id':'x','output':json.dumps(output)}]}
        self.assertEqual(intent_context(p)[0],[986,987])

    def test_new_request_does_not_reuse_ids(self):
        self.schema({'instructions':assignment(986)})
        self.assertNotIn('intent_id',self.schema({'input':'No intent exists in this request.'})['properties'])

    def test_already_explicit_artex_schema_still_constrained(self):
        t=real_tool()
        props=t['parameters']['properties']
        props['facts']['items']['properties']={k:copy.deepcopy(v) for k,v in props.items() if k!='facts'}
        result,names=repair_payload({'tools':[t]})
        item=result['tools'][0]['parameters']['properties']['facts']['items']
        self.assertEqual(set(item['required']),set(FIELDS))
        self.assertNotIn('intent_id',item['properties'])
        self.assertEqual(names,['record_fact'])

if __name__=='__main__': unittest.main()
