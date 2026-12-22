"""Qwen3-14B behind vLLM's OpenAI-compatible server on Modal, for the adaptive-questions experiment.

    AQ_API_KEY=... modal serve modal_server.py     # runs while this process lives; Ctrl-C stops it

The URL is public, so vLLM requires the API key passed in AQ_API_KEY (never committed).
At most two L40S containers; it scales to zero after 5 idle minutes.
"""
import os
import subprocess

import modal

MODEL = "Qwen/Qwen3-14B"
PORT = 8000
app = modal.App("aq-qwen")
vol = modal.Volume.from_name("aq-hf", create_if_missing=True)
image = (
    modal.Image.debian_slim(python_version="3.12")
    .uv_pip_install("vllm==0.10.2", "transformers==4.56.2", "huggingface_hub[hf_transfer]")
    .env({"HF_HOME": "/vol/hf", "HF_HUB_ENABLE_HF_TRANSFER": "1", "VLLM_CACHE_ROOT": "/vol/vllm_cache"})
)
secret = modal.Secret.from_dict({"AQ_API_KEY": os.environ.get("AQ_API_KEY", "")})


@app.function(image=image, gpu="L40S", volumes={"/vol": vol}, secrets=[secret],
              min_containers=0, max_containers=2, scaledown_window=5 * 60, timeout=60 * 60)
@modal.concurrent(max_inputs=96)
@modal.web_server(port=PORT, startup_timeout=20 * 60)
def serve():
    key = os.environ["AQ_API_KEY"]
    assert len(key) >= 20, "AQ_API_KEY missing"
    subprocess.Popen([
        "vllm", "serve", MODEL, "--served-model-name", "qwen3-14b",
        "--host", "0.0.0.0", "--port", str(PORT), "--api-key", key,
        "--max-model-len", "8192", "--gpu-memory-utilization", "0.92",
        "--max-num-seqs", "96", "--uvicorn-log-level", "warning",
    ])
