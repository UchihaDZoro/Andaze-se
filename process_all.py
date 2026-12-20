"""Batch-process videos: python process_all.py "uploads/a.mp4" "uploads/b.mp4" ...
Each stage is cached, so re-running only does what is missing."""
import sys
import time
import traceback
from pathlib import Path

import agent
import recipe_pdf

for arg in sys.argv[1:]:
    v = Path(arg)
    t0 = time.time()
    print(f"\n=== {v.name}", flush=True)
    try:
        out, r = agent.run(v)
        recipe_pdf.build_pdf(out, r)
        print(f"OK {v.name}: {r['title']} | {len(r['ingredients'])} ingredients, {len(r['steps'])} steps,"
              f" {len(r['vague_moments'])} decoded | {time.time() - t0:.0f}s -> {out.name}", flush=True)
    except Exception:
        print(f"FAIL {v.name}\n{traceback.format_exc()[-1500:]}", flush=True)
