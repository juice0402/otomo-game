"""人だけを描きなおしたキャラの完成画面（KV）を、承認した KV の部屋の上に合成して作る。

使い方：python3 tools/art/compose_kv.py <承認した KV> <部屋だけの絵> <前の人だけ> <新しい人だけ> <出す名前>
  例：python3 tools/art/compose_kv.py ch03-spring-kv-b4 bg03-room-day ch03-read-base ch03-read-base-3 ch03-spring-kv-b5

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


def main(kv_name, room_name, old_name, new_name, out_name):
    kv = load(kv_name)
    room = load(room_name)
    old_m = matte(load(old_name)) > 0.5
    new = load(new_name)
    new_m = matte(new)
    ra = matte(room)  # 部屋の窓ガラス（緑）は KV のまま
    # 前の人のまわり（髪の外のふち・ふちどりのにじみをふくむ）
    old_area = ndimage.binary_dilation(old_m, iterations=14)
    keep = (ra > 0.99) & ~old_area & ~ndimage.binary_dilation(new_m > 0.01, iterations=14)
    room_c = fit_color(despill(room), kv, keep, robust=True)
    w_old = np.clip(ndimage.gaussian_filter(old_area.astype(np.float32), 2.0), 0, 1)
    w_old *= (ra > 0.5)  # 窓ガラスの所は部屋の絵に色がないので KV のまま（人のうしろの窓は新しい人でかくれる）
    base = kv * (1 - w_old[..., None]) + room_c * w_old[..., None]
    na = soften(new_m, grow=0, blur=0.8)[..., None]
    new_rgb = edge_from_inside(despill(new), new_m)  # 髪のふちに緑がのこらないように、内側の色を広げる
    out = base * (1 - na) + new_rgb * na
    path = SRC / f"{out_name}.png"
    Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8)).save(path)
    print(path)


if __name__ == "__main__":
    if len(sys.argv) != 6:
        print(__doc__)
        sys.exit(1)
    main(*sys.argv[1:])
