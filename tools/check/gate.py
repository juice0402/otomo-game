# 出す前の関門（ゲームには入らない・12/7 再発防止）
# 12/7 しょーくん「悪化してない？」（15:37）・「相変わらず切れてる」（16:38）・「再発防止を構えておかなくちゃ」：
#   直すたびに目で見るだけだと、原画にない線・切れた毛先・動いたときだけ消える毛先に気づけなかった
# 試しのページ（アーティファクト）を出す前・PR を作る前に、かならずこれを通す。止めたら出さない（直すか、しょーくんに見せて決める）
#   1) 設定の見張り：halo の strand_day を、KV のうしろが部屋の絵とちがうキャラに使っていないか（lib.kv_off_room）
#   2) ビルド（node tools/build.mjs）
#   3) 原画くらべ（check_orig.py --move）を「前の版」（ふだんは origin/main＝しょーくんが OK してマージした版）と「いまの版」で同じに撮り、
#      ずれが増えた所・動いたときのすけ具合が下がった所があれば止める。止めた所だけもう一度撮って、2回とも悪いときだけ止める（たまに撮れる絵のゆれ）
#   4) WebKit（Safari と同じ。iPad・iPhone・App Store のアプリ）で3人とも開く：エラー・舞台が出ない・焼けていない層があれば止める
# 使い方: python3 tools/check/gate.py [--base origin/main] [--out /tmp/otomo-gate] [--chars ch01,ch02,ch03] [--no-build] [--no-webkit]
#   出す：<out>/gate.txt（通った／止めた と理由）・<out>/base と <out>/new（check_orig の絵と数。止めた所は <out>/new/<名前>.png で見る）
import argparse, json, subprocess, sys, shutil
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools/art"))

ap = argparse.ArgumentParser()
ap.add_argument("--base", default="origin/main")
ap.add_argument("--out", default="/tmp/otomo-gate")
ap.add_argument("--chars", default="ch01,ch02,ch03")
ap.add_argument("--no-build", action="store_true")
ap.add_argument("--no-webkit", action="store_true")
args = ap.parse_args()
OUT = Path(args.out)
if OUT.exists():
    shutil.rmtree(OUT)
OUT.mkdir(parents=True)
chars = args.chars.split(",")
stops, warns, notes = [], [], []


def run(cmd, **kw):
    return subprocess.run(cmd, cwd=REPO, capture_output=True, text=True, **kw)


# 1) 設定の見張り
from lib import KV_OFF_ROOM_MAX, kv_off_room, load, matte  # noqa: E402
for c in chars:
    cfg = json.loads((REPO / f"chars/{c}/art.json").read_text(encoding="utf-8"))
    if (cfg["person"].get("halo") or {}).get("strand_day"):
        off = kv_off_room(load(cfg["kv"]), load(cfg["room"]["src"]), matte(load(cfg["person"]["src"])) > 0.5, cfg.get("motion", {}).get("hair_below", 450))
        if off > KV_OFF_ROOM_MAX:
            stops.append(f"{c}：strand_day は使えない（KV のうしろが部屋の絵と {off:.0%} ちがう）→ cut の四角で")

# 1b) 浮いた毛のかけら（12/8 しょーくん「切れてたり、ギザギザを無くすことを優先」）：人の層で、人とつながらず 2 点より離れたこい所（0.3 より上）。
#     hair_from_base の服（hair_base の tidy_mask を通る）は 0 でないと止める・いつもの服は前からあるので ⚠️
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
from scipy import ndimage  # noqa: E402


def floating(png):
    a = np.asarray(Image.open(png).convert("RGBA"))[..., 3] / 255.0
    lab, k = ndimage.label(a > 0.3, structure=np.ones((3, 3)))
    if not k:
        return 0, 0
    sz = np.bincount(lab.ravel())
    sz[0] = 0
    near = ndimage.binary_dilation(np.isin(lab, np.nonzero(sz >= 2000)[0]), iterations=2)
    far = np.unique(lab[(lab > 0) & ~near])
    far = [i for i in far if sz[i] >= 3]
    return len(far), int(sum(sz[i] for i in far))


LAY = json.loads((REPO / "art/layers/layers.json").read_text(encoding="utf-8"))["layers"]
for c in chars:
    cfg = json.loads((REPO / f"chars/{c}/art.json").read_text(encoding="utf-8"))
    hb = bool(cfg.get("hair_from_base")) and cfg["hair_from_base"].get("tidy", True)
    for i, pid in enumerate([cfg["person"]["id"]] + [o["id"] for o in cfg.get("outfits", [])]):
        if pid not in LAY:
            continue
        n, px = floating(REPO / "art/layers" / LAY[pid]["file"])
        if n and i and hb and cfg["outfits"][i - 1].get("hair_from_base", True):
            stops.append(f"{pid}：浮いた毛のかけら {n} こ（{px} 点）")
        elif n:
            warns.append(f"{pid}：浮いた毛のかけら {n} こ（{px} 点・前から）")

# 2) ビルド
if not args.no_build:
    r = run(["node", "tools/build.mjs"])
    if r.returncode:
        stops.append("ビルドが失敗：" + (r.stderr or r.stdout).strip().splitlines()[-1])

# 3) 原画くらべ（前の版といまの版）
base = run(["git", "rev-parse", "--short", args.base]).stdout.strip()
head = run(["git", "rev-parse", "--short", "HEAD"]).stdout.strip()
same = base == head and not run(["git", "status", "--porcelain", "--", "index.html", "assets"]).stdout.strip()
wt = OUT / "base-tree"
if base and not same:
    r = run(["git", "worktree", "add", "--detach", str(wt), base])
    if r.returncode:
        stops.append(f"前の版 {args.base} を取り出せない：{r.stderr.strip()[-200:]}")
        base = ""


def orig(root, out, cs, wears=None):
    # 12/9 髪と輪郭は動かさない（src/main.js の HEAD_MOTION）＝動きは撮らない
    moving = "HEAD_MOTION = true" in (REPO / "src/main.js").read_text(encoding="utf-8")
    cmd = [sys.executable, "tools/check/check_orig.py", "--out", str(out), "--root", str(root), "--chars", ",".join(cs)] + (["--move"] if moving else [])
    if wears:
        cmd += ["--wears=" + ",".join(wears)]
    return subprocess.Popen(cmd, cwd=REPO, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)


def score(out):
    f = Path(out) / "score.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def judge(k, b, n):
    """1つの数が悪くなったか。b＝前の版・n＝いまの版。悪くなった理由（なければ ''）"""
    if n is None:
        return "撮れなかった（動きが出ない・とちゅうで止まった）"
    if b is None:
        return ""
    kind = k.split(" ")[-1]
    if kind.startswith("すき間"):
        return f"動くと消える毛先のすき間 {b:.2f} → {n:.2f}" if n > b + 0.05 else ""
    if kind.startswith("抜け"):
        return f"人の中の抜け {b:.1f} → {n:.1f}‰" if n > b + 0.5 else ""
    if kind.startswith("動き"):
        return f"動いたときのずれ {b:.1f} → {n:.1f}‰" if n > b + max(1.0, 0.2 * b) else ""
    tol = max(3.0, 0.25 * b) if kind == "21" else max(1.5, 0.15 * b)  # 夜は数がゆれやすい
    return f"ずれ {b:.1f} → {n:.1f}‰" if n > b + tol else ""


new_dir, base_dir = OUT / "new", OUT / "base"
procs = [orig(REPO, new_dir, chars)]
if base and not same:
    procs.append(orig(wt, base_dir, chars))
for p in procs:
    log = p.communicate()[0]
    if p.returncode:
        stops.append("原画くらべが止まった：" + log.strip().splitlines()[-1] if log.strip() else "原画くらべが止まった")
S_new, S_base = score(new_dir), (score(base_dir) if base and not same else {})
bad = {k: judge(k, S_base.get(k), S_new.get(k)) for k in sorted(set(S_new) | set(S_base))}
bad = {k: v for k, v in bad.items() if v}
if bad:  # 止めた所のキャラと服だけ、両方もう一度撮る（たまに撮れる絵のゆれ）→ 新しいほうは良いほう・前の版も良いほうでくらべる
    again = {}
    for k in bad:
        nm = k.split(" ")[0]; c, w = nm.split("_", 1)
        again.setdefault(c, set()).add("-" if w == "base" else w)
    for c, ws in again.items():
        ps = [orig(REPO, OUT / f"new2-{c}", [c], sorted(ws))]
        if S_base:
            ps.append(orig(wt, OUT / f"base2-{c}", [c], sorted(ws)))
        for p in ps:
            p.communicate()
        n2, b2 = score(OUT / f"new2-{c}"), score(OUT / f"base2-{c}")
        for k in list(bad):
            if not k.startswith(c + "_") or k not in n2:
                continue
            best = lambda a, b_: min(a, b_)  # どれも小さいほど良い
            nv = best(S_new.get(k, n2[k]), n2[k]) if S_new.get(k) is not None else n2[k]
            bv = S_base.get(k)
            if bv is not None and k in b2:
                bv = best(bv, b2[k])
            why = judge(k, bv, nv)
            if why:
                bad[k] = why
            else:
                del bad[k]
for k, v in bad.items():
    nm = k.split(" ")[0]
    stops.append(f"{k}：{v}（絵：{new_dir}/{nm}_{k.split(' ')[-1].replace('動き', 'm').replace('すき間', 'm').replace('抜け', 'm')}.png）")
# 前の版から悪くなっていなくても、目安をこえている所は「注意」（直すかは決める）
for k, n in S_new.items():
    kind = k.split(" ")[-1]
    if kind.startswith("すき間") and n > 0.1:
        warns.append(f"{k} {n:.2f}（毛先のすき間が動くと消える・目安 0.1 まで）")
    elif kind.startswith("抜け") and n > 1.0:
        warns.append(f"{k} {n:.1f}‰（動くと人の中がすける・目安 1‰ まで）")
if wt.exists():
    run(["git", "worktree", "remove", "--force", str(wt)])

# 4) WebKit（Safari と同じ）で3人とも開く
if not args.no_webkit:
    for c in chars:
        r = subprocess.run(["xvfb-run", "-a", "/usr/bin/python3.12", "tools/check/check_webkit.py", f"?char={c}", str(OUT / f"webkit-{c}.png")],
                           cwd=REPO, capture_output=True, text=True, timeout=120)
        out = r.stdout + r.stderr
        errs = [ln for ln in out.splitlines() if ("CONSOLE" in ln and "ERROR" in ln) or ln.startswith("ERR") or "時間切れ" in ln]  # libEGL の DRI3 の警告は描き方の話なので見ない
        ok = "painted true" in out and "焼けていない層 なし" in out
        if errs or not ok:
            info = [ln for ln in out.splitlines() if "painted" in ln] or ["何も出なかった"]
            stops.append(f"WebKit {c}：" + "・".join((errs or info)[:3]))
        else:
            notes.append(f"WebKit {c} OK")

head_txt = f"前の版 {args.base}（{base or 'なし'}） ⇔ いまの版 {head}" + ("（同じ）" if same else "")
res = ["止めた" if stops else "通った", head_txt] + [f"❌ {s}" for s in stops] + [f"⚠️ {w}" for w in warns] + notes
(OUT / "gate.txt").write_text("\n".join(res) + "\n", encoding="utf-8")
print("\n".join(res))
sys.exit(1 if stops else 0)
