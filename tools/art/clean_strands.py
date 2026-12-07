"""人だけの絵（緑の背景）から、はみ出した細い毛（はば 5px より細いすじ）を消して緑にする。

使い方：python3 tools/art/clean_strands.py <人だけの絵> <出す名前> [半径=2] [髪のふちの色をそろえる行]
  例：python3 tools/art/clean_strands.py ch03-read-base-3 ch03-read-base-3c
      python3 tools/art/clean_strands.py ch03-read-base-4b ch03-read-base-4bc 3 415
      python3 tools/art/clean_strands.py ch03-read-base-4b ch03-read-base-4bd 1 415 olive   （5つめ olive＝髪の奥のオリーブ色の毛も髪の色に・holes＝髪にかこまれた小さな穴をうめる。olive,holes のように並べる）

なぜ：作品の決まりは「はみ出した細い毛を描かない」（12/2）。12/4 あおいの描きなおしでは、ウェーブの毛先に細いすじが出て、
緑の背景がすけて毛先がむらさきや緑になった（check_look の「はみ出した細い毛」0.98）。Codex に頼みなおすより、細いすじだけを消す。
太い束はそのまま（半径の円でけずって、もどしても残る所だけ残す＝モルフォロジーのオープニング）。
残った毛のすきまの緑がかった点は、同じ明るさの髪の色にする（服の青・肌・金具は緑がかっていないのでさわらない）。
4つめの数（行）があれば、その行より上の髪のふち（外から 6px）の色も髪の色あいにする（12/4 あおい 4B：残った毛先が灰色で、
昼の壁の前でうすい紫のすじに見えた。緑の背景とまざった色を Codex が灰色にしていた）。肌はさわらない。
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).parent))
from lib import SRC, load, matte  # noqa: E402


def main(src, out, r=2, edge_rows=None, olive=False, holes=False):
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
    if olive:  # 12/7 総点検「あおいの髪の中にオリーブ色のすじ」：髪の奥の、緑がまざった灰色がかった毛（G が R とほぼ同じ・B より上）も髪の色に
        green |= m & ~kill & (lum < 120) & (a[..., 1] >= a[..., 0] - 4) & (a[..., 1] > a[..., 2] + 5)
    # ふちの点は緑の背景とまざって明るい → 髪のふつうの明るさより上にしない（12/4 あおい 4B：髪のふちが明るく見えた）
    cap = np.percentile(lum[hair], 75) if hair.any() else 130
    b[green] = np.clip(np.minimum(lum[green], cap)[:, None] * ratio, 0, 255)
    n_edge = 0
    if edge_rows:
        keep_m = m & ~kill
        near = keep_m & ~ndimage.binary_erosion(keep_m, iterations=6)
        skin = (a[..., 0] > 150) & (a[..., 0] - a[..., 2] > 40)
        edge = near & ~skin & ~green & (yy_ < edge_rows)
        b[edge] = np.clip(np.minimum(lum[edge], cap)[:, None] * ratio, 0, 255)
        n_edge = int(edge.sum())
    n_hole = 0
    if holes:  # 12/7 総点検 2回目「あおいの髪に小さな穴（部屋が見える）」：髪にかこまれた小さな緑のすきま（80 点まで）は、まわりの色でうめる
        m2 = matte(b) > 0.5
        hl = ndimage.binary_fill_holes(m2) & ~m2
        lab_h, nh = ndimage.label(hl)
        if nh:
            sz = np.bincount(lab_h.ravel()); sz[0] = 0
            small = np.isin(lab_h, np.nonzero((sz > 0) & (sz <= 80))[0])
            _, idx = ndimage.distance_transform_edt(~m2, return_indices=True)
            b[small] = b[idx[0][small], idx[1][small]]
            n_hole = int(small.sum())
    Image.fromarray(np.clip(b + 0.5, 0, 255).astype(np.uint8)).save(SRC / f"{out}.png")
    print(SRC / f"{out}.png", "消した点：", int(kill.sum()), "髪の色にした点：", int(green.sum()), "ふちの色をそろえた点：", n_edge, "うめた穴の点：", n_hole)


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4, 5, 6):
        print(__doc__)
        sys.exit(1)
    opts = sys.argv[5].split(",") if len(sys.argv) == 6 else []
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) >= 4 else 2, int(sys.argv[4]) if len(sys.argv) >= 5 else None,
         "olive" in opts, "holes" in opts)
