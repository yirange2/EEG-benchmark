#!/usr/bin/env python3
"""Rebuild stimuli/faces_fear and stimuli/faces_anger from a local KDEF copy.

KDEF images may not be redistributed, so they are not stored in git. Obtain
KDEF (https://kdef.se), then run from the repository root:

    pip install opencv-contrib-python-headless numpy pillow
    curl -L -o lbfmodel.yaml https://raw.githubusercontent.com/kurnianggoro/GSOC2017/master/data/lbfmodel.yaml
    python 03-Face_emotion/tools/build_kdef_stimuli.py --kdef KDEF_and_AKDEF/KDEF --model lbfmodel.yaml
"""
import argparse
import json
import sys
from pathlib import Path

import cv2
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import process_kdef  # noqa: E402

TASK_DIR = Path(__file__).resolve().parents[1]
FEAR = ["AF01AFS", "AF02AFS", "AF06AFS", "AF07AFS", "AF11AFS",
        "AM01AFS", "AM05AFS", "AM06AFS", "AM09AFS", "AM10AFS"]
ANGER = ["AF14ANS", "AF19ANS", "AF20ANS", "AF22ANS", "AF24ANS",
         "AM13ANS", "AM14ANS", "AM17ANS", "AM20ANS", "AM24ANS"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kdef", required=True, help="KDEF folder containing AF01/, AM01/, ...")
    ap.add_argument("--model", required=True, help="OpenCV LBF facemark model (lbfmodel.yaml)")
    a = ap.parse_args()

    stats = process_kdef.original_stats(TASK_DIR.parent / "03-Face" / "stimuli" / "faces")
    fm = cv2.face.createFacemarkLBF()
    fm.loadModel(a.model)
    cas = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    log = {"erpcore_stats": stats, "images": {}}
    for folder, names in (("faces_fear", FEAR), ("faces_anger", ANGER)):
        out = TASK_DIR / "stimuli" / folder
        out.mkdir(parents=True, exist_ok=True)
        for stem in names:
            src = Path(a.kdef) / stem[:4] / f"{stem}.JPG"
            img, info = process_kdef.process(src, stats, fm, cas)
            name = f"KDEF_{stem}.bmp"
            Image.fromarray(img).save(out / name)
            log["images"][name] = {"source": src.name, "folder": folder, **info}
            print("wrote", out / name)
    (TASK_DIR / "tools" / "kdef_processing_log.json").write_text(json.dumps(log, indent=2) + "\n")


if __name__ == "__main__":
    main()
