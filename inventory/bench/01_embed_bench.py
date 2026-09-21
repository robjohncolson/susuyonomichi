#!/usr/bin/env python3
"""Embedding-model benchmark for the inventory pipeline (Phase 0).

Candidates: DINOv2 ViT-S/14 (primary) and SigLIP-base (alternate).
Measures cold load time, warm per-image latency (p50/p95), and peak RSS.
Runs on CUDA when available, CPU otherwise, so the same script smoke-tests
off-Jetson.

Setup (Jetson: use NVIDIA's torch wheel from the JetPack/jetson-ai-lab pip
index; x86 dev: CPU wheel is fine):

    pip install 'transformers>=4.44' pillow torchvision
    pip install torch --index-url https://download.pytorch.org/whl/cpu   # x86 CPU dev only

Run on the Jetson (pin performance first, or numbers are meaningless):

    sudo nvpmodel -m 0 && sudo jetson_clocks
    python3 01_embed_bench.py --images ~/bench_photos --n 20

Smoke test anywhere (synthetic images, tiny N):

    python3 01_embed_bench.py --smoke

Note: production (Phase 2) runs these models via ONNX Runtime; this script
uses PyTorch for self-containedness. Re-measure once at ONNX conversion —
ORT is typically same-or-faster.
"""

import argparse
import json
import platform
import resource
import statistics
import subprocess
import sys
import time
from pathlib import Path

MODELS = {
    "dinov2": "facebook/dinov2-small",
    "siglip": "google/siglip-base-patch16-224",
}


def peak_rss_mb() -> float:
    kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # ru_maxrss is KB on Linux, bytes on macOS
    return kb / 1024 if sys.platform.startswith("linux") else kb / (1024 * 1024)


def l4t_version() -> str:
    p = Path("/etc/nv_tegra_release")
    return p.read_text().strip().splitlines()[0] if p.exists() else "not a Jetson"


def power_mode() -> str:
    try:
        out = subprocess.run(["nvpmodel", "-q"], capture_output=True, text=True, timeout=5)
        return " ".join(out.stdout.split())[:80] or "unknown"
    except Exception:
        return "nvpmodel unavailable"


def load_images(args) -> list:
    from PIL import Image
    if args.smoke:
        import random
        random.seed(0)
        return [
            Image.frombytes("RGB", (640, 480), bytes(random.getrandbits(8) for _ in range(640 * 480 * 3)))
            for _ in range(3)
        ]
    paths = sorted(
        p for p in Path(args.images).iterdir()
        if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
    )[: args.n]
    if not paths:
        sys.exit(f"no images found in {args.images}")
    return [Image.open(p).convert("RGB") for p in paths]


def bench_model(key: str, images: list, device: str) -> dict:
    import torch
    from transformers import AutoImageProcessor, AutoModel

    name = MODELS[key]
    t0 = time.perf_counter()
    processor = AutoImageProcessor.from_pretrained(name)
    model = AutoModel.from_pretrained(name).to(device).eval()
    load_s = time.perf_counter() - t0

    lat = []
    dim = None
    with torch.inference_mode():
        for i, img in enumerate(images * (2 if len(images) < 10 else 1)):
            t0 = time.perf_counter()
            inputs = processor(images=img, return_tensors="pt").to(device)
            out = model(**inputs)
            # CLS/pooled embedding: works for both DINOv2 and SigLIP vision tower
            emb = (out.pooler_output if getattr(out, "pooler_output", None) is not None
                   else out.last_hidden_state[:, 0])
            if device == "cuda":
                torch.cuda.synchronize()
            dt = time.perf_counter() - t0
            if i > 0:  # first iter is warmup
                lat.append(dt)
            dim = emb.shape[-1]

    del model
    if device == "cuda":
        torch.cuda.empty_cache()
    return {
        "model": name,
        "embedding_dim": int(dim),
        "load_s": round(load_s, 2),
        "latency_p50_ms": round(statistics.median(lat) * 1000, 1),
        "latency_p95_ms": round(sorted(lat)[max(0, int(len(lat) * 0.95) - 1)] * 1000, 1),
        "n_measured": len(lat),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--images", help="directory of test photos (jpg/png/webp)")
    ap.add_argument("--n", type=int, default=20, help="max images to use")
    ap.add_argument("--models", default="dinov2,siglip", help="comma list from: dinov2,siglip")
    ap.add_argument("--smoke", action="store_true", help="tiny synthetic run, CPU-friendly")
    args = ap.parse_args()
    if not args.smoke and not args.images:
        ap.error("--images DIR is required unless --smoke")

    import torch
    device = "cuda" if torch.cuda.is_available() else "cpu"

    header = {
        "bench": "01_embed_bench",
        "date": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "host": platform.node(),
        "arch": platform.machine(),
        "device": device,
        "torch": torch.__version__,
        "l4t": l4t_version(),
        "power_mode": power_mode(),
        "smoke": args.smoke,
    }
    print("===== EMBED BENCH =====")
    print(json.dumps(header, indent=2))

    images = load_images(args)
    results = []
    for key in args.models.split(","):
        key = key.strip()
        if key not in MODELS:
            print(f"skipping unknown model '{key}'", file=sys.stderr)
            continue
        print(f"\n-- benchmarking {key} ({MODELS[key]}) on {len(images)} images --")
        r = bench_model(key, images, device)
        r["peak_rss_mb_so_far"] = round(peak_rss_mb())
        results.append(r)
        print(json.dumps(r, indent=2))

    print("\n===== SUMMARY (paste this back) =====")
    print(json.dumps({"header": header, "results": results}, indent=2))


if __name__ == "__main__":
    main()
