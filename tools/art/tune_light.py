"""時間の表（src/data/daylight.js）の明け方・夕方の行を、外の明るさにそろえる値を計算する（ゲームには入らない道具）。

使い方:  python3 tools/art/tune_light.py 17 17.5 18 18.4 [--margin 0.04] [--outside 0.88,0.76,0.47,0.14]
  時刻は表の行（h）と同じ時刻。その行の night（夜の絵の濃さ）と outside の強さ（4つめの数）を動かして、
  外の明るさ＝いまのまま（--outside で決めることもできる）・部屋＝外＋margin になる値を出す。
  部屋の色（room）・空の色（sky）・ランプはそのまま。出た値を daylight.js に書き、check_art.py light で全部の時刻を確かめる。
なぜこの2つか:  部屋の色（room）は窓にもかかるので、部屋だけ暗くすることはできない。
  夜の濃さを上げる＝部屋（と窓）が夜の絵に近づく → 窓が暗くなったぶんを外の色を弱めてもどす、で部屋だけが動く。
明るさは check_art.py light と同じ（夜 22時＝0・昼 12時＝1）。くわしくは docs/art-pipeline.md の「時間帯の色」
"""
import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "check"))
import check_art as C  # noqa: E402

SET_ROW = "([h, n, o]) => { const s = OT.DAYLIGHT.find((q) => q.h === h); s.night = n; s.outside[3] = o; }"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("hours", nargs="+", type=float, help="直す行の時刻（表の h と同じ）")
    ap.add_argument("--margin", type=float, default=0.04, help="部屋を外よりどれだけ明るくするか（ランプのぶん）")
    ap.add_argument("--outside", help="外の明るさの目標（カンマ区切り・時刻と同じ数）。なければいまのまま")
    a = ap.parse_args()
    from playwright.sync_api import sync_playwright

    url = C.serve(C.ROOT)
    with sync_playwright() as p:
        b = C.browser(p)
        ctx, pg = C.open_page(b, url, 12, dsf=0.5)
        rows = {s["h"]: s for s in pg.evaluate("() => OT.DAYLIGHT.map((s) => ({ h: s.h, n: s.night, o: s.outside[3] }))")}
        missing = [h for h in a.hours if h not in rows]
        if missing:
            sys.exit(f"表にない時刻: {missing}（daylight.js の h と同じ時刻にする）")
        ref = {}
        for h in (12, 22):
            pg.evaluate(C.SETUP, h)
            ref[h] = pg.evaluate(C.LIGHT)
        rel = lambda m, k: (m[k] - ref[22][k]) / ((ref[12][k] - ref[22][k]) or 1)

        def run(h, v):
            pg.evaluate(SET_ROW, [h, float(v[0]), float(v[1])])
            pg.evaluate(C.SETUP, h)
            m = pg.evaluate(C.LIGHT)
            return np.array([rel(m, "外"), rel(m, "部屋"), rel(m, "人")])

        goals = [float(x) for x in a.outside.split(",")] if a.outside else [None] * len(a.hours)
        print("  時刻   night        outside の強さ   →  外    部屋   人   （目標 外・部屋）")
        for h, g in zip(a.hours, goals):
            v0 = np.array([rows[h]["n"], rows[h]["o"]])
            g = run(h, v0)[0] if g is None else g
            t = np.array([g, g + a.margin])
            v = v0.copy()
            for _ in range(8):  # ニュートン法（1回に動かすのは 0.1 まで）
                f = run(h, v)[:2]
                if np.abs(t - f).max() < 0.01:
                    break
                J = np.zeros((2, 2))
                for j in range(2):
                    d = np.zeros(2)
                    d[j] = 0.03
                    J[:, j] = (run(h, v + d)[:2] - f) / 0.03
                step = np.linalg.lstsq(J, t - f, rcond=None)[0]
                v = np.clip(v + step * min(1, 0.1 / max(np.abs(step).max(), 1e-9)), [0, 0], [1, 0.8])
            f = run(h, v)
            print(f"  {h:>5}  {v0[0]:.2f} → {v[0]:.2f}   {v0[1]:.2f} → {v[1]:.2f}      {f[0]:5.2f} {f[1]:5.2f} {f[2]:5.2f}  （{t[0]:.2f} {t[1]:.2f}）")
        ctx.close()
        b.close()
    print("→ 値を src/data/daylight.js に書いて `python3 tools/check/check_art.py light` で全部の時刻を確かめる")


if __name__ == "__main__":
    main()
