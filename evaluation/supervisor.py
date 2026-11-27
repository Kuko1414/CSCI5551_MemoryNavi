"""Process-level watchdog around the cooperative agent runner."""
import importlib,importlib.util,json,os,signal,subprocess,sys,time
from pathlib import Path
from .contracts import RunLimits,check_backend
from .runner import BudgetMeter,BudgetExceeded,ContractError,union_duration,CLEANUP_GRACE_SECONDS,copy_terminal_measurements


def finalize_interrupted_cost(result, folder, ended):
    """Use the worker clock and completed execution intervals up to the parent's stop decision."""
    clock=folder/'clock.json'
    if not clock.exists():
        result.update(execution_started=False)
        return
    wall=max(0.,ended-json.loads(clock.read_text())['start_monotonic'])
    starts={};execution=[];requests=0
    events=folder/'events.jsonl'
    if events.exists():
        with events.open() as stream:
            for line in stream:
                if not line.endswith('\n'):break
                event=json.loads(line);stamp=event['monotonic_time']
                if stamp>ended:break
                if event['event']=='model_request_started':requests+=1
                if event['event']=='phase_start' and event['phase'] in ('motion','settling'):
                    starts[event['operation_id']]=stamp
                if event['event']=='phase_end' and event['operation_id'] in starts:
                    start=starts.pop(event['operation_id'])
                    execution.append((start,start+min(event.get('execution_seconds',0.),stamp-start)))
    result.update(execution_started=True,wall_seconds=wall,
                  online_seconds=max(0.,wall-union_duration(execution)),model_requests=requests)


def load_backend(name):
    path=Path(name)
    if path.suffix=='.py':
        spec=importlib.util.spec_from_file_location('configured_research_backend',path.resolve())
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
    return importlib.import_module(name)


def supervise(backend,instruction,context,limits,output,stop_callback,mode='research'):
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    capabilities=check_backend(load_backend(backend))
    expected='mock' if mode=='mock' else 'real'
    if not capabilities['ready'] or capabilities['execution_kind']!=expected:
        result={**context,'mode':mode,'status':'not_started','termination_reason':'agent_contract_not_ready',
                'capabilities':capabilities,'execution_started':False}
        (output/'result.json').write_text(json.dumps(result,indent=2)+'\n');return result
    control={'backend':str(Path(backend).resolve()) if backend.endswith('.py') else backend,
             'instruction':instruction,'context':context,'limits':limits.to_dict(),'mode':mode,'output':str((output/'agent').resolve())}
    control_path=output/'control.json';control_path.write_text(json.dumps(control,ensure_ascii=False,indent=2)+'\n')
    command=[sys.executable,'-m','evaluation.run_native','worker','--control',str(control_path.resolve())]
    log=(output/'worker.log').open('w');process=subprocess.Popen(command,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
    began=time.monotonic();cursor=None;meter=None;virtual_time=[began];result=None
    try:
        while result is None:
            result_path=output/'agent/result.json'
            if result_path.exists():result=json.loads(result_path.read_text());break
            terminal_path=output/'agent/terminal.json'
            if terminal_path.exists():
                terminal=json.loads(terminal_path.read_text())
                if process.poll() is not None or time.monotonic()-terminal['terminal_monotonic']>=CLEANUP_GRACE_SECONDS:
                    result=terminal['result']
                    result['agent_cleanup_error']='worker_exited' if process.poll() is not None else 'cleanup_timeout'
                    break
                time.sleep(.03)
                continue
            if process.poll() is not None:
                result={**context,'mode':mode,'status':'failed','termination_reason':'worker_exited_without_result','execution_started':True};break
            clock=output/'agent/clock.json';events=output/'agent/events.jsonl'
            if meter is None and clock.exists():
                virtual_time[0]=json.loads(clock.read_text())['start_monotonic'];meter=BudgetMeter(limits,clock=lambda:virtual_time[0])
            if meter is not None and events.exists():
                if cursor is None:cursor=events.open()
                while True:
                    pos=cursor.tell();line=cursor.readline()
                    if not line:break
                    if not line.endswith('\n'):cursor.seek(pos);break
                    event=json.loads(line);virtual_time[0]=event['monotonic_time'];meter.event(event)
                if terminal_path.exists():continue
                virtual_time[0]=time.monotonic();meter.check()
            if meter is None and time.monotonic()-began>limits.wall_seconds:raise BudgetExceeded('supervisor_wall_time_limit')
            time.sleep(.03)
    except (BudgetExceeded,ContractError) as exc:
        result={**context,'mode':mode,'status':'budget_exhausted' if isinstance(exc,BudgetExceeded) else 'failed',
                'termination_reason':str(exc),'requested_finish':False,'execution_started':True}
    except KeyboardInterrupt:
        result={**context,'mode':mode,'status':'cancelled','termination_reason':'operator_interrupt','requested_finish':False,'execution_started':True}
    except Exception as exc:
        result={**context,'mode':mode,'status':'failed','termination_reason':'supervisor_error:'+type(exc).__name__+':'+str(exc),
                'requested_finish':False,'execution_started':True}
    finally:
        ended=time.monotonic()
        if process.poll() is None:
            os.killpg(process.pid,signal.SIGTERM)
            try:process.wait(timeout=3.)
            except subprocess.TimeoutExpired:os.killpg(process.pid,signal.SIGKILL);process.wait(timeout=3.)
        log.close()
        if cursor is not None:cursor.close()
        try:cleanup=stop_callback()
        except Exception as exc:cleanup={'status':'error','reason':str(exc)}
    if 'online_seconds' not in result and result.get('execution_started') is not False:
        # A watchdog decision may race the worker's last atomic terminal write.
        terminal_path=output/'agent/terminal.json'
        if terminal_path.is_file():
            copy_terminal_measurements(result,json.loads(terminal_path.read_text())['result'])
        else:
            finalize_interrupted_cost(result,output/'agent',ended)
    result['cleanup_stop']=cleanup
    (output/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');return result
