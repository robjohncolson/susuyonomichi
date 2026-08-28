# Open Questions (defaults proposed; none block Phase 1)

1. **Label stock.** Default assumed: Avery 22806 (1.5″ square, letter sheet). Plain paper + scissors +
   clear packing tape also works (QR at error-correction level Q). Say if you have different stock or
   a label printer.

2. **VLM residency.** Keep the VLM loaded (faster proposals) vs lazy-load per new-item batch (frees
   ~2 GB). Decided by `bench/` results: resident only if steady free RAM ≥ 1.5 GB with everything
   else running.

3. **Threshold starting values.** Proposed cosine similarity: ≥ 0.85 auto-sighting, ≤ 0.60 new item,
   between → review queue. All k-NN distances are logged from day one so these get re-tuned from real
   data, not vibes.

4. **Backup destination.** Nightly `pg_dump` to a **new** private repo (proposed) vs this repo.
   A separate repo keeps large dump history out of the project's clone.

5. **Repo split.** `inventory/` lives in `susuyonomichi` for now. Split into its own repo when Phase 1
   lands, or never — the one-command deploy doesn't care. Your call, any time.

6. **Review daily cap.** Spec default 10/day. Confirm or adjust once real photo volume is known.

7. **Jetson verification timing.** Stack was chosen from published specs. Run `bench/00_survey.sh`
   (and ideally both benchmarks) on the board **before Phase 2 starts**; Phase 1 needs nothing from
   the board except Docker + Tailscale.
