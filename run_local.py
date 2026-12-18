"""
Lance tout le pipeline en local (équivalent du job Databricks).
Prérequis : pip install -r requirements.txt  (+ Java 8/11/17 ; sous Windows, WSL est recommandé).

    python run_local.py            # tout
    python run_local.py 02 03      # seulement certaines étapes
"""
import glob
import os
import runpy
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)

steps = sorted(glob.glob(os.path.join(ROOT, "notebooks", "0*.py")))
if len(sys.argv) > 1:
    steps = [s for s in steps if os.path.basename(s)[:2] in sys.argv[1:]]

for nb in steps:
    print(f"\n{'=' * 70}\n▶ {os.path.basename(nb)}\n{'=' * 70}")
    t0 = time.time()
    runpy.run_path(nb, run_name="__main__")
    print(f"✔ {os.path.basename(nb)} en {time.time() - t0:.1f}s")
