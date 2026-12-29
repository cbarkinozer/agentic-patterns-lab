"""CPU-only Kaggle job: prepare public CLEF weights and offline Python wheels."""
import json
import os
from pathlib import Path
import subprocess
import sys

REVISION = '22b75507981345858dd152fbd9a6f8c0c4068b0a'
os.environ['HF_HUB_DISABLE_PROGRESS_BARS'] = '1'
subprocess.run([sys.executable,'-m','pip','install','-q','huggingface_hub>=1.5,<2'],check=True)
from huggingface_hub import snapshot_download

destination=Path('/kaggle/working/clef-model')
print('Downloading public CLEF release:',REVISION,flush=True)
snapshot_download('Cloudflare/clef-flash',revision=REVISION,local_dir=destination,
    allow_patterns=['*.safetensors','*.json','*.jinja','joint_schema_model.py','LICENSE','*.txt'])
print('Model files downloaded.',flush=True)
wheels=Path('/kaggle/working/clef-wheels')
wheels.mkdir(exist_ok=True)
subprocess.run([sys.executable,'-m','pip','download','-q','--dest',str(wheels),
                'transformers==5.10.2','safetensors','psutil'],check=True)
# Avoid downloading a replacement torch/CUDA stack through accelerate's dependencies.
subprocess.run([sys.executable,'-m','pip','download','-q','--no-deps','--dest',str(wheels),
                'accelerate==1.16.0'],check=True)
manifest={'repo':'Cloudflare/clef-flash','revision':REVISION,
          'model_bytes':sum(p.stat().st_size for p in destination.rglob('*') if p.is_file()),
          'wheels':[p.name for p in wheels.iterdir()]}
Path('/kaggle/working/clef-cache-manifest.json').write_text(json.dumps(manifest,indent=2))
print('CLEF offline cache ready:',json.dumps(manifest),flush=True)
