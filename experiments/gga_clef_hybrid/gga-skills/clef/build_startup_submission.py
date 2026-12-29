"""Repair startup on the frozen V4 functions candidate; preserve experiment source."""
import ast
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPERIMENT = ROOT.parent
FROZEN = EXPERIMENT / 'runs/repairs_v4/repeated_gpu/notebook.ipynb'

SETUP = '''# Background hybrid loading: never wait here for either GPU model.
from clef.startup import BackgroundHybrid, make_startup_agent

def report_hybrid_startup(status, error):
    record={'status':status,'elapsed_s':time.time()-NOTEBOOK_START_TIME,'error':error}
    Path('/kaggle/working/hybrid-startup.json').write_text(json.dumps(record,indent=2))
    print('HYBRID_STARTUP',json.dumps(record),flush=True)

def initialize_hybrid():
    clef_wheels=next(root.rglob('clef-wheels'))
    subprocess.run([sys.executable,'-m','pip','install','-q','--no-index','--find-links',str(clef_wheels),
                   'transformers==5.10.2','accelerate==1.16.0','huggingface_hub>=1.5,<2','safetensors'],check=True)
    # Only this worker polls/warmups Qwen; startup probes never touch MANAGER.
    while not MANAGER.ready():
        if time.time()-NOTEBOOK_START_TIME>50*60:
            raise TimeoutError('Qwen did not become ready within 50 minutes; fallback remains active')
        if FLASH_PROC is not None and FLASH_PROC.poll() is not None and MANAGER.relaunches>=2:
            raise RuntimeError('Model process repeatedly exited; inspect serve.log')
        time.sleep(2)
    from clef.decision_backend import load_clef, ClefDecision
    manifest=next(root.rglob('clef-cache-manifest.json'))
    assert json.loads(manifest.read_text())['revision']=='22b75507981345858dd152fbd9a6f8c0c4068b0a'
    loaded=load_clef(manifest.parent/'clef-model')
    image=io.BytesIO()
    Image.new('RGB',(384,384)).save(image,format='PNG')
    warmup=ClefDecision(loaded,'Warmup only: no game running. Choose wait.')
    try:
        for _ in range(2):
            warmup.infer([image.getvalue(),image.getvalue()])
    finally:
        warmup.close()
    from clef.competition_agent import make_agent_class
    return make_agent_class(globals(),loaded,FLASH_URL+'/v1',SERVED_MODEL_NAME)

report_hybrid_startup('loading',None)
HYBRID_STARTUP=BackgroundHybrid(initialize_hybrid,report_hybrid_startup)
CompetitionHybridAgent=make_startup_agent(globals(),HYBRID_STARTUP)
'''

SERVE = '''# Serve immediately, like the source notebook; model loading stays asynchronous.
from kaggle_evaluation.gga import gga_inference_server as official_server
from gga import protocol as official_protocol
import dataclasses
from concurrent.futures import wait as wait_futures
from types import SimpleNamespace

Path('/kaggle/working/agent.py').write_text('from __main__ import Agent\\n')
server=official_server.GGAInferenceServer()
server_elapsed=time.time()-NOTEBOOK_START_TIME
print('EARLY_SERVER_READY',server_elapsed,flush=True)
if server_elapsed>=13.5*60:
    raise RuntimeError('Inference server missed the startup safety budget')

if RERUN:
    server.run()
else:
    # The official non-rerun gateway writes the required placeholder artifact.
    server.run()
    image=io.BytesIO()
    Image.new('RGB',(400,400)).save(image,format='JPEG')
    tool_specs=official_protocol.tools(400,400)
    request={'observation':{'image':image.getvalue(),'elapsed_s':0.0,
             'info':{'width':400,'height':400,'description':'Startup protocol smoke test',
                     'controls':'Arrow keys, Space, Enter'}},
             'tools':[dataclasses.asdict(t) for t in tool_specs]}
    assert official_server.predict({'ping':True})=={'ready':True}
    began=time.monotonic()
    reply=official_server.predict(request)
    fallback_latency=time.monotonic()-began
    assert not reply.get('meta',{}).get('error'),reply
    official_protocol.validate(reply['tool'],reply['params'],400,400)
    assert fallback_latency<1.0,fallback_latency
    report={'server_elapsed_s':server_elapsed,'fallback_latency_s':fallback_latency,
            'fallback_reply':reply,'scope':'Official predict endpoint and action validation; not a full gateway game'}
    Path('/kaggle/working/startup-validation.json').write_text(json.dumps(report,indent=2))
    # Keep the commit alive until actual models and warmup have passed too.
    if not HYBRID_STARTUP.done.wait(timeout=50*60):
        raise TimeoutError('Hybrid initialization did not finish during commit validation')
    if HYBRID_STARTUP.error:
        raise RuntimeError('Hybrid initialization failed: '+HYBRID_STARTUP.error)
    # Independently require one semantically valid supervisor protocol response.
    from benchmark.run import Coach
    protocol_coach=Coach(SimpleNamespace(mode='hybrid',hybrid_variant='functions',backend='local',
                         api_base=FLASH_URL+'/v1',model=SERVED_MODEL_NAME,api_timeout=35),
                         'SETUP CHECK: no game is running. Return {} only; do not create a plan.',None)
    try:
        proposal,_=protocol_coach.call([image.getvalue()],{'setup_check':True,'request':'Return {} only.'})
        assert proposal=={},'Setup check must return the requested empty valid proposal'
        report['supervisor_protocol_valid']=True
    finally:
        protocol_coach.close()
    # Exercise the actual hybrid adapter through the official predict endpoint.
    probe=CompetitionHybridAgent()
    official_server._agent=probe
    try:
        for tick in range(4):
            request['observation']['elapsed_s']=tick*0.2
            reply=official_server.predict(request)
            assert not reply.get('meta',{}).get('error'),reply
            official_protocol.validate(reply['tool'],reply['params'],400,400)
            if probe.hybrid is not None and probe.hybrid.player is not None:
                player=probe.hybrid.player
                if player.decision.future is not None:
                    player.decision.future.result(timeout=35)
                coach=probe.hybrid.coach
                if coach.future is not None:
                    done,pending=wait_futures([coach.future],timeout=40)
                    assert not pending,'Supervisor did not finish within smoke deadline'
                    error=coach.future.exception()
                    if error is not None and not isinstance(error,ValueError):
                        raise error
                    # ValueError is a rejected proposal. The NEXT official predict
                    # must consume it via Coach.poll, record it, and keep playing.
        assert probe.hybrid is not None and probe.hybrid.player is not None
        assert probe.hybrid.player.decision.calls>0
        assert probe.hybrid.coach.calls>0
        assert probe.hybrid.coach.events,'Smoke did not consume a completed supervisor response'
        assert all(e['status'] in ('accepted','error') for e in probe.hybrid.coach.events)
        report.update(hybrid_ready=True,clef_calls=probe.hybrid.player.decision.calls,
                      coach_calls=probe.hybrid.coach.calls,hybrid_reply=reply,
                      supervisor_events=list(probe.hybrid.coach.events))
        Path('/kaggle/working/startup-validation.json').write_text(json.dumps(report,indent=2))
        print('STARTUP_VALIDATION',json.dumps(report),flush=True)
    finally:
        probe.reset_game()
'''


def build(output):
    notebook = json.loads(FROZEN.read_text())
    counts = {'setup': 0, 'experiment': 0, 'serve': 0, 'package': 0}
    for cell in notebook['cells']:
        source = ''.join(cell.get('source', []))
        if cell['cell_type'] != 'code':
            continue
        if 'HYBRID_FILES=json.loads(' in source:
            tree = ast.parse(source)
            node = next(n for n in tree.body if isinstance(n, ast.Assign)
                        and any(isinstance(t, ast.Name) and t.id == 'HYBRID_FILES' for t in n.targets))
            files = json.loads(ast.literal_eval(node.value.args[0]))
            files['clef/startup.py'] = (ROOT / 'clef/startup.py').read_text()
            lines = source.splitlines(True)
            lines[node.lineno - 1:node.end_lineno] = ['HYBRID_FILES=json.loads(' + repr(json.dumps(files)) + ')\n']
            source = ''.join(lines)
            counts['package'] += 1
        elif source.startswith('# Keep CLEF in the notebook process'):
            source = SETUP
            counts['setup'] += 1
        elif 'HYBRID_EXPERIMENT' in source:
            source = '# Repeated development games are preserved in V4; no games run at startup.\n'
            counts['experiment'] += 1
        elif 'GGAInferenceServer().run()' in source:
            source = SERVE
            counts['serve'] += 1
        cell['source'] = source.splitlines(True)
        cell['outputs'], cell['execution_count'] = [], None
    if set(counts.values()) != {1}:
        raise ValueError(f'Frozen notebook anchors changed: {counts}')
    notebook['cells'][0]['source'] = [
        '# GGA hybrid: early server startup\n\n',
        'Qwen supervisor + CLEF function player, derived from the frozen V4 candidate. '
        'The original start wrapper and public practice solvers are retained. '
        'Model loading and warmup run in the background; inherited probe commands '
        'keep the agent responsive before handoff. No score improvement claimed.\n']
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(notebook, indent=1) + '\n')
    return hashlib.sha256(output.read_bytes()).hexdigest()


if __name__ == '__main__':
    print(build(EXPERIMENT / 'runs/startup_v5/notebook.ipynb'))
