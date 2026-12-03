"""新しいキャラ（こはる・あおい）のひな形を作る道具（12/3）。しおり（ch01）の作り方をそのまま写し、キャラで変わる所に「測る」の印をつける。
使い方:  python3 tools/art/new_char.py ch02 --name こはる [--from ch01] [--room bg02]
  --room：そのキャラの部屋（12/3 しょーくん「それぞれの部屋」）。BG01_・bg01- を BG02_・bg02- にし、最初の依頼を kv_room（部屋と人を描きかえ・カメラと机の線と窓の場所はそのまま）に
作るもの:
  chars/<キャラ>/art.json   … ch01 から写して ID と絵の名前を CH02_・ch02- に。座標は ch01 のまま（届いた絵で測りなおす所は todo に）
  chars/<キャラ>/scene.json … ch01 から写して ID を CH02_ に（キャラの切りかえは build.mjs の SCENES に足したとき）
  art/orders/<キャラ>-spring-kv.json … 最初の依頼（完成画面）の依頼のメモ。english は空（Claude が書くまで make_order.py が止まる）
作らないもの：life.json・lines.json（そのキャラの生活と台本は、仕様書 §3 から Claude が書く）・look.json（基準の絵の OK のあと check_look.py save）
手順は docs/recipe.md
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

TODO = [
    "kv：しょーくんが OK した完成画面の名前",
    "person.src：人だけの絵の名前（check_look.py person で ✅ のもの）",
    "face.eyes・face.mouth：measure.py grid <KV> <四角> で目じり・目がしら・口の角を読む",
    "face.parts：表情が届いたら measure.py face で shift・eyes_in_src（ch01 の parts はけしてある）",
    "person.halo（strand_below・night.hair_rows）・person.night.rim.hair_below・light_add.rows：髪と服のさかい・本と手の行",
    "motion（hair_below・chin・neck・sway_rows・still）：髪の色がしおりとちがえば hair_lum・hair_rb も（make_person_flex.py --show で見る）",
    "outfits：服が届いたら below（首の行）",
    "check.rim：点検で並べる髪と肩の四角",
    "light_add.dir：部屋がちがって窓が左にあれば向きを変える（同じ部屋ならそのまま）",
]
ROOM_TODO = [  # --room のときだけ（部屋がちがうと測りなおす所）
    "room・window・desk・props（マグ）：部屋だけ・窓の外だけ・机の上の物の絵が届いたら src と、机のふち・マグの置き場所",
    "world（季節・天気）：その部屋の窓の外の季節・くもり・雪の絵（docs/recipe.md の「季節・天気」と同じ順）",
    "scene：lamp（ランプの場所と半径）・fx（陽だまりの形 suns の mask・湯気の origin・空気の粒・窓の外の木 trees の地図）・safe と focus",
]


def rename(text, src, dst):
    return re.sub(src.upper() + "_", dst.upper() + "_", text).replace(f"{src}-", f"{dst}-").replace(f'"{src.upper()}"', f'"{dst.upper()}"')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("char", help="新しいキャラ（例 ch02）")
    ap.add_argument("--name", required=True, help="キャラの名前（例 こはる）")
    ap.add_argument("--from", dest="src", default="ch01")
    ap.add_argument("--room", help="そのキャラの部屋の記号（例 bg02）。なければ --from の部屋のまま")
    a = ap.parse_args()
    dst = ROOT / "chars" / a.char
    if dst.exists():
        sys.exit(f"chars/{a.char} はもうある")
    src = ROOT / "chars" / a.src
    room = lambda text: text.replace("BG01_", a.room.upper() + "_").replace("bg01-", a.room + "-") if a.room else text
    art = json.loads(room(rename((src / "art.json").read_text(encoding="utf-8"), a.src, a.char)))
    art["about"] = f"{a.name}の絵の作り方（tools/art/make_layers.py が読む）。{a.src} から写した。座標は {a.src} のまま → todo の所を届いた絵で測りなおす。書き方は docs/art-pipeline.md・手順は docs/recipe.md"
    art = {"about": art.pop("about"), "todo": TODO + (ROOM_TODO if a.room else []), **art}
    art["kv"] = f"{a.char}-spring-kv"  # 届いた絵の名前に合わせる（描きなおしたら -2 など）
    art["person"]["src"] = f"{a.char}-read-base"
    art["face"]["parts"] = []
    art["outfits"] = []
    scene = json.loads(room(rename((src / "scene.json").read_text(encoding="utf-8"), a.src, a.char)))
    scene["id"] = scene["id"].replace(a.src, a.char)
    scene["blink"]["frames"] = []
    scene["face"]["parts"] = {}
    dst.mkdir(parents=True)
    for name, data in (("art.json", art), ("scene.json", scene)):
        (dst / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    order = {
        "about": f"{a.name}の最初の依頼（完成画面）。{a.src} の承認済みの完成画面を元に、人だけを{a.name}に替える。english は Claude が仕様書 §3 と設定画から書く",
        "name": f"{a.char}-spring-kv",
        "kind": "kv_room" if a.room else "kv",
        "char": a.char,
        "char_name": a.name,
        "title": f"{a.name}・春の午後の完成画面（{a.src} の完成画面から人だけ替える）",
        "from": json.loads((src / "art.json").read_text(encoding="utf-8"))["kv"],
        "from_note": f"承認済みの{a.src} の完成画面（部屋・カメラ・机の線の正本）",
        "refs": [[f"{a.char}_ref", f"承認済みの設定画の{a.name}の列"]],
        "asset_id": f"{a.char.upper()}_SPRING_AFTERNOON_KV",
        "change": f"人を{a.name}（設定画どおり）に替える。部屋・机・カメラはそのまま",
        "english": "",
        "memo": ["届いたら check_look.py scene でカメラ、しょーくんの OK のあと人だけ（kind person）を頼む"],
    }
    od = ROOT / "art" / "orders" / f"{a.char}-spring-kv.json"
    od.write_text(json.dumps(order, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"作った：chars/{a.char}/art.json・chars/{a.char}/scene.json・art/orders/{a.char}-spring-kv.json")
    print("次：設定画 art/references/" + f"{a.char}_ref.png を置く → 依頼のメモに english を書く → make_order.py（docs/recipe.md の「新しいキャラ」）")


if __name__ == "__main__":
    main()
