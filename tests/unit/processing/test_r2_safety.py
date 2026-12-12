"""Seguretat de R2: fusió, pas de màscares, segmentació i QC no escriuen al disc ni obren la xarxa (secció 13).

El test oficial de no escriptura de tot el pipeline és de R1 (`tests/security/`); aquest cobreix R2.
"""

from __future__ import annotations

import os
import subprocess
import sys
import textwrap
from pathlib import Path

ARREL = Path(__file__).resolve().parents[3]


def test_r2_pipeline_neither_writes_nor_uses_network():
    codi = textwrap.dedent(
        """
        import sys
        import numpy as np
        sys.path.insert(0, "tests/unit/processing")
        from r2_helpers import Block, make_stations
        from muscledecode.processing.preproc import body_mask, fuse_stations, mask_to_geometry, n4_bias_field, resample_nearest
        from muscledecode.processing.qc import run_qc
        from muscledecode.processing.segmentation import ExpertImportSegmenter
        st, (img, masks, truth) = make_stations([Block(0, 6), Block(4, 6, gain=1.2)], sigma=0.02)

        def hook(event, args):
            if event == "open" and len(args) > 1 and isinstance(args[1], str) and any(c in args[1] for c in "wax+"):
                raise RuntimeError(f"escriptura prohibida: {args[0]}")
            if event in ("socket.connect", "socket.bind"):
                raise RuntimeError("xarxa prohibida")
            if event in ("os.mkdir", "os.remove", "os.rename", "shutil.rmtree"):
                raise RuntimeError(f"operació de fitxers prohibida: {event}")

        sys.addaudithook(hook)  # després dels imports (pycache) i del fantoma
        fv = fuse_stations(st, weighted=True)
        n4_bias_field(fv.volume, body_mask(fv.volume) & np.isfinite(fv.volume.data))
        g, shape = fv.volume.geometry, fv.volume.data.shape
        ms = {k: mask_to_geometry(m, g, shape) for k, m in masks.items()}
        fem = resample_nearest(truth["referencies"]["femur"], img.geometry, g, shape, fill=False)
        run_qc([s.series for s in st], {s.series.series_uid: s for s in st}, fv, ms, referencies={"femur": fem})
        seg = ExpertImportSegmenter().segment(fv.volume, {
            "anotacions": masks, "referencies": truth["referencies"], "geometria_referencies": img.geometry})
        run_qc([s.series for s in st], {s.series.series_uid: s for s in st}, fv, seg.masks, referencies=seg.referencies)
        print("OK")
        """
    )
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    r = subprocess.run([sys.executable, "-c", codi], cwd=ARREL, capture_output=True, text=True, env=env, timeout=300)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip().endswith("OK")
