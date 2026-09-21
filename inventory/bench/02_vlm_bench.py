#!/usr/bin/env python3
"""VLM benchmark for new-item proposals (Phase 0).

Candidates, in order of preference:
  qwen2vl    Qwen2-VL-2B-Instruct, Q4_K_M GGUF, via a llama.cpp CUDA build
  florence2  Florence-2-base via transformers (captioning only, no JSON)
  moondream2 Moondream2 via transformers (trust_remote_code)

Measures: model load time, per-image latency, tokens/s (llama.cpp path),
peak RSS, and — for instruction-following models — the rate at which output
parses as the strict JSON we need: {"name": ..., "description": ...}.

The models only run sensibly on the Jetson; off-board this script validates
arguments and reports missing backends cleanly.

Jetson setup:

  # llama.cpp (CUDA): build once, e.g. following jetson-ai-lab / dusty-nv
  #   cmake -B build -DGGML_CUDA=ON && cmake --build build -j
  # Download Qwen2-VL-2B-Instruct GGUF (Q4_K_M) + its mmproj file, then:
  python3 02_vlm_bench.py --backend qwen2vl --images ~/bench_photos \\
      --llama-bin ~/llama.cpp/build/bin/llama-mtmd-cli \\
      --model ~/models/Qwen2-VL-2B-Instruct-Q4_K_M.gguf \\
      --mmproj ~/models/mmproj-Qwen2-VL-2B-Instruct-f16.gguf

  # transformers backends:
  pip install 'transformers>=4.44' pillow einops timm
  python3 02_vlm_bench.py --backend florence2 --images ~/bench_photos

Pin performance first: sudo nvpmodel -m 0 && sudo jetson_clocks
"""

import argparse
import json
import platform
import re
import resource
import statistics
import subprocess
import sys
import time
from pathlib import Path

JSON_PROMPT = (
    "Look at the object in this photo. Reply with ONLY a JSON object, no other text: "
    '{"name": "<short specific name>", "description": "<one line>"}'
)


def peak_rss_mb() -> float:
    kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return kb / 1024 if sys.platform.startswith("linux") else kb / (1024 * 1024)


def list_images(d: str, n: int) -> list[Path]:
    paths = sorted(
        p for p in Path(d).iterdir()
        if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
    )[:n]
    if not paths:
        sys.exit(f"no images found in {d}")
    return paths


def try_parse_json(text: str):
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
        return obj if isinstance(obj, dict) and "name" in obj else None
    except json.JSONDecodeError:
        return None


def bench_qwen2vl(args, images):
    """llama.cpp multimodal CLI, one subprocess per image (measures the
    lazy-load-per-batch reality; load time = first-run minus later median)."""
    if not (args.llama_bin and args.model and args.mmproj):
        sys.exit("qwen2vl backend needs --llama-bin, --model and --mmproj")
    lat, tok_s, valid, outputs = [], [], 0, []
    for i, img in enumerate(images):
        cmd = [
            args.llama_bin, "-m", args.model, "--mmproj", args.mmproj,
            "--image", str(img), "-p", JSON_PROMPT,
            "-n", "128", "--temp", "0",
        ]
        t0 = time.perf_counter()
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        dt = time.perf_counter() - t0
        if r.returncode != 0:
            print(f"llama.cpp failed on {img.name}: {r.stderr[-500:]}", file=sys.stderr)
            continue
        lat.append(dt)
        # llama.cpp prints eval timing to stderr: "... eval time ... ( xx.xx tokens per second)"
        m = re.findall(r"([\d.]+)\s+tokens per second", r.stderr)
        if m:
            tok_s.append(float(m[-1]))
        parsed = try_parse_json(r.stdout)
        valid += parsed is not None
        outputs.append({"image": img.name, "parsed": parsed, "raw_tail": r.stdout.strip()[-200:]})
    return {
        "backend": "qwen2vl/llama.cpp",
        "per_image_s_p50": round(statistics.median(lat), 2) if lat else None,
        "per_image_s_all": [round(x, 2) for x in lat],
        "note": "first image includes model load; steady-state = later values",
        "tokens_per_s": round(statistics.median(tok_s), 1) if tok_s else None,
        "json_valid": f"{valid}/{len(lat)}",
        "outputs": outputs,
    }


def bench_transformers(args, images, which):
    import torch
    from PIL import Image
    from transformers import AutoModelForCausalLM, AutoProcessor

    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.float16 if device == "cuda" else torch.float32
    name = {"florence2": "microsoft/Florence-2-base", "moondream2": "vikhyatk/moondream2"}[which]

    t0 = time.perf_counter()
    model = AutoModelForCausalLM.from_pretrained(
        name, torch_dtype=dtype, trust_remote_code=True).to(device).eval()
    processor = AutoProcessor.from_pretrained(name, trust_remote_code=True)
    load_s = time.perf_counter() - t0

    lat, outputs = [], []
    for img_path in images:
        img = Image.open(img_path).convert("RGB")
        t0 = time.perf_counter()
        if which == "florence2":
            inputs = processor(text="<DETAILED_CAPTION>", images=img, return_tensors="pt").to(device, dtype)
            ids = model.generate(input_ids=inputs["input_ids"], pixel_values=inputs["pixel_values"],
                                 max_new_tokens=128, num_beams=1)
            text = processor.batch_decode(ids, skip_special_tokens=True)[0]
        else:  # moondream2's custom API
            enc = model.encode_image(img)
            text = model.answer_question(enc, JSON_PROMPT, processor.tokenizer)
        if device == "cuda":
            torch.cuda.synchronize()
        lat.append(time.perf_counter() - t0)
        outputs.append({"image": img_path.name, "text": text.strip()[:200]})
    return {
        "backend": f"{which}/transformers",
        "device": device,
        "load_s": round(load_s, 1),
        "per_image_s_p50": round(statistics.median(lat), 2),
        "json_capable": which != "florence2",
        "outputs": outputs,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--backend", required=True, choices=["qwen2vl", "florence2", "moondream2"])
    ap.add_argument("--images", required=True, help="directory of test photos")
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--llama-bin", help="path to llama-mtmd-cli (qwen2vl)")
    ap.add_argument("--model", help="path to GGUF weights (qwen2vl)")
    ap.add_argument("--mmproj", help="path to GGUF vision projector (qwen2vl)")
    args = ap.parse_args()

    header = {
        "bench": "02_vlm_bench",
        "date": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "host": platform.node(),
        "arch": platform.machine(),
        "backend": args.backend,
    }
    print("===== VLM BENCH =====")
    print(json.dumps(header, indent=2))

    images = list_images(args.images, args.n)
    if args.backend == "qwen2vl":
        result = bench_qwen2vl(args, images)
    else:
        result = bench_transformers(args, images, args.backend)
    result["peak_rss_mb"] = round(peak_rss_mb())

    print("\n===== SUMMARY (paste this back) =====")
    print(json.dumps({"header": header, "result": result}, indent=2))


if __name__ == "__main__":
    main()
