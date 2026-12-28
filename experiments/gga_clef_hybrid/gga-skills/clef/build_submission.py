"""Private Kaggle co-resident experiment and competition submission notebook."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from build_notebook import build


def cell(source):
    return {'cell_type':'code','metadata':{},'execution_count':None,'outputs':[],
            'source':source.splitlines(True)}


def build_submission(seconds=30, seeds=(0,), game_fps=60):
    notebook = json.loads(build().read_text())
    for c in notebook['cells']:
        source = ''.join(c.get('source',[]))
        if c['cell_type']=='code' and 'MEMFRAC=0.94' in source:
            source = source.replace('CTX=64 * 1024','CTX=16 * 1024')
            source = source.replace('MEMFRAC=0.94','MEMFRAC=0.80')
            source = source.replace('MAXREQ=2','MAXREQ=1').replace('CUDAGRAPH_MAXBS=2','CUDAGRAPH_MAXBS=1')
            source = source.replace('MAMBA_CACHE=16','MAMBA_CACHE=8')
            source = source.replace('CHUNK=8192','CHUNK=2048').replace('MAX_PREFILL=16384','MAX_PREFILL=8192')
            source = source.replace('SPEC=FLASH_DRAFT_DIR is not None','SPEC=False')
            source = source.replace('args=(str(FLASH_MODEL_DIR), str(FLASH_DRAFT_DIR or FLASH_MODEL_DIR))',
                                    'args=(str(FLASH_MODEL_DIR),)')
            source = source.replace('"--context-length", str(CFG["CTX"]),',
                                    '"--max-total-tokens", "32768", "--context-length", str(CFG["CTX"]),')
            c['source'] = source.splitlines(True)
    names = ['skill_library.py','controller_runtime.py','benchmark/run.py','clef/decision_backend.py',
             'clef/hybrid.py','clef/competition_agent.py']
    names += [str(p.relative_to(ROOT)) for p in (ROOT/'benchmark/games').iterdir() if p.suffix in ('.html','.md')]
    files = {name:(ROOT/name).read_text() for name in names}
    export = 'HYBRID_ROOT=Path("/kaggle/working/hybrid")\nHYBRID_FILES=json.loads('+repr(json.dumps(files))+')\n'
    export += '''for name,source in HYBRID_FILES.items():
    destination=HYBRID_ROOT/name
    destination.parent.mkdir(parents=True,exist_ok=True)
    destination.write_text(source)
for package in ('benchmark','clef'):
    (HYBRID_ROOT/package/'__init__.py').write_text('')
sys.path.insert(0,str(HYBRID_ROOT))
'''
    setup = '''# Keep CLEF in the notebook process; Qwen has its own cached environment.
clef_wheels=next(root.rglob('clef-wheels'))
subprocess.run([sys.executable,'-m','pip','install','-q','--no-index','--find-links',str(clef_wheels),
               'transformers==5.10.2','accelerate==1.16.0','huggingface_hub>=1.5,<2','safetensors'],check=True)
MANAGER.wait_until(SERVE_AT_S)
if not MANAGER.ready():
    show_log_tail()
    raise RuntimeError('Main model failed to start; do not submit')
from clef.decision_backend import load_clef
clef_manifest=next(root.rglob('clef-cache-manifest.json'))
assert json.loads(clef_manifest.read_text())['revision']=='22b75507981345858dd152fbd9a6f8c0c4068b0a'
CLEF_LOADED=load_clef(clef_manifest.parent/'clef-model')
subprocess.run(['nvidia-smi'],check=True)
from clef.competition_agent import make_agent_class
CompetitionHybridAgent=make_agent_class(globals(),CLEF_LOADED,FLASH_URL+'/v1',SERVED_MODEL_NAME)
print('Both actual models loaded; GGA hybrid adapter installed.')
'''
    position = next(i for i,c in enumerate(notebook['cells']) if ''.join(c['source']).startswith('MODEL_AGENT = QwenAgent'))
    notebook['cells'][position:position] = [cell(export),cell(setup)]
    notebook['cells'][position+2]['source'] = ''.join(notebook['cells'][position+2]['source']).replace(
        'MODEL_AGENT = QwenAgent','MODEL_AGENT = CompetitionHybridAgent').splitlines(True)
    experiment = '''# Skip development games in the official competition rerun.
if not RERUN:
    import importlib.util
    spec=importlib.util.spec_from_file_location('hybrid_experiment',HYBRID_ROOT/'benchmark/run.py')
    experiment=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(experiment)
    # Warm up outside the measured episodes; rotate condition order across seeds.
    from clef.decision_backend import ClefDecision
    warmup=ClefDecision(CLEF_LOADED,'Warmup only: no game running. Choose wait.')
    warm_image=io.BytesIO()
    Image.new('RGB',(384,384)).save(warm_image,format='PNG')
    for _ in range(2):
        warmup.infer([warm_image.getvalue(),warm_image.getvalue()])
    warmup.close()
    reports={}
    conditions=[('direct','clef','functions'),('prompt','hybrid','prompt'),('functions','hybrid','functions')]
    for repetition,seed in enumerate(EXPERIMENT_SEEDS):
        rotated=conditions[repetition%3:]+conditions[:repetition%3]
        for label,mode,variant in rotated:
            args=experiment.parser().parse_args([
                '--mode',mode,'--hybrid-variant',variant,'--backend','local',
                '--api-base',FLASH_URL+'/v1','--model',SERVED_MODEL_NAME,
                '--seconds',str(EXPERIMENT_SECONDS),'--seeds',str(seed),
                '--game-fps',str(EXPERIMENT_FPS),'--coach-every','10',
                '--max-calls',str(max(3,int(EXPERIMENT_SECONDS/10))),
                '--games','breakout','pong','snake','snake_reverse','snake_edges',
                '--api-timeout','35','--max-age','20',
                '--output',str(HYBRID_ROOT/'results'/label)])
            output=Path(args.output)
            output.mkdir(parents=True,exist_ok=True)
            from playwright.async_api import async_playwright
            results=reports.setdefault(label,[])
            async with async_playwright() as pw:
                browser=await pw.chromium.launch(headless=True,args=['--mute-audio'])
                try:
                    for game in args.games:
                        result=await experiment.run_episode(browser,args,globals(),game,seed,output,CLEF_LOADED)
                        results.append(result)
                        print('HYBRID_EXPERIMENT',label,game,seed,json.dumps({k:result[k] for k in ['raw','controller_hz','max_tick_gap_s']}),flush=True)
                        Path('/kaggle/working/hybrid-experiment.json').write_text(json.dumps(reports,indent=2))
                finally:
                    await browser.close()
    assert any(e['status']=='accepted' for r in reports['functions'] for e in r['coach']), 'No real supervisor response accepted'
    assert any(r['hybrid']['plan_version']>0 for r in reports['functions']), 'No supervisor plan installed'
    print('Actual hybrid experiment complete. Creating private submission artifact.')
'''
    settings = ('EXPERIMENT_SECONDS='+repr(seconds)+'\nEXPERIMENT_SEEDS='+repr(list(seeds))+
                '\nEXPERIMENT_FPS='+repr(game_fps)+'\n')
    notebook['cells'].insert(len(notebook['cells'])-1,cell(settings+experiment))
    notebook['cells'][0]['source'] = ['# Private GGA: Qwen supervisor + CLEF player\n\n',
        'Experimental derivative of ozertuu/gga-agent-0-429. Original model and sample solver credits are retained. '
        'CLEF chooses a supervisor-defined function menu; code runs on current pixels. '
        'Qwen has a reduced KV allocation and no MTP drafter to permit co-residency. '
        'No official improvement is claimed before scoring.\n']
    output = ROOT/'gga-hybrid-submission.ipynb'
    output.write_text(json.dumps(notebook,indent=1)+'\n')
    return output


if __name__=='__main__':
    print(build_submission())
