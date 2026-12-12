"""ふだんの曲（朝・昼・夜）の部品を作る（12/12 しょーくん「通常時の BGM 朝昼夜くらいは作りたい・差がわからない」）

集中（ポモドーロ）の曲は今までのまま（make_parts.py）。この道具は、ふだんの3曲の部品だけを足す：
- 朝（G・84 BPM）：ナイロンギターのつまびき＋鉄琴の主旋律＋ストリングスとベース＋シェイカー
- 昼（F・76 BPM）：ピアノの和音（今のピアノの音）＋ジャズギターの主旋律＋ベースとパッド＋ゆるいドラム
- 夜（E♭・62 BPM）：エレピ（今の音）＋ビブラフォンの主旋律＋パッドとコーラスとフレットレスベース（リズムなし）
楽譜（伴奏の形・主旋律のカード）は src/bgm-pieces.js。ループの和音はここと同じ（2小節ずつ・8小節で1周）

部品：1音ずつの音（ナイロンギター・鉄琴・ジャズギター・ビブラフォンの中音）と、ループ（8小節・前後 0.5 秒つき）
デコードしたあとのメモリをへらすため、1音は短め（3〜4秒）・ループは8小節

使い方:
  python3 -I tools/bgm/make_pieces.py --sf2 /usr/share/sounds/sf2/FluidR3_GM.sf2 --out audio/bgm
  （audio/bgm/bgm.json に足す。今までの部品はさわらない）→ node tools/build.mjs
"""
import argparse
import importlib.util
import json
import os
import subprocess
import tempfile

import numpy as np
import soundfile as sf
from midiutil import MIDIFile

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("make_parts", os.path.join(HERE, "make_parts.py"))
mp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mp)
SR = mp.SR
db = mp.db

# 3曲の和音（ループ用の重ね方とベース）。src/bgm-pieces.js の CH と同じ並び（2小節ずつ）
PIECES = {
    "asa": {
        "bpm": 84,
        "pad": [[55, 59, 62, 69], [54, 57, 62, 64], [52, 55, 59, 62], [55, 59, 62, 64]],  # G(add9) D/F# Em7 Cmaj9
        "bass": [43, 42, 40, 36],
        "fifth": [50, 45, 47, 43],  # ベースの2つ目の音（和音の5度。D/F# は F# の5度でなく A）
    },
    "hiru": {
        "bpm": 76,
        "pad": [[57, 60, 62, 65], [55, 60, 64, 67], [58, 62, 65, 69], [58, 62, 65, 67]],  # B♭maj9 Am7 Gm9 C9sus4
        "bass": [34, 33, 31, 36],
        "sev": [11, 10, 10, 10],  # ベースの7度（B♭maj7 は A＝11）
    },
    "yoru": {
        "bpm": 62,
        "pad": [[58, 62, 65, 67], [58, 62, 63, 67], [60, 63, 67, 70], [56, 60, 63, 65]],  # E♭maj9 Cm9 A♭maj9 B♭9sus4
        "bass": [39, 36, 32, 34],
    },
}


def render(build, sf2, length, bpm):
    """make_parts.render_midi と同じ（テンポだけ曲ごと）"""
    m = MIDIFile(1, deinterleave=False)
    m.addTempo(0, 0, bpm)
    build(m)
    with tempfile.TemporaryDirectory() as td:
        mid = os.path.join(td, "a.mid")
        wav = os.path.join(td, "a.wav")
        with open(mid, "wb") as f:
            m.writeFile(f)
        subprocess.run(["fluidsynth", "-ni", "-q", "-R", "0", "-C", "0", "-g", "0.5",
                        "-r", str(SR), "-T", "wav", "-F", wav, sf2, mid], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        x, _ = sf.read(wav, always_2d=True)
    n = int(length * SR)
    if x.shape[0] < n:
        x = np.vstack([x, np.zeros((n - x.shape[0], 2))])
    return x[:n]


def oneshot(sf2, out, name, prog, roots, vel, beats, length, wet, tail, man, peaks, norm=-20):
    lv = []
    for r in roots:
        def b(m, r=r):
            m.addProgramChange(0, 0, 0, prog)
            m.addNote(0, 0, r, 0, beats, vel)
        x = mp.trim_onset(render(b, sf2, length + 1.5, 120))
        x = mp.norm_rms(x, norm, window=0.8)
        y = mp.note_sample(x, wet, length, tail)
        peaks[f"{name}/{r}"] = mp.write_mp3(y, f"{out}/{name}/n{r}.mp3")
        lv.append(mp.rms_db(y))
    man["notes"][name] = {"roots": roots, "path": name + "/n{r}.mp3", "db": lv}


def loop8(sf2, out, name, bpm, build, man, peaks, *, lp=None, wet=0.3, rms=-21, peak=None, kbps=96, sat=0):
    bar = 4 * 60.0 / bpm
    cycle = 8 * bar
    x = render(build, sf2, 3 * cycle + 4, bpm)
    if sat:
        x = np.tanh(x * sat) / np.tanh(sat)  # 少しだけ丸める（昼のドラムの lo-fi）
    if lp:
        x = mp.lowpass(x, lp)
    x = mp.reverb(x, wet)
    x = mp.loop_cut(x, cycle)
    x = x / np.abs(x).max() * db(peak) if peak is not None else x / np.sqrt((x ** 2).mean()) * db(rms)
    peaks[name] = mp.write_mp3(x, f"{out}/{name}.mp3", kbps=kbps)
    man["loops"][name] = {"path": name + ".mp3", "cycle": cycle}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sf2", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out, sf2 = a.out, a.sf2
    with open(f"{out}/bgm.json") as f:
        man = json.load(f)
    peaks = {}

    # ---- 1音ずつの音 ----
    # 朝：ナイロンギター（24）のつまびき・鉄琴（9）の主旋律
    oneshot(sf2, out, "nylon", 24, [40, 43, 46, 49, 52, 55, 58, 61, 64, 67, 70], 70, 3, 3.6, 0.28, 0.5, man, peaks)
    oneshot(sf2, out, "glock", 9, [72, 75, 78, 81, 84, 87], 56, 2, 3.0, 0.4, 0.7, man, peaks, norm=-23)
    # 昼：ジャズギター（26）の主旋律
    oneshot(sf2, out, "jazzgtr", 26, [57, 60, 63, 66, 69, 72, 75, 78], 72, 3, 3.6, 0.26, 0.5, man, peaks)
    # 夜：ビブラフォン（11）の主旋律（中音。今の vibes は高い音のきらめき用）
    oneshot(sf2, out, "vib", 11, [60, 63, 66, 69, 72, 75, 78, 81], 62, 3, 4.0, 0.4, 0.7, man, peaks)

    # ---- ループ（8小節＝和音の1周。3周鳴らして2周目を切る）----
    def chords(P, k, i):
        return (k * 8 + i * 2) * 4  # 拍

    # 朝：ストリングス（48）とふんわりパッド（89）＋フィンガーベース（33）
    A = PIECES["asa"]

    def pad_asa(m):
        for ch, prog in enumerate([48, 89, 33]):
            m.addProgramChange(0, ch, 0, prog)
        for k in range(3):
            for i, c in enumerate(A["pad"]):
                s = chords(A, k, i)
                for j, n in enumerate(c):
                    m.addNote(0, 0, n, s + j * 0.05, 8.3, 38)
                    m.addNote(0, 1, n + 12 if j == 3 else n, s, 8.3, 30)
                r, f5 = A["bass"][i], A["fifth"][i]
                for t, d, v, n in [(0, 1.5, 64, r), (1.5, 0.5, 46, r), (2, 1.5, 56, f5), (4, 1.5, 62, r), (5.5, 0.5, 44, r + 12), (6, 2, 54, f5)]:
                    m.addNote(0, 2, n, s + t, d, v)
    loop8(sf2, out, "pad_asa", A["bpm"], pad_asa, man, peaks, lp=5000, wet=0.32)

    # 朝：シェイカー（82）の16分＋タンバリン（54）を2拍目と4拍目にうすく
    def rhy_asa(m):
        rng = np.random.default_rng(5)
        for k in range(3):
            for bar in range(8):
                base = (k * 8 + bar) * 4
                for i in range(16):
                    v = [40, 18, 28, 20][i % 4] + int(rng.integers(-3, 4))
                    m.addNote(0, 9, 82, base + i * 0.25, 0.2, v)
                for t in (1, 3):
                    m.addNote(0, 9, 54, base + t, 0.3, 24 if bar % 4 != 3 or t == 1 else 30)
    loop8(sf2, out, "rhy_asa", A["bpm"], rhy_asa, man, peaks, lp=7000, wet=0.18, peak=-8)

    # 昼：フィンガーベース（33）の lo-fi の線＋あたたかいパッド（89）をうすく
    H = PIECES["hiru"]

    def pad_hiru(m):
        m.addProgramChange(0, 0, 0, 33)
        m.addProgramChange(0, 1, 0, 89)
        for k in range(3):
            for i, c in enumerate(H["pad"]):
                s = chords(H, k, i)
                r, nxt = H["bass"][i], H["bass"][(i + 1) % 4]
                for t, d, v, dn in [(0, 1.25, 70, 0), (1.5, 0.4, 50, 0), (2.5, 0.75, 60, 7), (3.5, 0.4, 46, 12),
                                    (4, 2, 66, 0), (6.5, 0.75, 54, H["sev"][i]), (7.5, 0.4, 48, nxt - r + (1 if nxt < r else -1))]:
                    m.addNote(0, 0, r + dn, s + t + 0.02, d, v)
                for n in c:
                    m.addNote(0, 1, n, s, 8.2, 30)
    loop8(sf2, out, "pad_hiru", H["bpm"], pad_hiru, man, peaks, lp=3200, wet=0.2)

    # 昼：ゆるいドラム（キック・スネアのブラシのかわりに弱いスネア・ハイハットははねる）
    def rhy_hiru(m):
        rng = np.random.default_rng(9)
        sw = 0.11  # はね（裏の8分を少しおくらせる）
        for k in range(3):
            for bar in range(8):
                base = (k * 8 + bar) * 4
                last = bar % 4 == 3
                for t in ((0, 2.5) if not last else (0, 1.75, 2.5)):
                    m.addNote(0, 9, 36, base + t, 0.4, 62 if t == 0 else 50)
                for t in (1, 3):
                    m.addNote(0, 9, 38, base + t + 0.01, 0.3, 34)
                for i in range(8):
                    t = i * 0.5 + (sw if i % 2 else 0)
                    if last and i == 7:
                        m.addNote(0, 9, 46, base + t, 0.4, 26)
                        continue
                    m.addNote(0, 9, 42, base + t, 0.2, (30 if i % 2 == 0 else 20) + int(rng.integers(-3, 4)))
    loop8(sf2, out, "rhy_hiru", H["bpm"], rhy_hiru, man, peaks, lp=4200, wet=0.14, peak=-7, sat=1.6)

    # 夜：あたたかいパッド（89）＋コーラス（52）をうすく＋フレットレスベース（35）を長く
    Y = PIECES["yoru"]

    def pad_yoru(m):
        for ch, prog in enumerate([89, 52, 35]):
            m.addProgramChange(0, ch, 0, prog)
        for k in range(3):
            for i, c in enumerate(Y["pad"]):
                s = chords(Y, k, i)
                for j, n in enumerate(c):
                    m.addNote(0, 0, n, s + j * 0.08, 8.4, 46)
                    if j in (1, 3):
                        m.addNote(0, 1, n, s + 0.3, 8.0, 26)
                m.addNote(0, 2, Y["bass"][i], s, 5.5, 56)
                m.addNote(0, 2, Y["bass"][i] + 7, s + 6, 2.2, 40)
    loop8(sf2, out, "pad_yoru", Y["bpm"], pad_yoru, man, peaks, lp=3400, wet=0.42)

    man["pieces"] = {k: v["bpm"] for k, v in PIECES.items()}
    with open(f"{out}/bgm.json", "w") as f:
        json.dump(man, f, ensure_ascii=False, indent=1)
    worst = max(peaks.items(), key=lambda kv: kv[1])
    print(f"ok {len(peaks)} files, max peak {worst[0]} {worst[1]:.2f}")


if __name__ == "__main__":
    main()
