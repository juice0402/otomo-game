# BGM（層を重ねる作り・12/2 ためし）

決まり：コードの曲で層を重ねる。土台の和音・ゆれる伴奏・主旋律（カード）・きらめき・リズム（設定でオンオフ）・休憩の音。ポモドーロ25分の波（入る・のる・深く・あと少し・しめ）と休憩、ふだんの波。昼（ピアノ）と夜（エレピ）。

## 部品を作る（`make_parts.py`）
```
# ピアノの音（Salamander Grand Piano・Alexander Holm・CC BY 3.0）を GitHub の写しから取る（Tonejs/audio efd8296 の salamander/）
git clone --depth 1 --filter=blob:none --sparse https://github.com/Tonejs/audio /tmp/tonejs-audio
git -C /tmp/tonejs-audio sparse-checkout set salamander
# FluidSynth と FluidR3_GM（apt の fluidsynth・fluid-soundfont-gm）、pip の midiutil numpy scipy soundfile
python3 -I tools/bgm/make_parts.py --salamander /tmp/tonejs-audio/salamander --sf2 /usr/share/sounds/sf2/FluidR3_GM.sf2 --out tools/bgm/try/bgm
```
- 1音ずつの音（短3度ごと・JS が高さをずらす）と、ループ（前後に 0.5秒つき・`loopStart=0.5`・`loopEnd=0.5+cycle`）。残響は焼きこみ（CPU を使わない）
- 72 BPM・和音の1周は8小節（Dmaj9 → Gmaj9 → Bm9 → A9sus4）。主旋律ときらめきは D のペンタトニック

## ためしのページ（`try/index.html`）
- アーティファクト「BGM のためし」https://claude.ai/artifact/6Xnnnph9PsbbSZERG5zBmJ （部品は try/bgm/ に作ってから publish。mp3 はリポジトリに入れていない）
- 鳴らし方（ゲームの src/bgm.js のもと）：先読み 2.5 秒の予約・バスごとの音量・主旋律はくじ（直前3枚は出ない）・強さ・左右・こもり具合を毎回少し変える
