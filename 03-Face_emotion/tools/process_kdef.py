#!/usr/bin/env python3
"""Cut KDEF frontal faces to the ERP CORE N170 face format.

ERP CORE faces: 184 x 210 px RGB bitmap, uniform background RGB (205,205,205),
face-only oval (no hair/ears/neck), oval bbox about x 21-161 and y 11-197,
face-region luminance mean ~105.7 with very low spread across images.

Steps per KDEF image:
1. 68-point landmarks (OpenCV LBF facemark).
2. Rotate so the eyes are level.
3. Face oval = jaw contour (points 0-16) + a half-ellipse forehead arc placed
   relative to the eye line and face width.
4. Scale so the oval width equals the ERP CORE mean width; center it in the
   same bbox position as the originals.
5. Per-channel affine colour match inside the oval to the ERP CORE face mean
   and SD, so mean luminance, contrast and skin tone match the originals.
"""
import argparse, json, sys
from pathlib import Path
import cv2
import numpy as np
from PIL import Image

W, H = 184, 210
BG = 205
FOREHEAD_RATIO = 0.50   # oval top above the eye line, as a fraction of face width (tuned so oval height matches ERP CORE)
INSET = 0.97            # shrink the oval slightly to stay clear of hair and background


def original_stats(face_dir: Path, exclude=("back_59.bmp", "back_60.bmp", "back_61.bmp")):
    boxes, means, sds, lums = [], [], [], []
    for f in sorted(face_dir.glob("*.bmp")):
        if f.name in exclude:
            continue
        a = np.asarray(Image.open(f).convert("RGB")).astype(float)
        mask = np.abs(a - BG).max(2) > 3
        ys, xs = np.where(mask)
        boxes.append((xs.min(), xs.max(), ys.min(), ys.max()))
        means.append(a[mask].mean(0))
        lums.append((0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2])[mask].mean())
        sds.append(a[mask].std(0))
    b = np.mean(boxes, 0)
    return dict(box=b.tolist(), mean=np.mean(means, 0).tolist(), sd=np.mean(sds, 0).tolist(), lum_mean=float(np.mean(lums)))


def landmarks(img_bgr, facemark, cascade):
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    faces = cascade.detectMultiScale(gray, 1.1, 5, minSize=(150, 150))
    if len(faces) == 0:
        raise RuntimeError("no face detected")
    face = max(faces, key=lambda r: r[2] * r[3])
    ok, pts = facemark.fit(gray, np.array([face]))
    if not ok:
        raise RuntimeError("landmark fit failed")
    return np.asarray(pts[0], dtype=float).reshape(-1, 2)


def oval_polygon(p):
    """Jaw contour plus a forehead arc whose height is tied to the eye line and
    face width, so raised or lowered brows (fear vs anger) do not change the cut."""
    jaw = p[0:17]
    eye_y = (p[36:42, 1].mean() + p[42:48, 1].mean()) / 2
    cx, cy = (p[0] + p[16]) / 2
    width = np.linalg.norm(p[16] - p[0])
    rx = width / 2 * 0.90
    top = eye_y - FOREHEAD_RATIO * width
    ry = cy - top
    t = np.linspace(0, np.pi, 40)[1:-1]
    arc = np.stack([cx + rx * np.cos(t), cy - ry * np.sin(t)], 1)  # from pt16 side to pt0 side
    poly = np.vstack([jaw, arc])
    # convex hull smooths the join between the jaw contour and the forehead arc
    poly = cv2.convexHull(poly.astype(np.float32)).reshape(-1, 2).astype(float)
    c = poly.mean(0)
    return (poly - c) * INSET + c


def process(path: Path, stats, facemark, cascade):
    bgr = cv2.imread(str(path))
    p = landmarks(bgr, facemark, cascade)
    le, re_ = p[36:42].mean(0), p[42:48].mean(0)
    ang = np.degrees(np.arctan2(re_[1] - le[1], re_[0] - le[0]))
    center = tuple(((le + re_) / 2).tolist())
    M = cv2.getRotationMatrix2D(center, ang, 1.0)
    bgr = cv2.warpAffine(bgr, M, (bgr.shape[1], bgr.shape[0]), flags=cv2.INTER_CUBIC,
                         borderMode=cv2.BORDER_REPLICATE)
    p = (np.hstack([p, np.ones((68, 1))]) @ M.T)
    poly = oval_polygon(p)

    x0, x1, y0, y1 = stats["box"]
    target_w = x1 - x0
    s = target_w / (poly[:, 0].max() - poly[:, 0].min())
    pc = np.array([(poly[:, 0].max() + poly[:, 0].min()) / 2, (poly[:, 1].max() + poly[:, 1].min()) / 2])
    tc = np.array([(x0 + x1) / 2, (y0 + y1) / 2])
    A = np.array([[s, 0, tc[0] - s * pc[0]], [0, s, tc[1] - s * pc[1]]])
    small = cv2.warpAffine(bgr, A, (W, H), flags=cv2.INTER_AREA)
    poly_t = poly * s + (tc - s * pc)
    height = poly_t[:, 1].max() - poly_t[:, 1].min()

    # Anti-aliased mask (4x supersample), hard-ish edge like the originals.
    m4 = np.zeros((H * 4, W * 4), np.uint8)
    cv2.fillPoly(m4, [np.round(poly_t * 4).astype(np.int32)], 255, lineType=cv2.LINE_AA)
    alpha = cv2.resize(m4, (W, H), interpolation=cv2.INTER_AREA).astype(float) / 255
    inside = alpha > 0.99

    rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB).astype(float)
    for c in range(3):
        v = rgb[..., c][inside]
        rgb[..., c] = (rgb[..., c] - v.mean()) / v.std() * stats["sd"][c] + stats["mean"][c]
    # Exact mean-luminance match, measured the same way as for the originals
    # (all non-background pixels, edge pixels included).
    def composite(x):
        o = np.clip(x, 0, 255) * alpha[..., None] + BG * (1 - alpha[..., None])
        return np.round(o).astype(np.uint8)
    for _ in range(5):
        out = composite(rgb)
        o = out.astype(float)
        m = np.abs(o - BG).max(2) > 3
        lum = (0.299 * o[..., 0] + 0.587 * o[..., 1] + 0.114 * o[..., 2])[m].mean()
        rgb += (stats["lum_mean"] - lum)
    out = composite(rgb)
    return out, dict(rotation_deg=round(float(ang), 2), scale=round(float(s), 4),
                     oval_height_px=round(float(height), 1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--orig-faces", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("images", nargs="+")
    a = ap.parse_args()
    stats = original_stats(Path(a.orig_faces))
    fm = cv2.face.createFacemarkLBF(); fm.loadModel(a.model)
    cas = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    log = {"erpcore_stats": stats, "images": {}}
    for f in a.images:
        f = Path(f)
        try:
            img, info = process(f, stats, fm, cas)
        except Exception as e:
            print(f.name, "FAILED", e, file=sys.stderr); continue
        name = f"KDEF_{f.stem}.bmp"
        Image.fromarray(img).save(out / name)
        log["images"][name] = {"source": f.name, **info}
    (out / "processing_log.json").write_text(json.dumps(log, indent=2))


if __name__ == "__main__":
    main()
