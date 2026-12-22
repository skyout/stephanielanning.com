"""
Soft instrumental arrangement of "Silent Night" (Franz Xaver Gruber, 1818 - public domain), synthesized from scratch:
music box / celesta melody, harp arpeggios, warm string pad, soft bass, gentle chimes, hall reverb.
Rendered as a seamless loop (the reverb tail wraps around), so it can play on repeat under the card.

  python scene/compose_music.py [output.mp3]     (default: scene/out/silent-night.mp3; needs ffmpeg)
"""
import numpy as np, os, subprocess, sys

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out', 'silent-night.mp3')
os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)

SR = 44100
BPM = 72.0
BEAT = 60.0 / BPM
KEY = 5            # transpose from C to F major for a warmer register
rng = np.random.default_rng(3)

def hz(n): return 440.0 * 2 ** ((n - 69) / 12)
N = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}
def midi(s):       # 'G4', 'Bb3', 'F#5'
    acc = 1 if '#' in s else (-1 if 'b' in s[1:] else 0)
    return 12 * (int(s[-1]) + 1) + N[s[0]] + acc + KEY

# melody (C major, 3/4): (note, beats)
MEL = [('G4', 1.5), ('A4', .5), ('G4', 1), ('E4', 3),
       ('G4', 1.5), ('A4', .5), ('G4', 1), ('E4', 3),
       ('D5', 2), ('D5', 1), ('B4', 3),
       ('C5', 2), ('C5', 1), ('G4', 3),
       ('A4', 2), ('A4', 1), ('C5', 1.5), ('B4', .5), ('A4', 1),
       ('G4', 1.5), ('A4', .5), ('G4', 1), ('E4', 3),
       ('A4', 2), ('A4', 1), ('C5', 1.5), ('B4', .5), ('A4', 1),
       ('G4', 1.5), ('A4', .5), ('G4', 1), ('E4', 3),
       ('D5', 2), ('D5', 1), ('F5', 1.5), ('D5', .5), ('B4', 1),
       ('C5', 3), ('E5', 3),
       ('C5', 1), ('G4', 1), ('E4', 1), ('G4', 1.5), ('F4', .5), ('D4', 1),
       ('C4', 3), ('R', 3)]
# one chord per bar (24 bars)
CH = ['C', 'C', 'C', 'C', 'G7', 'G', 'C', 'C', 'F', 'F', 'C', 'C', 'F', 'F', 'C', 'C', 'G', 'G7', 'C', 'Am', 'C', 'G7', 'C', 'C']
CHORDS = {'C': ['C3', 'G3', 'C4', 'E4'], 'G': ['G2', 'D3', 'G3', 'B3'], 'G7': ['G2', 'D3', 'F3', 'B3'],
          'F': ['F2', 'C3', 'F3', 'A3'], 'Am': ['A2', 'E3', 'A3', 'C4']}
BARS = len(CH); VERSE = BARS * 3 * BEAT

def env(n, a, d):
    t = np.arange(n) / SR
    return np.minimum(1, t / a) * np.exp(-t / d)

def music_box(f, dur, vel):
    n = int((dur + 5.0) * SR); t = np.arange(n) / SR
    s = (np.sin(2 * np.pi * f * t) * 1.0 + np.sin(2 * np.pi * f * 2.0 * t) * 0.32 * np.exp(-t / 0.6)
         + np.sin(2 * np.pi * f * 3.01 * t) * 0.12 * np.exp(-t / 0.3) + np.sin(2 * np.pi * f * 4.2 * t) * 0.05 * np.exp(-t / 0.15))
    return s * env(n, 0.004, 1.3) * vel

def harp(f, vel):
    n = int(3.0 * SR); t = np.arange(n) / SR
    s = sum(np.sin(2 * np.pi * f * k * t) * (0.6 / k ** 1.6) * np.exp(-t * (0.8 + 0.9 * k)) for k in range(1, 7))
    return s * env(n, 0.006, 1.6) * vel

def pad(freqs, dur, vel):
    n = int((dur + 1.2) * SR); t = np.arange(n) / SR; s = np.zeros(n)
    for f in freqs:
        for det in (-0.12, 0.0, 0.13):           # gently detuned voices
            ff = f * 2 ** (det / 12); ph = rng.uniform(0, 6.28)
            s += np.sin(2 * np.pi * ff * t + ph) + 0.25 * np.sin(2 * np.pi * 2 * ff * t + ph) + 0.08 * np.sin(2 * np.pi * 3 * ff * t + ph)
    a = np.minimum(1, t / 0.9); r = np.clip((dur + 1.2 - t) / 1.2, 0, 1)
    trem = 1 + 0.05 * np.sin(2 * np.pi * 4.6 * t)
    return s * a * r * trem * vel / (3 * len(freqs))

def chime(f, vel):
    n = int(7.0 * SR); t = np.arange(n) / SR
    s = np.sin(2 * np.pi * f * t) + 0.5 * np.sin(2 * np.pi * f * 2.76 * t) * np.exp(-t / 0.8) + 0.25 * np.sin(2 * np.pi * f * 5.4 * t) * np.exp(-t / 0.4)
    return s * env(n, 0.002, 1.8) * vel

def put(buf, start, sig):
    f = min(len(sig), int(0.25 * SR)); sig = sig.copy(); sig[-f:] *= 0.5 * (1 + np.cos(np.linspace(0, np.pi, f)))   # fade every note out: no clicks
    i = int(start * SR); j = min(len(buf), i + len(sig))
    if j > i: buf[i:j] += sig[:j - i]
    if i + len(sig) > len(buf):                   # wrap the tail into the start: seamless loop
        rest = sig[len(buf) - i:]; buf[:len(rest)] += rest

def render_verse(buf, t0, v):
    # melody: verse 1 music box; verse 2 music box + soft octave-down doubling
    t = t0
    for (nt, b) in MEL:
        d = b * BEAT
        if nt != 'R':
            m = midi(nt); put(buf, t, music_box(hz(m + 12), d, 0.26))
            if v == 1: put(buf, t + 0.012, harp(hz(m), 0.16))
        t += d
    for bar, c in enumerate(CH):
        tb = t0 + bar * 3 * BEAT; notes = [midi(x) for x in CHORDS[c]]
        put(buf, tb, pad([hz(m) for m in notes[1:]], 3 * BEAT, 0.12 if v == 0 else 0.15))
        put(buf, tb, harp(hz(notes[0]), 0.36))                                  # soft bass on the downbeat
        arp = [notes[1], notes[2], notes[3], notes[2] + 12, notes[3], notes[2]]  # gentle eighth-note harp arpeggio
        for k, m in enumerate(arp):
            if v == 0 and k % 2: continue                                       # sparser the first time through
            put(buf, tb + k * BEAT / 2, harp(hz(m + 12), 0.075))
        if bar % 4 == 3: put(buf, tb + 2 * BEAT, chime(hz(notes[2] + 24), 0.035))  # a little sparkle every phrase

def reverb_ir(sec=3.2):
    n = int(sec * SR); t = np.arange(n) / SR
    ir = rng.normal(0, 1, (2, n)) * np.exp(-t / 0.85)
    for c in range(2): ir[c] = np.convolve(ir[c], np.ones(7) / 7, 'same')   # darker, softer tail
    ir[:, :int(0.012 * SR)] = 0
    return ir / np.abs(ir).sum(axis=1, keepdims=True) * 14

L = int(2 * VERSE * SR)
dry = np.zeros(L)
render_verse(dry, 0.0, 0); render_verse(dry, VERSE, 1)
ir = reverb_ir()
out = np.zeros((2, L))
F = np.fft.rfft(dry, L)
for c in range(2):                                   # circular convolution: the reverb tail wraps, so the loop is seamless
    wet = np.fft.irfft(F * np.fft.rfft(ir[c], L), L)
    pan = 0.04 if c == 0 else -0.04
    out[c] = dry * (0.72 + pan) + wet * 0.42
out /= np.abs(out).max() / 0.6                       # leave headroom; soft background level
pcm = (out.T * 32767).astype('<i2').tobytes()
p = subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 's16le', '-ar', str(SR), '-ac', '2', '-i', '-',
                    '-c:a', 'libmp3lame', '-b:a', '160k', OUT], input=pcm)
p.check_returncode()
print('wrote %s (%.0f s loop)' % (OUT, L / SR))
