"""Prepare pinned small actors on Kaggle CPU; never initialize inference locally."""
import json
import os
from pathlib import Path
import subprocess
import sys

MODELS = {
    "d1-2b": ("LiquidAI/d1-2B", "8d1a2371d74692795ed438fef5c425f2978c80f0"),
    "gamescaling-2b-s3": (
        "THUSI-Lab/GameScaling-2B-S3", "fcfc1e90b83eed3e914bb74eb217ff2d7cafd702"
    ),
}


def main():
    os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "huggingface_hub>=1.5,<2"], check=True)
    from huggingface_hub import snapshot_download

    root = Path("/kaggle/working")
    manifest = {}
    for name, (repo, revision) in MODELS.items():
        print("CACHE_START", name, revision, flush=True)
        destination = root / name
        snapshot_download(repo, revision=revision, local_dir=destination,
                          allow_patterns=["*.safetensors", "*.json", "*.py", "*.jinja", "*.txt", "LICENSE*"])
        manifest[name] = {"repo": repo, "revision": revision,
                          "bytes": sum(p.stat().st_size for p in destination.rglob("*") if p.is_file())}
        print("CACHE_MODEL_READY", name, flush=True)
    wheels = root / "actor-wheels"
    wheels.mkdir(exist_ok=True)
    subprocess.run([sys.executable, "-m", "pip", "download", "-q", "--dest", str(wheels),
                    "transformers==5.19.0", "safetensors", "psutil", "Pillow"], check=True)
    subprocess.run([sys.executable, "-m", "pip", "download", "-q", "--no-deps", "--dest", str(wheels),
                    "accelerate==1.16.0"], check=True)
    manifest["wheels"] = sorted(p.name for p in wheels.iterdir())
    (root / "actor-cache-manifest.json").write_text(json.dumps(manifest, indent=2))
    print("CACHE_READY", json.dumps(manifest), flush=True)


if __name__ == "__main__":
    main()
