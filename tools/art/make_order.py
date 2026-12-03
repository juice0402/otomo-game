"""art-irai の依頼書を作る道具（12/3 しょーくん「この方法を再現できるように」）。
固定文（docs/art-direction.md）と種類ごとのひな形（art/order-kinds.json）を、毎回同じ順で抜けなく入れる。
1つの依頼で変わる所だけを、依頼のメモ art/orders/<名前>.json に書く（書き方は docs/recipe.md）。

使い方:
  python3 tools/art/make_order.py art/orders/<名前>.json [--to <art-irai のフォルダ>] [--force]
      --to なし：<一時フォルダ>/otomo-orders/<名前>.md に書く（見るだけ）
      --to あり：requests/otomo/<名前>.md を書き、元の絵・参考の絵を sources/otomo/ に写す（なければ）
  種類（kind）：kv（完成画面）・person（人だけ）・outfit（服）・expression（表情）・bg（部屋・窓の外）
止まるとき：服・表情なのにキャラの基準（chars/<キャラ>/look.json）がない（§13＝基準の絵の承認が先）／英文に日本語やほかの作品をまねる言い方がある／同じ名前の依頼書がもうある（描きなおしは -2・-3）
"""
import argparse
import datetime
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KINDS = json.loads((ROOT / "art" / "order-kinds.json").read_text(encoding="utf-8"))
SIGN = "otomo"
BANNED = re.compile(r"\b(in the style of|style of|inspired by|in the manner of|look(s)? like the|\w+-esque)\b", re.I)


def section(md, heading):
    out, on = [], False
    for line in md.splitlines():
        if line.startswith("#"):
            if on:
                break
            on = line.lstrip("#").strip().startswith(heading)
            continue
        if on:
            out.append(line)
    if not on and not out:
        sys.exit(f"docs/art-direction.md に「{heading}」がない")
    return "\n".join(out)


def code(text):
    m = re.search(r"```\n(.*?)\n```", text, re.S)
    if not m:
        sys.exit("固定文のコードブロックが見つからない")
    return m.group(1).strip()


def fixed_texts():
    md = (ROOT / "docs" / "art-direction.md").read_text(encoding="utf-8")
    s113 = code(section(md, "11.3"))
    return {
        "11.1": [x.strip() for x in section(md, "11.1").splitlines() if x.strip()],
        "11.2": code(section(md, "11.2")),
        "11.3": {"full": s113, "first2": "\n\n".join(s113.split("\n\n")[:2]), "none": ""},
        "11.4": [x for x in section(md, "11.4").splitlines() if x.startswith("- ")],
        "look": code(section(md, "人の見た目（英語・固定）")),
    }


def find_png(name):
    for d in ("art/source", "art/references"):
        p = ROOT / d / f"{name}.png"
        if p.exists():
            return p
    return None


def lint(text, where):
    if re.search(r"[　-ヿ一-鿿]", text):
        sys.exit(f"{where} の英文に日本語がある（画像への指示は英語だけ）")
    m = BANNED.search(text)
    if m:
        sys.exit(f"{where} に「{m.group(0)}」がある（ほかの作品・作家をまねる言い方は書かない）")


def build(order, force=False):
    kind = KINDS["kinds"].get(order["kind"])
    if not kind:
        sys.exit(f"種類 {order['kind']} はない（{'・'.join(KINDS['kinds'])}）")
    char = order.get("char")
    look_path = ROOT / "chars" / char / "look.json" if char else None
    look = json.loads(look_path.read_text(encoding="utf-8")) if look_path and look_path.exists() else None
    if kind["needs_look"] and not look and not force:
        sys.exit(f"{char} のキャラの基準（chars/{char}/look.json）がまだない。基準の絵（人だけ）をしょーくんが OK して "
                 f"check_look.py save してから（仕様書 §13）")
    for k in ("english", "change"):
        if not order.get(k):
            sys.exit(f"依頼のメモに {k} がない")
    lint(order["english"], "english")
    lint(order.get("avoid", ""), "avoid")
    T = fixed_texts()
    name = order["name"]
    char_name = (look or {}).get("name") or order.get("char_name", "")
    f = dict(kind)
    f.update(order.get("fields", {}))
    refs = order.get("refs", [])
    ref_txt = "・".join(f"`sources/{SIGN}/{r}.png`（{n}）" for r, n in refs) or "なし"
    check = f["check"] + ("／" + order["check"] if order.get("check") else "")
    asset_id = order.get("asset_id") or name.upper().replace("-", "_")
    ref_files = "・".join([f"sources/{SIGN}/{order['from']}.png"] + [f"sources/{SIGN}/{r}.png" for r, _ in refs])
    tool = {"person": f"python3 tools/check/check_look.py person {name} --char {char}" + (f" --from {order['from']}" if order["kind"] == "outfit" else ""),
            "scene": f"python3 tools/check/check_look.py scene {name} --from {order['from']}",
            "measure": f"python3 tools/art/measure.py face {name}"}[kind["tool"]]
    # fields で種類の決まった文も変えられる（12/3 こはる：窓の外だけ・小物だけは、部屋の bg とちがう tail）
    english = [T["11.2"], T["11.3"][f["identity"]], T["look"] if f["look"] else "", order["english"].strip(), f["tail"],
               "Avoid: " + f["avoid"] + (order["avoid"].rstrip("; ") + "; " if order.get("avoid") else "") + KINDS["common_avoid"]]
    lines = [
        f"# {order['title']}", "",
        "状態：依頼中",
        f"依頼日：{order.get('date') or datetime.date.today().isoformat()}",
        f"依頼したチャット：【{SIGN}】",
        f"やり方：{f['method']}",
        f"元の絵：`sources/{SIGN}/{order['from']}.png`（{order.get('from_note', '')}）",
        f"参考の絵：{ref_txt}",
        "大きさ：1536×1024（元の絵と同じ。位置もずらさない）",
        f"背景：{f['background']}",
        "年齢区分：全年齢",
        f"保存先：`out/{SIGN}/{name}.png`",
        f"ブランチ：`art/{SIGN}-{name}`（描きなおしは `-2`・`-3` と新しい名前に）",
        f"点検：{check}", "",
        "## 共通制作命令（仕様書 v0.3 §11.1・固定）", "", *T["11.1"], "",
        "## 発注票（仕様書 v0.3 §12）", "",
        f"- ASSET_ID：{asset_id}",
        f"- ASSET_TYPE：{f['asset_type']}",
        f"- CHARACTER_ID：{(char or '').upper()}（{char_name}）" if char else "- CHARACTER_ID：なし",
        f"- REFERENCE_FILES：{ref_files}",
        f"- BASE_POSE：{f['base_pose']}",
        f"- REQUESTED_CHANGE：{order['change']}",
        f"- LOCKED_AREAS：{f['locked']}",
        f"- CAMERA：{f['camera']}",
        f"- LIGHTING：{f['lighting']}",
        "- OUTPUT_SIZE：1536×1024",
        f"- TRANSPARENCY：{f['transparency']}",
        f"- ANCHOR：{f['anchor']}",
        f"- FRAME_INDEX：{f['frame']}",
        f"- OUTPUT_PATH：out/{SIGN}/{name}.png",
        "- ACCEPTANCE_CRITERIA：上の「点検」のとおり。最後の合否はしょーくん（§13 の承認）", "",
        "## 禁止（仕様書 v0.3 §11.4・固定）", "", *T["11.4"], "",
        "## 画像への指示（このまま使う）", "", "```", "\n\n".join(x for x in english if x), "```", "",
        "## Claude のメモ",
        f"- 依頼書は otomo-game の `tools/art/make_order.py` で作った（依頼のメモ `art/orders/{name}.json`・種類 {order['kind']}＝{kind['label']}）",
        f"- 届いたら：`{tool}`（作品の基準 `art/standard.json` にそろっているか）",
        *[f"- {m}" for m in order.get("memo", [])], "",
        "## Claude の確認（ここは依頼したチャットが書く）", "- まだ", "",
    ]
    return "\n".join(lines), [order["from"]] + [r for r, _ in refs], tool


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("order", type=Path)
    ap.add_argument("--to", type=Path, help="art-irai のフォルダ（requests/ と sources/ に書く）")
    ap.add_argument("--force", action="store_true", help="基準のない服・表情・同じ名前でも書く（しょーくんの OK があるときだけ）")
    a = ap.parse_args()
    order = json.loads(a.order.read_text(encoding="utf-8"))
    text, pngs, tool = build(order, a.force)
    name = order["name"]
    if a.to:
        path = a.to / "requests" / SIGN / f"{name}.md"
        if path.exists() and not a.force:
            sys.exit(f"{path} はもうある（描きなおしは {name}-2 のように新しい名前で）")
        path.parent.mkdir(parents=True, exist_ok=True)
        for png in pngs:
            dst = a.to / "sources" / SIGN / f"{png}.png"
            if not dst.exists():
                src = find_png(png)
                if not src:
                    sys.exit(f"{png}.png が art/source にも art/references にもない")
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(src, dst)
                print(f"写した：sources/{SIGN}/{png}.png")
    else:
        path = Path(tempfile.gettempdir()) / "otomo-orders" / f"{name}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        missing = [p for p in pngs if not find_png(p)]
        if missing:
            print("⚠️ この絵が art/source にない：" + "・".join(missing))
    path.write_text(text, encoding="utf-8")
    print(f"書いた：{path}")
    print(f"届いたら：{tool}")


if __name__ == "__main__":
    main()
