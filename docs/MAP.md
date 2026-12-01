# 地図

出口は `index.html`＋`assets/`（作りかたの D）。ビルド：`node tools/build.mjs`（層を作りなおすときは先に `python3 tools/art/make_layers.py`）。
座標はすべて絵の 1536×1024（仕様書の 1920×1080 は暫定。最終の解像度は未決定）。

## コード（src/・1ファイル200行くらいまで）
| 場所 | 役目 |
| --- | --- |
| `src/core.js` | 名前空間 OT・道具・設定（localStorage `otomo.settings.v1`）・ためしの時刻・fps を決めて回す loop・見えないときは全部止める |
| `src/stage.js` | 舞台：層の重ね順（SLOTS）・データから img を置く・まとめて動かす group（マグ）・画面に cover で合わせる（safe を切らない・横は真ん中、縦は顔を優先） |
| `src/blink.js` | 瞬き：目のまわりの小さな絵（半・閉）を呼吸する入れ物の中で差しかえ。2〜6秒ごと・ときどき2回 |
| `src/face.js` | 表情：こっちを見てほほえむ（目と口）・話す（口を交互に）。そのあいだ瞬きは休む。いつ出すかは未決定なので、いまは設定の「表情のためし」から |
| `src/fx.js` | 粒の canvas：`Petals`（窓の外・部屋の層のうしろなのでガラスからだけ見える）・`Steam`（マグの上）。置き時計モードで数と fps を下げる |
| `src/daylight.js` | 時間帯：時刻 → 窓の外の色・部屋の色（ランプのまわりは暖かく）・ランプの光・夜の絵の濃さ（night）。昼の光の人とマグには形どおりの色（mask の multiply・scene の night_tint）。30秒ごと・CSS の transition |
| `src/data/daylight.js` | 時間帯の色の表（時ごと）と夜の絵の濃さ |
| `src/clock.js` | 時計（1分に1回だけ書きかえ） |
| `src/panel.js` | 右下の設定：置き時計モード・画面を消さない（Wake Lock）・時間のためし・fps とメモリの表示 |
| `src/main.js` | はじまり：つなぐだけ |
| `src/style.css`・`src/index.html` | 見た目とひな形（ビルドが中に入れる） |

## データ
| 場所 | 役目 |
| --- | --- |
| `chars/ch01/scene.json` | しおり・春の午後の場面：層と重ね順（phase: night＝夜の絵・in＝呼吸する入れ物の中・optional＝まだなくてもよい）・safe（切らない所）・focus・呼吸・瞬き・夜の色（night_tint）・マグの置き場所・粒・ランプの位置。共通のコードはキャラの名前を知らない |
| `docs/asset-manifest.json` | 素材台帳（ID・分類 A/C・道具・依頼書・位置・点検の結果） |
| `docs/art-direction.md` | Codex の固定文（仕様書 §11）と発注票（§12） |

## 絵と字
| 場所 | 役目 |
| --- | --- |
| `art/references/` | 承認済みの設定画（1448×1086）と、しおりの列の切り出し `ch01_ref.png`（x4〜446・y155〜885）。変えない |
| `art/source/` | Codex の絵（PNG のまま）。`ch01-spring-kv.png`＝承認済みの完成画面・ほかは切り分け |
| `tools/art/make_layers.py` | `art/source/` → `art/layers/`（透明つきの PNG・`layers.json` に位置）と `art/web/`（ゲームで読む WebP・試し）。緑を抜く・人とマグの色は KV から・ふちの色は内側から・部屋と窓は KV に色合わせ・机の手前を切る・マグの影を KV から取り出す。Python（numpy・Pillow・scipy） |
| `art/layers/`・`art/web/` | 自動で作る（読まない・手で直さない） |
| `art/fonts/` | 時計の数字：Shippori Mincho 500 の数字と「:」だけ（OFL・`OFL.txt`） |

## 自動で作るファイル（読まない・手で直さない）
- `index.html`・`assets/`（`tools/build.mjs`）
- `art/layers/`・`art/web/`（`tools/art/make_layers.py`）

## まだないもの
- 表情をいつ出すか（会話の頻度は未決定）・生活・セリフ・タスク・ポモドーロ・音・天気
- 試しのページは http で開く（file:// だと夜の色の mask が読めない）
