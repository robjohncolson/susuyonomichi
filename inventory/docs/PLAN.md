# Passive-Accretion Belongings Inventory — Architecture Plan

**Status:** Phase 0 complete (this document + `bench/` scripts). Nothing else is built yet.
**Host:** NVIDIA Jetson Orin Nano Super, 8 GB, NVMe, JetPack 6 assumed (verify with `bench/00_survey.sh`).
**Client:** Samsung S24, Android Chrome, over Tailscale. PWA only, QR only (no NFC).

The product spec (constraints, data model, pipeline, phasing) lives in the original build prompt and is
treated as fixed. This document records the *how*: the chosen stack, the mechanics that make the spec
work, and the risks. Model choices are from published specs and must be confirmed on-board with the
`bench/` scripts before Phase 2 commits to them.

---

## 1. Stack summary

| Layer | Choice | Why |
|---|---|---|
| Database | Postgres 16 + pgvector (`pgvector/pgvector:pg16` Docker image, arm64 exists) | Boring, one stateful service, vectors + relational in one place |
| Backend | Python 3.11, FastAPI + uvicorn, psycopg3, raw SQL (no ORM) | Inference pipeline is Python anyway; one language, one runtime |
| Migrations | Numbered SQL files (`db/migrations/001_….sql`) + ~30-line runner recording applied names in `schema_migrations`, run at app startup | Raw SQL is what you'll actually be able to read after six months; no Alembic |
| Async worker | Separate process; Postgres-as-queue: `SELECT … WHERE processing_status='pending' ORDER BY id FOR UPDATE SKIP LOCKED LIMIT 1`, 2–3 s poll; stale-claim requeue (`claimed_at < now() - '10 min'`) | The DB row is the durable job. No Redis/Celery/arq — no extra stateful service to rot |
| PWA | No-build vanilla JS + service worker (matches this repo's existing style) | Survives neglect; nothing to compile |
| HTTPS | `tailscale serve --bg https:443 http://localhost:8000` with MagicDNS + HTTPS certs enabled in the tailnet admin console | Real Let's Encrypt cert for `jetson.<tailnet>.ts.net` → genuine secure context (required for PWA install, camera, share_target). Self-signed on Android is fiddly and rejected |
| Embeddings | DINOv2 ViT-S/14 (384-d) primary; SigLIP-base alternate | Instance-level "same specific object" retrieval is DINOv2's design goal; CLIP-style text alignment is unneeded (the VLM does naming). Confirm with `bench/01_embed_bench.py` |
| VLM | Qwen2-VL-2B-Instruct Q4 GGUF via llama.cpp (CUDA build) primary; Florence-2-base fallback; Moondream2 only if both disappoint | Instruction-following → strict-JSON `{name, description, taxonomy_path}` proposals. Confirm with `bench/02_vlm_bench.py` |
| Deploy | docker-compose: `compose.yml` (x86 dev, CPU) + `compose.jetson.yml` override (`runtime: nvidia`, L4T base image); `restart: unless-stopped` | Self-healing after power cuts; dev/prod parity; no hand-managed venvs |
| Backups (Phase 4) | systemd timer (`Persistent=true`) → plain-format `pg_dump` → commit+push to private repo via deploy key. Photos rsync to USB, never GitHub | Diffable dumps; timers survive missed windows better than cron |
| QR labels | `segno` (pure Python, SVG out, error-correction level Q) + printable HTML sheet (`@page size: letter`, CSS grid for Avery 22806 1.5″ squares) | Square labels suit QR; plain paper + clear packing tape works too (level Q tolerates glare/damage) |

## 2. Capture flow mechanics (Phase 1)

**Deep link.** Each container gets an opaque 8-char base32 `qr_token` (a column, not the PK — survives
re-import, prevents enumeration, keeps codes low-density). Label encodes
`https://jetson.<tailnet>.ts.net/c/<token>`. The Samsung camera app scans the label and opens the
installed PWA at that route with the container preselected and the camera live — **no in-app scanner
needed for the primary flow**. In-app container switching: feature-detect `BarcodeDetector`
(Chrome/Android, ML Kit-backed) and fall back to jsQR (pure JS, canvas-based).

**Camera.** `getUserMedia` + `ImageCapture.takePhoto()` for full-res stills and a fast snap-snap-snap
loop; `<input type=file capture=environment>` kept as fallback (round-trips through the camera app —
slower but unbreakable).

**Share target.** Manifest:

```json
"share_target": {
  "action": "/share",
  "method": "POST",
  "enctype": "multipart/form-data",
  "params": { "files": [{ "name": "photos", "accept": ["image/*"] }] }
}
```

The service worker intercepts the POST in its `fetch` handler, reads `formData()`, writes blobs to
IndexedDB **before** responding `Response.redirect('/queued', 303)`. Never forward the POST straight
to the server — a share must succeed offline, and a SW killed mid-share must not silently drop a photo.
Shared photos arrive with no container: `container_id NULL` ("unsorted") is first-class in schema and
UI, with a later-assign flow.

**Offline queue.** IndexedDB (via the ~1 KB `idb` wrapper). Flush triggers, layered: one-shot
Background Sync registered after each enqueue; flush on app launch, `online`, and `visibilitychange`;
periodic retry while foregrounded. **Every flush is gated on a fast `GET /health` probe** — Android
"online" ≠ tailnet-reachable, and the common failure is Tailscale being off; the UI must say
"5 photos queued — is Tailscale on?". Call `navigator.storage.persist()` (granted to installed PWAs)
so the queue can't be evicted. Do not use Periodic Background Sync (engagement-gated, unreliable).

**Originals.** Raw photos land on NVMe under a content-addressed or date-tree path, never modified,
never downsampled. Thumbnails, if generated, are derived files alongside — originals are training data.

## 3. Inference pipeline (Phase 2)

Per the spec's two-threshold design. Implementation choices:

- **Runtime:** export the embedder to ONNX and run under onnxruntime (CUDA EP on Jetson, CPU EP for
  x86 dev — same model file both places). Skip the TensorRT EP initially: engine-cache/version churn
  is not worth it at 1 photo per 10 s. (The bench script uses PyTorch/transformers for simplicity;
  the production worker uses ONNX — re-measure once at conversion time.)
- **k-NN:** pgvector with **exact scan**. No HNSW/IVFFlat until it is measurably slow (thousands of
  embeddings is nothing; index tuning is where hobby projects die). Log **every** k-NN distance to a
  table so the auto-accept / new-item thresholds can be re-tuned from data — per-item accumulated
  embeddings drift as sightings accrue.
- **VLM:** lazy-load per new-item batch unless the survey shows ≥1.5 GB steady headroom; llama.cpp
  timing output gives tokens/s for free. Prompt demands strict JSON; validity rate is a benchmark metric.
- **RAM plan (8 GB shared CPU/GPU):** never run embedder and VLM concurrently (the worker is serial
  anyway); Postgres `shared_buffers=256MB`; boot headless (`systemctl set-default multi-user.target`,
  frees ~1 GB). The single biggest project risk is RAM contention — see §6.

## 4. Repository layout (target; only `bench/` and `docs/` exist after Phase 0)

```
inventory/
  compose.yml              # x86 dev: postgres+pgvector, app, worker (CPU)
  compose.jetson.yml       # override: runtime: nvidia, L4T base images
  Makefile                 # make dev / make deploy / make backup
  server/
    app/                   # FastAPI: routes, health, capture, containers, labels, review, export
    db/migrations/*.sql
    static/                # PWA: index, manifest.webmanifest, sw.js, app js
  worker/
    pipeline.py  embedders/  vlm/
  bench/                   # Phase 0 scripts (self-contained; run on the Jetson, paste output back)
  scripts/deploy.sh  scripts/backup.sh
  docs/PLAN.md  docs/OPEN_QUESTIONS.md
```

One-command deploy on the Jetson: `make deploy` = `docker compose -f compose.yml -f compose.jetson.yml up -d --build`.

## 5. Phasing (unchanged from spec, with gates)

- **Phase 0 (done):** this plan; `bench/00_survey.sh`, `01_embed_bench.py`, `02_vlm_bench.py`.
  *Gate for Phase 2:* run these on the board (MAXN + `jetson_clocks`, recorded in output) and confirm
  the model picks.
- **Phase 1:** schema + migrations, container CRUD + QR label sheet, PWA (deep link, camera, share
  target, offline queue), photo storage, bare item/container browser. No ML. Fully buildable and
  testable off-Jetson via `compose.yml`.
- **Phase 2:** ONNX embedder, k-NN thresholds, VLM proposals, taxonomy growth, review queue UI with
  daily cap, backfill of Phase 1 photos.
- **Phase 3:** `stock_events`, scale OCR (note: seven-segment displays defeat classic OCR; try the
  VLM itself reading the number first), formula repo parser + ~90-item materials seeding
  (see the prior formula survey: Pending/`tentative` rows must not seed as owned; "Orris Butter
  (15% Irones)" is a content spec, not a dilution; "Fir balsam absolute (56%)" is ambiguous — ask),
  `made`/`drafted` distinction.
- **Phase 4:** scoped export, nightly pg_dump→GitHub, deploy/re-deploy README.

## 6. Risks

1. **RAM contention** (top risk): embedder + VLM + Postgres + OS in 8 GB shared. Mitigations in §3;
   survey must report free RAM, and benchmarks peak RSS.
2. **Power mode:** advertised Orin Nano Super performance requires MAXN (25 W) + `jetson_clocks`;
   any benchmark that doesn't record these is meaningless.
3. **share_target context loss** and **SW mid-share kill** — handled by design in §2.
4. **Background Sync fires on connectivity, not tailnet reachability** — health-probe gate in §2.
5. **IndexedDB eviction** — `navigator.storage.persist()` + queue status visible in UI.
6. **L4T Docker images are 8–10 GB** — NVMe absorbs it; pin image digests.
7. **tailscale cert renewal** requires tailscaled healthy; a dead cert breaks the PWA silently.
   Surface cert expiry on the app's health page.
8. **Moondream2 GGUF support is historically spotty** in llama.cpp — hence Qwen2-VL-2B primary.
