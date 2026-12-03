# 美術の固定文と発注票

仕様書 v0.3 の §11（Codex 用・固定作画プロンプト）と §12（発注テンプレート）の写し。固定なので、勝手に省略・再解釈しない。
人物の基準は `art/references/character_design_approved.png`。

## 使い方
- **依頼書は `tools/art/make_order.py` で作る**（12/3〜）。この文書の固定文と、種類ごとのひな形 `art/order-kinds.json` を、抜けなく同じ順で入れる。手で書かない（手順は `docs/recipe.md`）
- art-irai の依頼書に、§11.1 の共通制作命令・§12 の発注票・§11.4 の禁止を入れる。画像への英文は §11.2 の全文から始める
- 新しい構図の絵（完成画面・基準ポーズ）：§11.2 の全文＋§11.3 のはじめの2段（人物の同一性）
- 差分（表情・瞬き・動作）：§11.2 の全文＋§11.3 の全文
- 人が入る絵は、そのあとに下の「作品の見た目の決まり」の英文（光の向きなし・はみ出した細い毛なし）
- 基準の絵がしょーくんに承認される前に、差分をたくさん作らない（make_order.py は、キャラの基準 `chars/<キャラ>/look.json` がないと服・表情を作らない）

## 11. Codex 用・固定作画プロンプト

### 11.1 共通制作命令

あなたは、あそび工房の生活共有型チルゲームを担当するゲーム美術制作エージェントです。

以下のアートディレクション、キャラクター設定、承認済み基準画像、素材仕様を厳守してください。

最優先事項は、単体イラストの華やかさではなく、ゲーム内で連続使用した際の美術品質と一貫性です。

既存の承認済み素材を独断で上書き、再設計、変更してはいけません。

画像生成機能が利用できない場合は、代替の簡易イラストを無断で作成せず、不足している機能と必要素材を報告してください。

### 11.2 共通画風プロンプト（固定・英語）

```
Original high-quality Japanese cinematic anime background art and natural anime character illustration for a peaceful, cozy slice-of-life game.

Delicate and refined linework, softly rendered shading, natural adult character proportions, subtle facial expressions, beautifully detailed everyday interiors, atmospheric depth, gentle natural lighting, soft realistic shadows, warm and emotionally evocative color grading.

A tranquil, intimate, nostalgic atmosphere that feels comfortable to spend hours in. Emphasize the quiet beauty of ordinary daily life, seasonal scenery, soft sunlight, and small everyday details.

Use a consistent eye-level, first-person seated viewpoint where appropriate. Preserve the approved composition, camera perspective, character identity, proportions, and visual scale.

All assets must belong to the same cohesive original game world.
```

### 11.3 キャラクター固定命令（差分素材用）

```
Use the supplied approved character reference image as the authoritative source of identity.

Preserve the exact character identity, facial structure, eye shape, eye color, hairstyle, hair length, body proportions, apparent age, clothing design, accessories, and established color palette.

Maintain the approved camera angle, perspective, scale, pose anchor, lighting direction, line quality, and rendering style unless an explicitly requested change requires otherwise.

Modify only the specified parts of the reference image. Keep all unrelated areas unchanged.

Do not redesign, reinterpret, beautify, or restyle the character.
```

### 11.4 共通禁止事項

- 指定のない髪型、顔、衣装、体格の変更
- 過剰な表情や大げさなポーズ
- 極端なデフォルメやちびキャラ化
- 不自然な手指や身体構造
- 過剰な彩度、強すぎる発光、派手なエフェクト
- 不要な文字、ロゴ、透かし、UI
- 承認済み素材と異なる画風
- 指定のないカメラ移動、拡大縮小、構図変更

## 12. Claude から Codex への発注テンプレート

Claude は素材ごとに以下の情報を指定すること。

- ASSET_ID：素材固有ID
- ASSET_TYPE：背景／キャラクター／表情／動作／小物／エフェクト
- CHARACTER_ID：対象キャラクター
- REFERENCE_FILES：承認済み基準画像
- BASE_POSE：基準となる姿勢
- REQUESTED_CHANGE：変更する箇所
- LOCKED_AREAS：変更禁止箇所
- CAMERA：カメラ条件
- LIGHTING：光源条件
- OUTPUT_SIZE：画像サイズ
- TRANSPARENCY：透過の要否
- ANCHOR：ゲーム内配置基準
- FRAME_INDEX：アニメーション内の順番
- OUTPUT_PATH：保存先
- ACCEPTANCE_CRITERIA：合格条件

未確定の指定がある場合は、既存の基準画像と素材台帳を確認する。
固定プロンプトを勝手に省略、再解釈しないこと。

### 発注例：しおりの瞬き差分

- ASSET_ID：CH01_READ_BLINK_02
- ASSET_TYPE：表情差分
- REFERENCE_FILES：承認済みのしおりの読書基準画像
- REQUESTED_CHANGE：両目を自然に半分閉じる
- LOCKED_AREAS：顔の輪郭、眉、鼻、口、髪、衣装、身体、手、本、背景
- CAMERA：基準画像と完全に同一
- LIGHTING：基準画像と同一
- OUTPUT_SIZE：基準画像と同じ
- ANCHOR：基準画像と同じ座標
- ACCEPTANCE_CRITERIA：基準画像と交互に表示しても、目以外の位置や形状の変化が認識されないこと。

画像生成だけで実現できない場合は、局所編集や画像合成による補正を優先する。

## 作品の見た目の決まり（12/2 しょーくん・固定・仕様書の外）

12/2 に しおりを描きなおして決まった見た目（しょーくん「ギザギザが残る・作り直そう」「特定の方向からの光を受けていない絵にして、あとから足す」→ 12/3「描き直してよかった！素晴らしいよ」「この方法を再現できるように」）。人が入る絵には、§11.2・§11.3 のあとにこの英文を入れる。§11.3 の「lighting direction を保つ」より、こちらが先（人の光だけ）。
数でたしかめる所は `art/standard.json` と `tools/check/check_look.py`。

### 人の見た目（英語・固定）

```
Look rules for every character image in this game (for the character only, these come before any lighting seen on the character in the reference images):
Light the character with soft, even, diffused light from the front, like gentle light bouncing around the room. No directional light from the window on the character: no rim light, no backlight, no glowing or bright golden or white edges on the hair, shoulders or clothing, and no light patches on the hair. The left and right sides of the hair are lit about equally, with soft natural shading. The light from the window is added later by the game.
Draw the hair as soft, gathered locks with soft layered tips. No single thin hairs or thin loops of hair floating away from the hair.
Keep a clean outline around the hair and the body, with no leftover background color at the edges.
Keep the same line quality, level of detail, color saturation and soft shading as the approved images of this game.
```
