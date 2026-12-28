"""Build a standalone visual CLEF smoke benchmark with no Qwen co-residency."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def code(text):
    return {'cell_type':'code', 'metadata':{}, 'execution_count':None,
            'outputs':[], 'source':text.splitlines(True)}


def build():
    revision=json.loads((HERE/'revision.json').read_text())['revision']
    original=json.loads((ROOT.parent/'gga-agent-0-429.ipynb').read_text())
    runtime=next(c for c in original['cells'] if c['cell_type']=='code' and 'class QwenAgent:' in ''.join(c['source']))
    runtime={'cells':[{'cell_type':'code','source':runtime['source'],'metadata':{},'outputs':[],'execution_count':None}],
             'metadata':{},'nbformat':4,'nbformat_minor':5}
    names=['skill_library.py','controller_runtime.py','benchmark/run.py','clef/decision_backend.py','clef/hybrid.py']
    names += [str(p.relative_to(ROOT)) for p in sorted((ROOT/'benchmark/games').iterdir()) if p.suffix in ('.html','.md')]
    files={name:(ROOT/name).read_text() for name in names}
    files['runtime.ipynb']=json.dumps(runtime)
    setup='''import subprocess, sys, json
from pathlib import Path
import torch
subprocess.run(['nvidia-smi'], check=True)
assert torch.cuda.is_available(), 'GPU unavailable; use the current Kaggle GPU image'
print('GPU:', torch.cuda.get_device_name(0), 'torch:', torch.__version__)
import os, shutil
inputs=Path('/kaggle/input')
wheels=next(p for p in inputs.rglob('clef-wheels') if p.is_dir())
subprocess.run([sys.executable, '-m', 'pip', 'install', '-q','--no-index','--find-links',str(wheels),
                'transformers==5.10.2', 'accelerate==1.16.0',
                'huggingface_hub>=1.5,<2','safetensors'],check=True)
kit=next(inputs.rglob('kit/wheels')).parent
subprocess.run([sys.executable,'-m','pip','install','-q','--no-index','--find-links',str(kit/'wheels'),'playwright'],check=True)
shutil.copytree(kit/'browsers','/tmp/browsers',dirs_exist_ok=True)
subprocess.run(['chmod','-R','+x','/tmp/browsers'],check=True)
debs=list((kit/'debs').glob('*.deb'))
if debs:
    subprocess.run(['dpkg','-i',*[str(p) for p in debs]],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
os.environ.update(PLAYWRIGHT_BROWSERS_PATH='/tmp/browsers',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1')
'''
    download=f'''cache_manifest=next(Path('/kaggle/input').rglob('clef-cache-manifest.json'))
manifest=json.loads(cache_manifest.read_text())
assert manifest['revision']=={revision!r}, 'Unexpected cached model revision'
MODEL_PATH=str(cache_manifest.parent/'clef-model')
print('Offline CLEF release:',MODEL_PATH)
'''
    export=('ROOT=Path("/kaggle/working/gga-skills")\nFILES=json.loads('+repr(json.dumps(files))+')\n'
            'for relative, content in FILES.items():\n'
            '    p=ROOT/relative\n    p.parent.mkdir(parents=True,exist_ok=True)\n    p.write_text(content)\n')
    run='''import importlib.util
spec=importlib.util.spec_from_file_location('clef_benchmark',ROOT/'benchmark/run.py')
benchmark=importlib.util.module_from_spec(spec)
spec.loader.exec_module(benchmark)
args=benchmark.parser().parse_args([
    '--mode','clef','--clef-path',MODEL_PATH,
    '--source-notebook',str(ROOT/'runtime.ipynb'),
    '--seconds','30','--seeds','0',
    '--output',str(ROOT/'benchmark/results/clef-smoke'),
])
await benchmark.main(args)
report=ROOT/'benchmark/results/clef-smoke/results.json'
Path('/kaggle/working/clef-benchmark-results.json').write_text(report.read_text())
print('CLEF smoke benchmark completed. Download clef-benchmark-results.json.')
'''
    nb={'cells':[{'cell_type':'markdown','metadata':{},'source':[
        '# CLEF-Flash visual decision smoke benchmark\n\n',
        'Loads the actual Cloudflare/clef-flash joint schema head on RTX Pro 6000. '
        'The model selects among six immediate keyboard actions from two images. '
        'A background worker keeps inference from pausing the live game loop. '
        'Three CC0 examples, one seed, 30 seconds each. This is a smoke test, '
        'not a Kaggle score or complete skill/thinker integration.\n\n',
        'Internet stays off. Attach the output of the CPU CLEF cache job and the '
        'competition kit. No private data or API key is embedded.\n',
    ]},code(setup),code(download),code(export),code(run)],
        'metadata':{'kernelspec':{'name':'python3','display_name':'Python 3','language':'python'},
                    'kaggle':{'isGpuEnabled':True,'accelerator':'nvidiaRtxPro6000','isInternetEnabled':False}},
        'nbformat':4,'nbformat_minor':5}
    out=ROOT/'gga-clef-benchmark.ipynb'
    out.write_text(json.dumps(nb,indent=1)+'\n')
    return out


if __name__=='__main__':
    print(build())
