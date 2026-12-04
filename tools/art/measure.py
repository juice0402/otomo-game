"""新しい絵を組みこむ前に測る道具（結果を見て chars/<場面>/art.json や scene.json に書く）。

使い方:
  python3 tools/art/measure.py face <元の絵の名前> [--cfg chars/ch01/art.json] [--out /tmp/measure]
      表情の絵（art/source/<名前>.png）が KV からどれだけずれているかを、眉・鼻・くちびる・目の下まぶたごとに測る。
      目じり・目がしらを読むための方眼つきアップ（KV と表情の絵を左右に）を --out に書く。
      → 口は「くちびる」の量を shift に。目は方眼で目じり・目がしらを読んで eyes_in_src に（下の「目の案」が出発点）
  python3 tools/art/measure.py grid <元の絵の名前> <x0> <y0> <x1> <y1> [--out /tmp/measure]
      好きな所の方眼つきアップ（新しいキャラの KV で、目じり・目がしら・口の角を読むとき）
  python3 tools/art/measure.py night <x0> <y0> <x1> <y1> [--layer room|window]
      その四角の中の、夜の絵と昼の絵の明るさの比（色ごと）。粒の夜の倍率（scene.json の fx の night）を決めるのに使う
くわしくは docs/art-pipeline.md
"""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

from lib import ROOT, WEB, load


def line_map(a):
    """線（まわりより暗い所）の強さ。色や明るさのちがいに引っぱられにくい"""
    g = a.mean(2)
    return ndimage.gaussian_filter(np.clip(ndimage.gaussian_filter(g, 4) - g - 4, 0, None), 1.0)


def best_shift(K, B, box, R=10):
    """box（x0, y0, x1, y1）の中で、B をどれだけ動かすと K に重なるか（右・下・よくなった割合）。1px で探して 0.25px で仕上げる"""
    x0, y0, x1, y1 = box
    m = R + 3
    k = K[y0:y1, x0:x1]
    Bp = np.pad(B, m, mode="edge")  # 絵のはしに付いた四角でも切れないように（12/3 窓の外の目印）
    sub = Bp[y0:y1 + 2 * m, x0:x1 + 2 * m]

    def err(dx, dy):
        s = ndimage.shift(sub, (dy, dx), order=1)[m:m + (y1 - y0), m:m + (x1 - x0)]
        return ((k - s) ** 2).mean()

    e0 = err(0, 0)
    best = min((err(dx, dy), dx, dy) for dy in range(-R, R + 1) for dx in range(-R, R + 1))
    _, bx, by = best
    fine = min((err(dx, dy), dx, dy) for dy in np.arange(by - 1, by + 1.01, 0.25) for dx in np.arange(bx - 1, bx + 1.01, 0.25))
    return float(fine[1]), float(fine[2]), 1 - fine[0] / max(e0, 1e-9)


def font(size):
    for f in ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", "/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc"):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            pass
    return ImageFont.load_default()


def grid(img, box, k=6):
    """方眼つきのアップ（5px ごとに線・10px ごとに数）"""
    x0, y0, x1, y1 = box
    im = Image.fromarray(np.clip(img[y0:y1, x0:x1], 0, 255).astype(np.uint8)).resize(((x1 - x0) * k, (y1 - y0) * k), Image.LANCZOS)
    d, F = ImageDraw.Draw(im), font(14)
    for x in range(x0 - x0 % 5 + 5, x1, 5):
        X = (x - x0) * k
        d.line([(X, 0), (X, im.size[1])], fill=(255, 0, 180) if x % 10 == 0 else (0, 140, 255), width=1)
        if x % 10 == 0:
            d.text((X + 2, 2), str(x), font=F, fill=(255, 0, 180))
    for y in range(y0 - y0 % 5 + 5, y1, 5):
        Y = (y - y0) * k
        d.line([(0, Y), (im.size[0], Y)], fill=(255, 0, 180) if y % 10 == 0 else (0, 140, 255), width=1)
        if y % 10 == 0:
            d.text((2, Y + 2), str(y), font=F, fill=(255, 0, 180))
    return im


def face(args):
    cfg = json.loads(Path(args.cfg).read_text(encoding="utf-8"))
    F = cfg["face"]
    kv, src = load(cfg["kv"]), load(args.src)
    K, B = line_map(kv), line_map(src)
    eyes = {"左目": F["eyes"]["left"], "右目": F["eyes"]["right"]}
    (mx0, my0), (mx1, my1) = F["mouth"]
    boxes = {}
    for name, ((ax, ay), (bx, by)) in eyes.items():
        cx, cy = (ax + bx) / 2, (ay + by) / 2
        lo, hi = int(min(ax, bx)) - 4, int(max(ax, bx)) + 4
        boxes[f"{name}の眉"] = (lo, int(cy - 42), hi, int(cy - 20))
        boxes[f"{name}の下まぶた・目じり"] = (lo, int(cy), hi, int(cy + 22))
    inner = sorted([F["eyes"]["left"][1][0], F["eyes"]["right"][0][0]])
    eye_y = max(p[1] for e in eyes.values() for p in e)
    boxes["鼻"] = (int(inner[0] + 20), int(eye_y + 10), int(inner[1] - 5), int(min(my0, my1) - 12))
    boxes["くちびる"] = (int(min(mx0, mx1) - 8), int(min(my0, my1) - 8), int(max(mx0, mx1) + 8), int(max(my0, my1) + 14))

    print(f"{args.src} を KV に重ねるのに動かす量（右が＋・下が＋）。「よくなる」が低い所（70% より下）は、もうそろっているか、描きなおされていてくらべられない所")
    res = {}
    for name, box in boxes.items():
        dx, dy, gain = best_shift(K, B, box)
        res[name] = (dx, dy, gain)
        print(f"  {name:<12} 右 {dx:+6.2f}  下 {dy:+6.2f}  （よくなる {gain:4.0%}）")
    print("口の案（shift）:", [round(res["くちびる"][0], 2), round(res["くちびる"][1], 2)])
    print("目の案（eyes_in_src・下まぶたの量で KV の目じり・目がしらを逆にうつしただけ。方眼で読んでなおす）:")
    for name, pts in eyes.items():
        dx, dy, _ = res[f"{name}の下まぶた・目じり"]
        print(f"  {name}: {[[round(x - dx, 1), round(y - dy, 1)] for x, y in pts]}")

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for name, ((ax, ay), (bx, by)) in eyes.items():
        dx, dy, _ = res[f"{name}の下まぶた・目じり"]
        bk = (int(min(ax, bx) - 12), int(min(ay, by) - 30), int(max(ax, bx) + 14), int(max(ay, by) + 25))
        bs = (bk[0] - round(dx), bk[1] - round(dy), bk[2] - round(dx), bk[3] - round(dy))  # 表情の絵は、ずれた先を見せる
        a, b = grid(kv, bk), grid(src, bs)
        sheet = Image.new("RGB", (a.size[0] + b.size[0] + 10, max(a.size[1], b.size[1])), "white")
        sheet.paste(a, (0, 0))
        sheet.paste(b, (a.size[0] + 10, 0))
        p = out / f"{args.src}_{'L' if name == '左目' else 'R'}.png"
        sheet.save(p)
        print("方眼（左 KV・右 表情の絵）:", p)


def night(args):
    """四角の中の夜／昼の明るさの比（色ごとの中央値）。部屋は透けていない所、窓はガラスの所だけ"""
    x0, y0, x1, y1 = args.box
    rgba = lambda n: np.asarray(Image.open(WEB / f"{n}.webp").convert("RGBA")).astype(float)
    layers = json.loads((ROOT / "art" / "layers" / "layers.json").read_text(encoding="utf-8"))["layers"]
    day_room = next(k for k in layers if k.endswith("_ROOM_DAY"))
    rd = rgba(day_room)
    area = np.zeros(rd.shape[:2], bool)
    area[y0:y1, x0:x1] = True
    if args.layer == "window":
        day, nite = next(k for k in layers if "_WINDOW_" in k and not k.endswith("_NIGHT")), next(k for k in layers if k.endswith("_WINDOW_NIGHT"))
        area &= rd[..., 3] < 10
    else:
        day, nite = day_room, next(k for k in layers if k.endswith("_ROOM_NIGHT"))
        area &= rd[..., 3] > 250
    def full(k):  # 窓の外の層はガラスの外わくだけ（12/3）→ 部屋と同じ大きさに置きなおす
        im = rgba(k)
        if im.shape[:2] == rd.shape[:2]:
            return im
        x, y, w, h = layers[k]["anchor"]
        if im.shape[:2] != (h, w):  # 窓の外は小さく書き出してある（12/5・lib.export_web の lo）
            im = np.asarray(Image.fromarray(im.astype(np.uint8)).resize((w, h), Image.BILINEAR)).astype(float)
        out = np.zeros(rd.shape)
        out[y:y + h, x:x + w] = im
        return out
    d, n = full(day)[..., :3][area], full(nite)[..., :3][area]
    r = np.median(n, 0) / np.maximum(np.median(d, 0), 1)
    print(f"{args.layer} の夜/昼（{int(area.sum())} 点）: {[round(float(v), 2) for v in r]}  昼 {np.median(d, 0).round(0)} → 夜 {np.median(n, 0).round(0)}")


def grid_cmd(args):
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    p = out / f"{args.src}_{'_'.join(map(str, args.box))}.png"
    grid(load(args.src), tuple(args.box)).save(p)
    print("方眼:", p)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    f = sp.add_parser("face")
    f.add_argument("src")
    f.add_argument("--cfg", default=str(ROOT / "chars" / "ch01" / "art.json"))
    f.add_argument("--out", default="/tmp/measure")
    g = sp.add_parser("grid")
    g.add_argument("src")
    g.add_argument("box", type=int, nargs=4)
    g.add_argument("--out", default="/tmp/measure")
    nt = sp.add_parser("night")
    nt.add_argument("box", type=int, nargs=4)
    nt.add_argument("--layer", choices=["room", "window"], default="room")
    a = ap.parse_args()
    {"face": face, "grid": grid_cmd, "night": night}[a.cmd](a)
