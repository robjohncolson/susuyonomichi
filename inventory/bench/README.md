# Phase 0 bench scripts — run these on the Jetson

Three self-contained scripts. Run them on the Orin Nano Super and paste each
`SUMMARY` block back into a Claude session; the results confirm (or overturn)
the model choices in `../docs/PLAN.md` before Phase 2 builds the pipeline.

## 0. Pin performance first

Numbers taken in a low power mode are meaningless. Before benchmarking:

```bash
sudo nvpmodel -m 0      # MAXN (25 W on Orin Nano Super)
sudo jetson_clocks
```

Both scripts record the power mode in their output header so we can tell.

## 1. Board survey (no dependencies)

```bash
bash 00_survey.sh
```

Reports JetPack/L4T version, RAM, disk, CUDA, Docker + nvidia-container-toolkit,
Tailscale + HTTPS-cert readiness, boot target, Python/torch/onnxruntime.
Safe to run anywhere; degrades to "not found" lines off-Jetson.

## 2. Embedding benchmark

Collect ~20 real photos of your stuff (phone snaps are ideal) into a directory
first — synthetic images can't tell you about quality, only speed.

```bash
pip install 'transformers>=4.44' pillow torchvision   # torch: use NVIDIA's Jetson wheel
python3 01_embed_bench.py --images ~/bench_photos --n 20
```

Smoke test on any machine: `python3 01_embed_bench.py --smoke`
(needs network access to huggingface.co — the first run downloads the model weights)

Decision rule: DINOv2-small stays the pick unless it is dramatically slower
than SigLIP or its warm p95 exceeds ~1 s.

## 3. VLM benchmark

Preferred backend is Qwen2-VL-2B Q4 GGUF under a CUDA build of llama.cpp
(see the setup notes in the script header for build + model download).

```bash
python3 02_vlm_bench.py --backend qwen2vl --images ~/bench_photos \
    --llama-bin ~/llama.cpp/build/bin/llama-mtmd-cli \
    --model  ~/models/Qwen2-VL-2B-Instruct-Q4_K_M.gguf \
    --mmproj ~/models/mmproj-Qwen2-VL-2B-Instruct-f16.gguf

# lightweight fallback, no llama.cpp needed:
python3 02_vlm_bench.py --backend florence2 --images ~/bench_photos
```

Decision rules:
- Qwen2-VL wins if JSON-valid rate ≥ 8/10 and steady per-image time ≤ 8 s.
- Peak RSS decides resident-vs-lazy-load (resident needs ≥ 1.5 GB steady headroom
  with Postgres and the app also running — check `free -h` during the run).
- Read the `outputs` list: are the proposed names actually usable?

## What to paste back

The full stdout of each script (each ends with a `SUMMARY (paste this back)`
block), plus `free -h` taken while the VLM benchmark is mid-run.
