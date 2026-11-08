"""Whitelist-enforced local VLM requests with retained usage and identity evidence."""
import base64,json,os,re
from urllib.parse import urlsplit
import requests

SYSTEM='''You control an indoor mobile robot. Follow the user's navigation goal.
You receive the current RGB image, robot pose, opaque geometric observation points,
and only the prior semantic memory allowed by the configured policy. Do not invent
object IDs or coordinates. Object positions are not safe robot stopping positions.
Respond with ONE JSON object and no explanation, using one of:
{"action":"navigate","object_id":"an ID present in supplied memory"}
{"action":"explore","waypoint_id":"an ID present in observation_points"}
{"action":"approach","bbox":[x0,y0,x1,y1]}
{"action":"look","degrees":90}
{"action":"retrieve_more"}
{"action":"stop"}
bbox coordinates are integers normalized to 0..1000 (not pixels or 0..1):
for example [250,200,600,800] covers x=25%-60%, y=20%-80% of the image.
They must bound a target visibly present in
the CURRENT image. approach uses measured depth and is available under every policy.
look may use -90, 90 or 180 degrees. retrieve_more is only valid for selective
memory when has_more is true. Exploration points contain no semantic object labels.
When a remembered target is relevant, navigate to its object_id; after arrival,
inspect the new image. Stop only when you believe the requested target is visible
and you are close to it. If memory is insufficient, explore unvisited observation
points or look to search. If a navigation/grounding action fails, choose another
valid action instead of repeating a rejected ID. Never claim evaluation results.'''


class ModelClient:
    def __init__(self,profile,allowlist):
        self.profile=dict(profile);self.session=requests.Session();self.session.trust_env=False
        if profile['base_model_id'] not in allowlist['allowed_base_models']:raise ValueError('model_not_allowed')
        endpoint=(os.environ.get(profile.get('endpoint_env','')) or profile['endpoint']).rstrip('/')
        parsed=urlsplit(endpoint)
        local=parsed.scheme=='http' and parsed.hostname in ('127.0.0.1','localhost') and parsed.path=='/v1'
        remote=endpoint in profile.get('allowed_remote_endpoints',[])
        if parsed.username or parsed.password or parsed.query or parsed.fragment or not (local or remote):
            raise ValueError('trusted_endpoint_required')
        key=os.environ.get(profile.get('api_key_env',''),'')
        if not local and not key:raise ValueError('remote_api_key_required')
        if not local:self.session.headers['Authorization']='Bearer '+key
        self.profile['endpoint']=endpoint
        self.identity=None

    def verify(self):
        response=self.session.get(self.profile['endpoint']+'/models',timeout=10);response.raise_for_status()
        record=next((m for m in response.json()['data'] if m['id']==self.profile['served_model_id']),None)
        if record is None:raise ValueError('served_model_missing')
        marker=self.profile['identity_marker'].casefold()
        if marker not in (str(record.get('root',''))+' '+record['id']).casefold():raise ValueError('model_identity_mismatch')
        self.identity=record;return record

    def decide(self,context,jpeg,history,timeout):
        messages=[{'role':'system','content':SYSTEM}]
        for row in history[-4:]:
            messages.append({'role':'assistant','content':json.dumps(row['action'])})
            messages.append({'role':'user','content':json.dumps(row['outcome'],ensure_ascii=False)})
        messages.append({'role':'user','content':[
            {'type':'text','text':json.dumps(context,ensure_ascii=False,separators=(',',':'))},
            {'type':'image_url','image_url':{'url':'data:image/jpeg;base64,'+base64.b64encode(jpeg).decode()}}]})
        payload={'model':self.profile['served_model_id'],'messages':messages,'temperature':0.,
                 'max_tokens':self.profile['max_output_tokens'],'response_format':{'type':'json_object'},
                 'chat_template_kwargs':{'enable_thinking':False}}
        response=self.session.post(self.profile['endpoint']+'/chat/completions',json=payload,timeout=max(.1,timeout))
        response.raise_for_status();body=response.json()
        content=body['choices'][0]['message'].get('content') or ''
        stripped=re.sub(r'^```(?:json)?\s*|\s*```$','',content.strip())
        try:decision=json.loads(stripped)
        except json.JSONDecodeError as exc:raise ValueError('invalid_model_json:'+content[:180]) from exc
        if not isinstance(decision,dict):raise ValueError('model_action_must_be_object')
        return decision,body
