"""Vertical-friendly snap: python research/video_prompts/snap_v.py templates/x.html out.jpg t1 t2 ...  (keeps the aspect ratio)"""
import io, os, sys
from PIL import Image
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__))
src = sys.argv[1] if os.path.exists(sys.argv[1]) else os.path.join(HERE, sys.argv[1]); src = os.path.abspath(src)
out, times = sys.argv[2], [float(x) for x in sys.argv[3:]]
with sync_playwright() as p:
    b = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--allow-file-access-from-files"])
    pg = b.new_page(viewport={"width": 1920, "height": 1080}); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("file:///" + src.replace("\\", "/") + "?render"); pg.wait_for_function("window.MDNA_READY === true", timeout=30000)
    info = pg.evaluate("MDNA.info()"); pg.set_viewport_size({"width": info["w"], "height": info["h"]})
    shots = []
    for t in times:
        pg.evaluate("t => MDNA.frame(t)", t)
        shots.append(Image.open(io.BytesIO(pg.locator("#stage").screenshot(type="png"))).convert("RGB"))
    b.close()
if errs: print("ERRORS", errs)
w = 300; h = int(w * info["h"] / info["w"]); sheet = Image.new("RGB", (w * len(shots), h))
for i, s in enumerate(shots): sheet.paste(s.resize((w, h)), (i * w, 0))
sheet.save(out, quality=88); print("ok", sheet.size)
