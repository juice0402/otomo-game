"""人だけの絵（緑の背景）から、はみ出した細い毛（はば 5px より細いすじ）を消して緑にする。

使い方：python3 tools/art/clean_strands.py <人だけの絵> <出す名前> [半径=2]
  例：python3 tools/art/clean_strands.py ch03-read-base-3 ch03-read-base-3c

なぜ：作品の決まりは「はみ出した細い毛を描かない」（12/2）。12/4 あおいの描きなおしでは、ウェーブの毛先に細いすじが出て、
緑の背景がすけて毛先がむらさきや緑になった（check_look の「はみ出した細い毛」0.98）。Codex に頼みなおすより、細いすじだけを消す。
太い束はそのまま（半径の円でけずって、もどしても残る所だけ残す＝モルフォロジーのオープニング）。
残った毛のすきまの緑がかった点は、同じ明るさの髪の色にする（服の青・肌・金具は緑がかっていないのでさわらない）。
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).parent))
from lib import SRC, load, matte  # noqa: E402


def main(src, out, r=2):
    a = load(src)
    m = matte(a) > 0.5
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    disk = (xx * xx + yy * yy) <= r * r
    body = ndimage.binary_opening(m, structure=disk)
    lab, n = ndimage.label(body)  # 体からはなれた小さなかけらも消す
    if n:
        sizes = ndimage.sum(body, lab, range(1, n + 1))
        body = np.isin(lab, 1 + np.nonzero(sizes >= 400)[0])
    thin = m & ~ndimage.binary_dilation(body, iterations=1)
    # 消す所と、そのまわりのうすい所（matte が 0.5 より下の毛の影）も緑に
    soft = (matte(a) > 0.02) & ~ndimage.binary_dilation(body, iterations=2)
    kill = thin | soft
    b = a.copy()
    b[kill] = (0, 255, 0)
    # 残った毛のすきまの緑がかった点（緑の背景がすけた色）を、同じ明るさの髪の色に
    lum = 0.3 * a[..., 0] + 0.59 * a[..., 1] + 0.11 * a[..., 2]
    yy_ = np.arange(a.shape[0])[:, None]
    hair = m & ~kill & (yy_ < 300) & (lum < 130) & (a[..., 0] > a[..., 1] + 8)
    ratio = (a[hair] / np.maximum(lum[hair], 1)[:, None]).mean(0) if hair.any() else np.array([1.25, 0.9, 0.85])
    green = m & ~kill & (a[..., 1] > a[..., 0] + 4) & (a[..., 1] > a[..., 2])
    b[green] = np.clip(lum[green][:, None] * ratio, 0, 255)
    Image.fromarray(np.clip(b + 0.5, 0, 255).astype(np.uint8)).save(SRC / f"{out}.png")
    print(SRC / f"{out}.png", "消した点：", int(kill.sum()), "髪の色にした点：", int(green.sum()))


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        print(__doc__)
        sys.exit(1)
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) == 4 else 2)
