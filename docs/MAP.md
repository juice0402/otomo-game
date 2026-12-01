# 地図

出口は `index.html`＋`assets/`（作りかたの D）。いまはまだコードなし。

## いまある物
| 場所 | 役目 |
| --- | --- |
| `CLAUDE.md` | 決まりといまの状態（短く） |
| `docs/MAP.md` | この地図 |
| `docs/art-direction.md` | Codex の固定文（仕様書 v0.3 §11）と発注票（§12）。勝手に省略・再解釈しない |
| `docs/asset-manifest.json` | 素材台帳。絵ごとに ID・分類（A/C）・道具・依頼書・大きさ・座標・点検の結果 |
| `art/references/character_design_approved.png` | 承認済みの設定画（1448×1086）。人物の外見・衣装・配色の基準。変えない |
| `art/references/ch01_ref.png` | 設定画のしおりの列（x4〜446・y155〜885・442×730）。絵は変えていない。Codex の参考に渡す |
| `art/source/` | Codex から受けとった加工前の絵（PNG のまま残す）。`ch01-spring-kv.png`＝承認済みの完成画面（1536×1024）・ほかは切り分け |
| `tools/art/make_layers.py` | `art/source/` → `art/layers/`（緑を抜く・人とマグの色は KV から・部屋と窓は KV に色合わせ・机の手前を切る）。Python（numpy・Pillow・scipy） |
| `art/layers/` | 自動で作る層（読まない・手で直さない）。`layers.json` に元の絵 1536×1024 での位置。重ねる順は 窓の外 → 部屋 → 人 → 机の手前 → マグ |

## これから作る形（予定）
| 場所 | 役目 |
| --- | --- |
| `src/` | コードを役目ごとに（1ファイル500行くらいまで。舞台・層・粒・時間帯・時計・生活・セリフ・セーブ・音） |
| `src/data/` | 数字・設定のデータ |
| `chars/ch01/` | しおりのデータ（絵の一覧・座標・目の位置・表情・行動の重み・セリフ）。共通の部分はキャラの名前を知らない |
| `tools/build.mjs` | Node の標準だけ。`src/`＋素材 → `index.html`＋`assets/`（名前に中身の印） |
| `index.html`・`assets/` | ビルドで作る出口（読まない・手で直さない） |

## 自動で作るファイル（読まない）
- `index.html`・`assets/`（ビルドができてから）
