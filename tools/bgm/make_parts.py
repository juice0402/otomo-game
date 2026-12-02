"""BGM の部品を作る（作業のおとも・層を重ねる BGM のためし）

部品：
- 1音ずつの音（昼＝ピアノ・夜＝エレピ）… JS が音の高さをずらして並べる
- きらめき（昼＝チェレスタ・夜＝ビブラフォン）… 高い音を1音ずつ
- 土台の和音（パッド）のループ（昼・夜）… 16小節＝和音の2周（2周目は重ね方を少し変える）
- 休憩のつまびき（ギター）のループ … 16小節（2周目はつまむ順を変える）
- やさしいリズムのループ … 24小節（8小節ずつ、終わりの所を少し変える）
  ループの長さを層ごとにずらす（16・16・24 小節）ので、全部がそろってくり返すのは 48 小節ごと。
  伴奏・主旋律・きらめきは JS がくじで並べるので、くり返さない

ループのファイルは「1周の前に 0.5秒・後ろに 0.5秒」をつけて書く。
鳴らすときは loopStart=0.5・loopEnd=0.5+1周。mp3 の頭のすき間があっても、
つなぎ目がずれない。
mp3：1音ずつとギターは 128kbps・パッドとリズム（高い所を切ってある）は 96kbps

使い方:
  python3 make_parts.py --salamander <Salamander の mp3 のフォルダ> --sf2 <FluidR3_GM.sf2> --out <出口>
  ゲームの部品は --out audio/bgm（tools/build.mjs が assets/ へ名前に印をつけて写す）
"""
import argparse
import json
import os
import subprocess
import tempfile

import numpy as np
import soundfile as sf
from midiutil import MIDIFile
from scipy.signal import fftconvolve, butter, sosfilt

SR = 44100
BPM = 72
BEAT = 60.0 / BPM
BAR = 4 * BEAT

# 和音の1周（2小節ずつ・8小節）: Dmaj9 → Gmaj9 → Bm9 → A9sus4
PAD_CHORDS = [
    [38, 50, 57, 61, 64, 66],   # Dmaj9
    [43, 50, 54, 57, 59],       # Gmaj9
    [47, 54, 57, 61, 62],       # Bm9
    [45, 55, 59, 62, 64],       # A9sus4
]
# 2周目の重ね方（同じ和音・上の音を少し変える）
PAD_CHORDS_B = [
    [38, 50, 57, 64, 66, 69],   # Dmaj9
    [43, 50, 57, 59, 62, 66],   # Gmaj9
    [47, 54, 57, 61, 66],       # Bm9
    [45, 52, 59, 62, 64, 67],   # A9sus4
]
NOTE_ROOTS = [48, 51, 54, 57, 60, 63, 66, 69, 72, 75, 78, 81, 84, 87]  # C3〜D#6（短3度ごと）
SAL_NAMES = {48: "C3", 51: "Ds3", 54: "Fs3", 57: "A3", 60: "C4", 63: "Ds4", 66: "Fs4",
             69: "A4", 72: "C5", 75: "Ds5", 78: "Fs5", 81: "A5", 84: "C6", 87: "Ds6"}
KIRA_NOTES = [81, 83, 86, 88, 90, 93]  # A5 B5 D6 E6 F#6 A6（Dのペンタトニック）


def db(x):
    return 10 ** (x / 20.0)


def make_ir(rt60=2.2, length=2.8, pre=0.018, seed=7):
    rng = np.random.default_rng(seed)
    n = int(length * SR)
    t = np.arange(n) / SR
    ir = np.zeros((n, 2))
    lo = butter(2, 2500, "low", fs=SR, output="sos")
    hi = butter(2, 2500, "high", fs=SR, output="sos")
    for ch in range(2):
        noise = rng.standard_normal(n)
        low = sosfilt(lo, noise) * 10 ** (-3 * t / rt60)
        high = sosfilt(hi, noise) * 10 ** (-3 * t / (rt60 * 0.45)) * 0.5
        ir[:, ch] = low + high
    # 早い反射を少し
    for d, g in [(0.009, 0.5), (0.017, 0.35), (0.026, 0.3), (0.041, 0.22)]:
        k = int(d * SR)
        ir[k, 0] += g
        ir[int(k * 1.13), 1] += g
    p = int(pre * SR)
    ir = np.vstack([np.zeros((p, 2)), ir])
    ir /= np.sqrt((ir ** 2).sum(axis=0, keepdims=True))
    return ir


IR = None


def reverb(x, wet, total_len=None):
    """x: (n,2)。残響をまぜる。total_len 秒までのばす"""
    global IR
    if IR is None:
        IR = make_ir()
    n = x.shape[0] if total_len is None else int(total_len * SR)
    out = np.zeros((max(n, x.shape[0]), 2))
    out[: x.shape[0]] += x * (1 - wet * 0.35)
    for ch in range(2):
        w = fftconvolve(x[:, ch], IR[:, ch])[: out.shape[0]]
        out[: w.shape[0], ch] += w * wet
    return out[:n]


def lowpass(x, hz):
    sos = butter(2, hz, "low", fs=SR, output="sos")
    return np.stack([sosfilt(sos, x[:, c]) for c in range(2)], axis=1)


def fade_out(x, sec):
    k = int(sec * SR)
    x = x.copy()
    x[-k:] *= np.linspace(1, 0, k)[:, None] ** 2
    return x


def load(path):
    with tempfile.TemporaryDirectory() as td:
        wav = os.path.join(td, "a.wav")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-ar", str(SR), "-ac", "2", wav], check=True)
        x, _ = sf.read(wav, always_2d=True)
    return x


def trim_onset(x, thr_db=-45):
    env = np.abs(x).max(axis=1)
    idx = np.argmax(env > db(thr_db) * env.max())
    return x[max(0, idx - int(0.004 * SR)):]


def render_midi(build, sf2, length):
    """build(m) で MIDIFile に音を書く → FluidSynth で鳴らす（残響とコーラスは切る）"""
    m = MIDIFile(1, deinterleave=False)
    m.addTempo(0, 0, BPM)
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


def norm_rms(x, target_db, window=1.2, peak_db=-7):
    """はじめの window 秒の大きさをそろえる。ただし山は peak_db まで"""
    seg = x[: int(window * SR)]
    rms = np.sqrt((seg ** 2).mean()) + 1e-12
    g = min(db(target_db) / rms, db(peak_db) / (np.abs(x).max() + 1e-12))
    return x * g


def write_mp3(x, path, kbps=128):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    peak = np.abs(x).max()
    if peak > 0.97:
        raise SystemExit(f"音割れのおそれ {path} peak={peak:.2f}")
    with tempfile.TemporaryDirectory() as td:
        wav = os.path.join(td, "a.wav")
        sf.write(wav, x.astype(np.float32), SR, subtype="FLOAT")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", wav, "-codec:a", "libmp3lame",
                        "-b:a", f"{kbps}k", path], check=True)
    return peak


def rms_db(y, sec=1.0):
    return round(float(20 * np.log10(np.sqrt((y[: int(sec * SR)] ** 2).mean()) + 1e-12)), 1)


def note_sample(dry, wet, length, tail_fade):
    dry = fade_out(dry[: int((length - 1.2) * SR)], 1.0)
    out = reverb(dry, wet, total_len=length)
    return fade_out(out, tail_fade)


def loop_cut(x, cycle, xf=1.0):
    """3周ぶん鳴らした x から2周目を1周ぶん取り、終わりの xf 秒を「1周目の終わり」と
    まぜて、頭にぴったりつながるようにする。前後に 0.5秒ずつ足して返す"""
    a = int(cycle * SR)
    n = int(cycle * SR)
    y = x[a:a + n].copy()
    k = int(xf * SR)
    w = np.linspace(0, np.pi / 2, k)[:, None]
    y[n - k:] = y[n - k:] * np.cos(w) + x[a - k:a] * np.sin(w)
    p = int(0.5 * SR)
    return np.vstack([y[n - p:], y, y[:p]])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--salamander", required=True)
    ap.add_argument("--sf2", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = a.out
    man = {"bpm": BPM, "loopPad": 0.5, "notes": {}, "loops": {}}
    peaks = {}
    levels = {}

    # 昼：ピアノ（Salamander）
    for r in NOTE_ROOTS:
        x = trim_onset(load(os.path.join(a.salamander, SAL_NAMES[r] + ".mp3")))
        x = norm_rms(x, -20)
        y = note_sample(x, 0.30, 5.0, 0.6)
        peaks[f"piano/{r}"] = write_mp3(y, f"{out}/piano/n{r}.mp3")
        levels.setdefault("piano", []).append(rms_db(y))
    man["notes"]["piano"] = {"roots": NOTE_ROOTS, "path": "piano/n{r}.mp3", "db": levels["piano"]}

    # 夜：エレピ（FluidR3 の Electric Piano 1）
    for r in NOTE_ROOTS:
        def b(m, r=r):
            m.addProgramChange(0, 0, 0, 4)
            m.addNote(0, 0, r, 0, 4, 72)
        x = trim_onset(render_midi(b, a.sf2, 6.0))
        x = norm_rms(x, -20)
        y = note_sample(x, 0.30, 5.0, 0.6)
        peaks[f"ep/{r}"] = write_mp3(y, f"{out}/ep/n{r}.mp3")
        levels.setdefault("ep", []).append(rms_db(y))
    man["notes"]["ep"] = {"roots": NOTE_ROOTS, "path": "ep/n{r}.mp3", "db": levels["ep"]}

    # きらめき：昼＝チェレスタ（8）・夜＝ビブラフォン（11）
    for name, prog in [("celesta", 8), ("vibes", 11)]:
        for r in KIRA_NOTES:
            def b(m, r=r, prog=prog):
                m.addProgramChange(0, 0, 0, prog)
                m.addNote(0, 0, r, 0, 2, 64)
            x = trim_onset(render_midi(b, a.sf2, 4.5))
            x = norm_rms(x, -22, window=0.8)
            y = note_sample(x, 0.45, 4.2, 0.8)
            peaks[f"{name}/{r}"] = write_mp3(y, f"{out}/{name}/n{r}.mp3")
            levels.setdefault(name, []).append(rms_db(y))
        man["notes"][name] = {"roots": KIRA_NOTES, "path": name + "/n{r}.mp3", "db": levels[name]}

    # 土台の和音（パッド）：16小節（A の重ね方 → B の重ね方）。3周鳴らして2周目を切る
    cycle = 16 * BAR
    for name, progs in [("pad_day", [(89, 62), (48, 40)]), ("pad_night", [(89, 60), (94, 46)])]:
        def b(m, progs=progs):
            for ch, (prog, vel) in enumerate(progs):
                m.addProgramChange(0, ch, 0, prog)
                for k in range(3):
                    for half, chords in enumerate([PAD_CHORDS, PAD_CHORDS_B]):
                        for i, chord in enumerate(chords):
                            start = (k * 16 + half * 8 + i * 2) * 4
                            for j, n in enumerate(chord):
                                v = vel - (8 if n < 48 else 0) - (3 if half else 0)
                                m.addNote(0, ch, n, start + j * 0.06, 8 + 0.5, v)
        x = render_midi(b, a.sf2, 3 * cycle + 4)
        x = lowpass(x, 3800)
        x = reverb(x, 0.35)
        x = loop_cut(x, cycle)
        x = x / np.sqrt((x ** 2).mean()) * db(-21)
        peaks[name] = write_mp3(x, f"{out}/{name}.mp3", kbps=96)
        man["loops"][name] = {"path": name + ".mp3", "cycle": cycle}

    # 休憩：ギターのつまびき（Dmaj7 → Gmaj7 → Em9 → A7sus4・2小節ずつ）
    BREAK = [
        [50, 57, 61, 66, 69],  # Dmaj7
        [43, 50, 54, 59, 62],  # Gmaj7
        [40, 54, 55, 59, 62],  # Em9
        [45, 52, 55, 59, 62],  # A7sus4
    ]
    pats = [[(0, 0), (0.5, 2), (1, 3), (1.5, 4), (2, 1), (2.5, 3), (3, 2), (3.5, 4)],
            [(0, 0), (0.5, 3), (1, 2), (1.5, 4), (2, 1), (2.5, 4), (3, 3), (3.5, 2)]]  # 2周目はつまむ順を変える

    def b(m):
        m.addProgramChange(0, 0, 0, 24)
        for k in range(3):
            rng = np.random.default_rng(3)  # 毎周おなじゆらぎ
            for half, pat in enumerate(pats):
                for i, chord in enumerate(BREAK):
                    for bar in range(2):
                        base = (k * 16 + half * 8 + i * 2 + bar) * 4
                        for t, idx in pat:
                            v = int(52 + (8 if t in (0, 2) else 0) + rng.integers(-5, 5))
                            m.addNote(0, 0, chord[idx], base + t + rng.uniform(0, 0.02), 1.4, v)
    x = render_midi(b, a.sf2, 3 * cycle + 4)
    x = reverb(x, 0.30)
    x = loop_cut(x, cycle)
    x = x / np.sqrt((x ** 2).mean()) * db(-21)
    peaks["break"] = write_mp3(x, f"{out}/break.mp3")
    man["loops"]["break"] = {"path": "break.mp3", "cycle": cycle}

    # やさしいリズム（24小節＝2小節の形を12回）：キック・リム・シェイカー
    # 8小節ごとの終わりはキックを減らしてリムを2つ。2つ目の8小節は、ときどき2つ目のキックをぬく
    rcycle = 24 * BAR

    def b(m):
        for k in range(3):
            for u in range(12):
                base = k * 96 + u * 8
                end, mid = u % 4 == 3, u // 4 == 1 and u % 2 == 1
                kicks = (0, 2.5, 4) if end else (0, 4, 6.5, 7.5) if mid else (0, 2.5, 4, 6.5, 7.5)
                for t in kicks:
                    m.addNote(0, 9, 36, base + t, 0.5, 58 if t in (0, 4) else 40)
                for t in (1, 3, 5, 6.5, 7) if end else (1, 3, 5, 7):
                    m.addNote(0, 9, 37, base + t, 0.3, 28 if t == 6.5 else 34)
                for i in range(16):
                    m.addNote(0, 9, 82, base + i * 0.5, 0.3, (26 if end else 30) if i % 2 else 40)
    x = render_midi(b, a.sf2, 3 * rcycle + 2)
    x = lowpass(x, 3000)
    x = reverb(x, 0.12)
    x = loop_cut(x, rcycle)
    x = x / np.abs(x).max() * db(-6)
    peaks["rhythm"] = write_mp3(x, f"{out}/rhythm.mp3", kbps=96)
    man["loops"]["rhythm"] = {"path": "rhythm.mp3", "cycle": rcycle}

    with open(f"{out}/bgm.json", "w") as f:
        json.dump(man, f, ensure_ascii=False, indent=1)
    worst = max(peaks.items(), key=lambda kv: kv[1])
    print(f"ok {len(peaks)} files, max peak {worst[0]} {worst[1]:.2f}")


if __name__ == "__main__":
    main()
