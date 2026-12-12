# BGM（層を重ねる作り・12/2 ためし → ゲームに組みこみ）

決まり：コードの曲で層を重ねる。土台の和音・ゆれる伴奏・主旋律（カード）・きらめき・リズム（設定でオンオフ）・休憩の音。ポモドーロ25分の波（入る・のる・深く・あと少し・しめ）と休憩、ふだんの波。昼（ピアノ）と夜（エレピ）。

## 部品を作る（`make_parts.py`）
```
# ピアノの音（Salamander Grand Piano・Alexander Holm・CC BY 3.0）を GitHub の写しから取る（Tonejs/audio efd8296 の salamander/）
git clone --depth 1 --filter=blob:none --sparse https://github.com/Tonejs/audio /tmp/tonejs-audio
git -C /tmp/tonejs-audio sparse-checkout set salamander
# FluidSynth と FluidR3_GM（apt の fluidsynth・fluid-soundfont-gm）、pip の midiutil numpy scipy soundfile
python3 -I tools/bgm/make_parts.py --salamander /tmp/tonejs-audio/salamander --sf2 /usr/share/sounds/sf2/FluidR3_GM.sf2 --out audio/bgm
node tools/build.mjs
```
- ゲームの部品は `audio/bgm/`（リポジトリに入れる・全部で 6.1MB）。ビルドが assets/ へ名前に印をつけて写す。ためしのページは `--out tools/bgm/try/bgm`（リポジトリに入れない）
- 1音ずつの音（短3度ごと・JS が高さをずらす）と、ループ（前後に 0.5秒つき・`loopStart=0.5`・`loopEnd=0.5+cycle`）。残響は焼きこみ（CPU を使わない）
- ループの長さを層ごとにずらす：パッド 16 小節（2周目は重ね方を変える）・休憩 16 小節（2周目はつまむ順を変える）・リズム 24 小節（8小節ごとの終わりを変える）。12/2 の組みこみで 8・8・2 小節からのばした
- 72 BPM・和音の1周は8小節（Dmaj9 → Gmaj9 → Bm9 → A9sus4）。主旋律ときらめきは D のペンタトニック

## ためしのページ（`try/index.html`）
- アーティファクト「BGM のためし」https://claude.ai/artifact/6Xnnnph9PsbbSZERG5zBmJ （部品は try/bgm/ に作ってから publish。mp3 はリポジトリに入れていない）
- 鳴らし方（ゲームの src/bgm.js のもと）：先読み 2.5 秒の予約・バスごとの音量・主旋律はくじ（直前3枚は出ない）・強さ・左右・こもり具合を毎回少し変える

## ゲーム（`src/bgm-score.js`・`src/bgm.js`・`src/bgm-play.js`）
- 楽譜と場面の音量は、ためしのページのまま。場面はポモドーロの25分の波（集中の長さに合わせてのばす）・休憩・ふだんの波。変わるときは 8〜12 秒でまぜる
- 昼と夜の楽器は、夜の濃さでまぜる（夕方は両方が少しずつ）
- 先読みは見えるとき 4 秒・裏では 80 秒（設定「裏でも BGM を鳴らす」）

## ふだんの曲（朝・昼・夜・12/12）
```
# FluidSynth と FluidR3_GM（apt の fluidsynth・fluid-soundfont-gm）、pip の midiutil numpy scipy soundfile
python3 -I tools/bgm/make_pieces.py --sf2 /usr/share/sounds/sf2/FluidR3_GM.sf2 --out audio/bgm
node tools/build.mjs
```
- しょーくん「通常時の BGM 朝昼夜くらいは作りたい・差がわからない」→ ポモドーロ中は集中の曲（今まで）・ふだんは楽器から変えた3曲
- 朝＝G・84 BPM（ナイロンギター・鉄琴・ストリングス・ベース・シェイカー）／昼＝F・76 BPM（ピアノの和音・ジャズギター・ベース・ゆるいドラム・はねる）／夜＝E♭・62 BPM（エレピ・ビブラフォン・パッド・コーラス・ベース）
- 楽譜は `src/bgm-pieces.js`。ループの和音とベースはこの道具の `PIECES`（同じ並び）。1音は 3〜4 秒・ループは 8 小節（デコードしたあとのメモリをへらす）
- 大きさは、録って集中の曲の +2〜3dB に（`vol`）。録り方：Playwright で `--autoplay-policy=no-user-gesture-required`・`OT.debug.bgm.force` で曲を決めて `b.out` を MediaRecorder へ
