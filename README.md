# GitHub Parallel Rendering

Render videos from Python code in parallel on GitHub Actions. The workflow
splits your video's frame range across a matrix of GitHub-hosted runners —
each job renders one chunk on its own CPUs — then a stitch job joins the
segments into one MP4 with stream copy (no re-encode).

## Install (2 minutes)

1. Create a GitHub repository. **Public is recommended**: standard runners
   are free and unlimited there, and each Linux runner gets 4 vCPU / 16 GB.
   Private repos get 2 vCPU / 8 GB and billed minutes ($0.006/min).
2. Put these files at the repo root (this folder is already laid out):
   - `01_pillow_ffmpeg.py` — draws each frame (`make_frame()` is the part you customize)
   - `05_parallel_render.py` — parallel/chunk renderer used by the workflow
   - `06_benchmark_my_machine.py` — optional: benchmark your own laptop against this
   - `requirements.txt`
   - `.github/workflows/render-parallel.yml`
3. Push to GitHub.

## Run a render

1. Open the repo's **Actions** tab → **Render video (parallel)** → **Run workflow**.
2. Set the inputs:
   - `total_frames` — frames to render (30 fps, so 180 = 6s, 1800 = 60s, 9000 = 5 min)
   - `workers` — parallel chunk jobs. 10–20 is the sweet spot; the workflow caps at 50.
3. When the **stitch** job finishes, download the **`final-video`** artifact (`final.mp4`).

The default run (180 frames, 4 workers) is a fast smoke test. For real
renders, expect a few minutes of fixed overhead (queue, setup, stitch,
download) on top of the parallel render time — this setup wins on longer
renders and batches, while short clips are faster on your own machine.

## Make it your video

Edit `make_frame(i, total_frames)` in `01_pillow_ffmpeg.py`: it receives the
frame index and total, and returns a Pillow image. Everything else — chunking,
encoding (H.264, CRF 18), GOP-aligned segments, stream-copy stitching — is
handled for you. Resolution/fps live at the top of the same file (`W`, `H`, `FPS`).

Add audio after rendering, locally or as an extra workflow step:

```bash
ffmpeg -i final.mp4 -i voice.mp3 -c:v copy -c:a aac -shortest with-audio.mp4
```

## Run locally instead

```bash
pip install -r requirements.txt   # plus ffmpeg on PATH
python 05_parallel_render.py --workers 4 --frames 1800
python 06_benchmark_my_machine.py --quick   # compare your machine vs GitHub
```

On an Intel laptop with Quick Sync, `--encoder qsv` offloads encoding to the
GPU: `python 05_parallel_render.py --workers 6 --frames 1800 --encoder qsv`.
GitHub runners have no GPU, so the workflow always uses software x264.

## How it works

1. **plan** — splits `[0, total_frames)` into contiguous, near-equal chunks.
2. **render-chunk** (matrix, `fail-fast: false`) — each job checks out the
   repo, installs FFmpeg + Pillow, renders its chunk with
   `05_parallel_render.py --chunk-start … --chunk-end …`, and uploads its segment.
3. **stitch** — downloads all segments, joins them with the FFmpeg concat
   demuxer (`-c copy`), verifies frame count/duration, uploads `final.mp4`.

Segments use aligned GOPs (`-g 30 -sc_threshold 0`) so the stream-copy join
is seamless at chunk boundaries.

## Limits & tips

- Keep `workers` under 50; beyond that, runner availability and HTTP limits
  erase the gains (measured in the Remotion-Matrix-Renderer benchmarks this
  pattern is based on: 9,000 frames in 31m22s at 1 worker → 5m7s at 20).
- Each job has GitHub's 6-hour limit and 14 GB disk; segment artifacts are
  kept for 1 day.
- Rendering many *different* videos? Parallelize per video instead: one
  matrix job per video, each rendering a whole file.
- Using Remotion instead of Python? Swap the chunk command for
  `npx remotion render MyComp seg.mp4 --frames=<start>-<end>`, or call the
  ready-made reusable workflow from
  [yuvraj108c/Remotion-Matrix-Renderer](https://github.com/yuvraj108c/Remotion-Matrix-Renderer).

## Troubleshooting

- **Workflow doesn't appear:** the file must be at `.github/workflows/render-parallel.yml` on the default branch.
- **A chunk job failed:** open its log — FFmpeg errors are surfaced directly. Re-running the workflow re-renders all chunks.
- **Final video shorter than expected:** check the stitch job's ffprobe output; chunk ranges are printed in each render job's name.
