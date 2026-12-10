"""Where the people are in a still: face boxes and body boxes, so a composition never covers or crops them.

  faces   OpenCV Haar cascades (frontal + profile), padded 20 %
  bodies  U2-Net saliency (~/.u2net/u2net.onnx, the rembg model) thresholded, one box per large blob
  KEEP    boxes added by hand for what the detectors miss; DROP the false faces (a mug, a hand); both checked on the overlay

Boxes are fractions of the image (x, y, w, h). Results are cached in assets/subjects.json.
Usage: python research/library_guide/subjects.py [--overlay DIR]   (overlay: one PNG per still with the boxes drawn)
"""
import json, sys, pathlib
import numpy as np
import cv2

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "assets" / "subjects.json"
# what the detectors miss, by eye: {still: {"faces": [...], "bodies": [...]}} in fractions
KEEP = {}
# what the detectors take for a face but is not (a mug, a hand), by index in the cached list, checked on the overlay
DROP = {"f_t05_09.png": [1], "f_t09_07.png": [1], "dana_t05a.png": [1]}


def faces(img):
    g = cv2.equalizeHist(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)); H, W = g.shape; out = []
    for name in ("haarcascade_frontalface_default.xml", "haarcascade_profileface.xml"):
        det = cv2.CascadeClassifier(cv2.data.haarcascades + name)
        for flip in (False, True) if "profile" in name else (False,):
            gg = cv2.flip(g, 1) if flip else g
            for x, y, w, h in det.detectMultiScale(gg, 1.1, 8, minSize=(int(H * .06), int(H * .06))):
                if flip: x = W - x - w
                p = .2; out.append([(x - w * p) / W, (y - h * p) / H, w * (1 + 2 * p) / W, h * (1 + 2 * p) / H])
    keep = []   # merge overlaps
    for b in sorted(out, key=lambda b: -b[2]):
        if all(inter(b, k) < .3 * b[2] * b[3] for k in keep): keep.append(b)
    return keep


def bodies(img):
    net = cv2.dnn.readNetFromONNX(str(pathlib.Path.home() / ".u2net" / "u2net.onnx"))
    x = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2RGB), (320, 320)).astype(np.float32) / 255
    x = (x - [.485, .456, .406]) / [.229, .224, .225]
    net.setInput(x.transpose(2, 0, 1)[None].astype(np.float32)); m = net.forward()[0, 0]
    m = (m - m.min()) / (m.max() - m.min() + 1e-6)
    n, lab, st, _ = cv2.connectedComponentsWithStats((m > .5).astype(np.uint8))
    return [[s[0] / 320, s[1] / 320, s[2] / 320, s[3] / 320] for s in st[1:] if s[4] > 320 * 320 * .02]


def inter(a, b):
    return max(0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])) * max(0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))


def subjects(path):
    """The cached boxes of one still (computed on first use)."""
    db = json.loads(OUT.read_text()) if OUT.exists() else {}
    k = pathlib.Path(path).name
    if k not in db:
        img = cv2.imread(str(path)); db[k] = {"faces": faces(img), "bodies": bodies(img)}
        OUT.write_text(json.dumps(db, indent=1))
    d = db[k]; e = KEEP.get(k, {}); f = [b for i, b in enumerate(d["faces"]) if i not in DROP.get(k, [])]
    return {"faces": f + e.get("faces", []), "bodies": d["bodies"] + e.get("bodies", [])}


if __name__ == "__main__":
    ov = pathlib.Path(sys.argv[sys.argv.index("--overlay") + 1]) if "--overlay" in sys.argv else None
    for p in sorted((HERE / "assets" / "plates").glob("*.png")):
        s = subjects(p); print(p.name, len(s["faces"]), "faces", len(s["bodies"]), "bodies")
        if ov:
            img = cv2.imread(str(p)); H, W = img.shape[:2]
            for col, key in (((0, 0, 255), "faces"), ((0, 255, 0), "bodies")):
                for x, y, w, h in s[key]: cv2.rectangle(img, (int(x * W), int(y * H)), (int((x + w) * W), int((y + h) * H)), col, 4)
            cv2.imwrite(str(ov / p.name), cv2.resize(img, (800, 450)))
