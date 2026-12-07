"""人だけを描きなおしたキャラの完成画面（KV）を、承認した KV の部屋の上に合成して作る。

使い方：python3 tools/art/compose_kv.py <承認した KV> <部屋だけの絵> <前の人だけ（a+b で何人でも）> <新しい人だけ> <出す名前> [点:行]
  例：python3 tools/art/compose_kv.py ch03-spring-kv-b4 bg03-room-day ch03-read-base ch03-read-base-3 ch03-spring-kv-b5
      python3 tools/art/compose_kv.py ch03-spring-kv-b6 bg03-room-day ch03-read-base-4b+ch03-read-base-4bc ch03-read-base-4bd ch03-spring-kv-b7 40:520
  7つめ＝小物の絵（a+b）：その所は KV のまま
  [点:行]＝新しい人のまわりその点まで（その行より上）も部屋の絵にする。前の KV の髪のなごり（半分すけた毛）が髪のまわりに残っていたとき

なぜ：make_layers.py は「人の形は Codex の人だけの絵、色は KV」で人の層を作る。
12/4 あおい：KV（B4）はしおりの完成画面から作ったので顔と髪がしおりのまま → 人だけの絵だけ設定画どおりに描きなおした。
KV の人がちがうままだと、層の色と人のまわりのふちどりに前の顔・髪がまざる → KV の人を新しい人に入れかえた絵を正本にする。

作り方：
1. 前の人がいた所（少し広げる）を、部屋だけの絵（KV の色に合わせる）でうめる
2. 新しい人（緑を抜いて色を戻す）をのせる
3. 小物（マグなど）は KV のまま：前の人の所の外は KV をそのまま使う
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).parent))
from lib import SRC, despill, edge_from_inside, fit_color, load, matte, soften  # noqa: E402


def main(kv_name, room_name, old_name, new_name, out_name, wide=None, props=None):
    kv = load(kv_name)
    room = load(room_name)
    # 前の人は「a+b+c」で何人でも（12/7 あおい：前の前の人の髪が、前の人の形の外に半分すけて残り、髪のまわりに切れた毛のかけらに見えた）
    # 2人目からは、[点:行] の行より上（髪のまわり）だけ（下は机の小物にかかる＝12/7 あおいのマグのふちが部屋の色になった）
    px, rows = (int(v) for v in wide.split(":")) if wide else (0, kv.shape[0])
    old_m = np.zeros(kv.shape[:2], bool)
    for i, n in enumerate(old_name.split("+")):
        mm = matte(load(n)) > 0.5
        if i:
            mm[rows:] = False
        old_m |= mm
    new = load(new_name)
    new_m = matte(new)
    ra = matte(room)  # 部屋の窓ガラス（緑）は KV のまま
    # 前の人のまわり（髪の外のふち・ふちどりのにじみをふくむ）
    old_area = ndimage.binary_dilation(old_m, iterations=14)
    if wide:  # 「点:行」新しい人のまわり（その点まで・その行より上＝髪のまわり）も部屋の絵にする（前の KV の髪のなごりを消す）
        w_new = ndimage.binary_dilation(new_m > 0.01, iterations=px)
        w_new[rows:] = False
        old_area |= w_new
    keep = (ra > 0.99) & ~old_area & ~ndimage.binary_dilation(new_m > 0.01, iterations=14)
    room_c = fit_color(despill(room), kv, keep, robust=True)
    w_old = np.clip(ndimage.gaussian_filter(old_area.astype(np.float32), 2.0), 0, 1)
    w_old *= (ra > 0.5)  # 窓ガラスの所は部屋の絵に色がないので KV のまま（人のうしろの窓は新しい人でかくれる）
    if props:  # 7つめ＝小物の絵（緑の背景）：小物の所は KV のまま（前の人のまわりにかかっても部屋の絵にしない＝12/7 あおいのマグ）
        pk = np.zeros(kv.shape[:2], bool)
        for n in props.split("+"):
            pk |= matte(load(n)) > 0.5
        w_old *= 1 - np.clip(ndimage.gaussian_filter(ndimage.binary_dilation(pk, iterations=2).astype(np.float32), 1.0), 0, 1)
    base = kv * (1 - w_old[..., None]) + room_c * w_old[..., None]
    na = soften(new_m, grow=0, blur=0.8)[..., None]
    new_rgb = edge_from_inside(despill(new), new_m)  # 髪のふちに緑がのこらないように、内側の色を広げる
    out = base * (1 - na) + new_rgb * na
    path = SRC / f"{out_name}.png"
    Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8)).save(path)
    print(path)


if __name__ == "__main__":
    if len(sys.argv) not in (6, 7, 8):
        print(__doc__)
        sys.exit(1)
    main(*sys.argv[1:])
