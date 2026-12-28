set -x
cd /workspace
uv venv -q -p 3.12 /workspace/lab-venv && VIRTUAL_ENV=/workspace/lab-venv uv pip install -q -e /workspace/apl hypothesis pytest pytest-cov pyyaml && echo LAB_OK
uv venv -q -p 3.12 /workspace/vllm-venv && VIRTUAL_ENV=/workspace/vllm-venv uv pip install -q vllm && echo VLLM_OK
/workspace/vllm-venv/bin/python -c "import vllm, torch; print(\"vllm\", vllm.__version__, \"torch\", torch.__version__, torch.cuda.is_available())"
