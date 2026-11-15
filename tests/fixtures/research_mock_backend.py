"""Interface test double only: never calls a model or moves a robot."""
import asyncio,time
from evaluation.contracts import REQUIRED_CAPABILITIES

RESEARCH_CAPABILITIES=REQUIRED_CAPABILITIES
EXECUTION_KIND='mock'


async def arun_task(task,*,policy,snapshot_id,run_id,limits,event_sink,artifact_dir,session_id):
    event_sink({'event':'model_request_started','request_id':'mock-1'})
    if task=='block':time.sleep(5.)
    else:await asyncio.sleep(.01)
    event_sink({'event':'model_request_completed','request_id':'mock-1','usage':{'prompt_tokens':10,'completion_tokens':2}})
    return {'status':'completed','requested_finish':True,'confirmation_image_id':'mock-image',
            'stop_observation_id':1,'termination_reason':'mock_completed'}
