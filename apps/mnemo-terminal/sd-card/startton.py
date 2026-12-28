"""Makes the start sound: a disk drive, a home computer chip, a modem handshake, "connected".

Everything is calculated here, no recording is used. Writes startton.wav (16 kHz, mono).
"""
import math, random, struct, sys, wave

R = 16000
random.seed(64)
out = [0.0] * int(R * 3.8)


def add(start, dur, f, vol, attack=0.004, release=0.02):
    n, at = int(dur * R), int(start * R)
    for i in range(n):
        t = i / R
        env = min(1, t / attack, (dur - t) / release)
        out[at + i] += vol * max(0, env) * f(t)


def pulse(freq, width=lambda t: 0.5):
    """Pulse wave as in the old sound chips; the partials end below 7 kHz, so nothing rasps."""
    def f(t):
        w, s = width(t), 0.0
        for k in range(1, int(min(24, 7000 / freq)) + 1):
            s += math.sin(math.pi * k * w) / k * math.cos(2 * math.pi * k * freq * t)
        return s * 0.7
    return f


def tones(*freqs):
    return lambda t: sum(math.sin(2 * math.pi * f * t) for f in freqs) / len(freqs)


def note(n):                                   # semitones from A4
    return 440 * 2 ** (n / 12)


# 1. The chip: chords broken into 20 ms steps, climbing, with a moving pulse width
sweep = lambda t0: (lambda t: 0.5 + 0.3 * math.sin(2 * math.pi * 2.5 * (t0 + t)))
LEAD = 0.55                                    # the drive is alone first
at = LEAD
for base in (-9, -4, -2, 3):                   # C, F, G, C
    for i in range(9):
        add(at, 0.021, pulse(note(base + (0, 4, 7)[i % 3]), sweep(at)), 0.42, 0.001, 0.002)
        at += 0.02
add(at, 0.16, pulse(note(3), sweep(at)), 0.4, 0.002, 0.12)

# 2. The modem: three quick dialling tones, answer tone, chirping, scrambled data
t = LEAD + 0.97
for low, high in ((770, 1336), (697, 1477), (941, 1336)):
    add(t, 0.065, tones(low, high), 0.4)
    t += 0.085
add(t + 0.03, 0.22, tones(2100), 0.26)
t += 0.27
phase = [0.0]


def chirp(_):
    bit = chirp.bits[int(_ * 75) % len(chirp.bits)]
    phase[0] += 2 * math.pi * (2225 if bit else 1270) / R
    return math.sin(phase[0])


chirp.bits = [random.random() < 0.5 for _ in range(64)]
add(t, 0.30, chirp, 0.3)
t += 0.30
low1 = low2 = 0.0


def data(_):
    """Noise around the 1800 Hz carrier, like a line full of data."""
    global low1, low2
    low1 += 0.35 * (random.uniform(-1, 1) - low1)
    low2 += 0.35 * (low1 - low2)
    return 2.6 * low2 * math.sin(2 * math.pi * 1800 * _) + 0.25 * math.sin(2 * math.pi * 1200 * _)


add(t, 0.42, data, 0.42, 0.01, 0.06)
t += 0.46

# 3. Connected
add(t, 0.09, pulse(note(10)), 0.4, 0.002, 0.03)
add(t + 0.1, 0.38, pulse(note(15), lambda x: 0.5 - 0.3 * x), 0.42, 0.002, 0.34)

# 4. The disk drive under all of it: motor, turning disk, and the head stepping from track to track
total = t + 0.55
hiss = [0.0, 0.0]


def motor(x):
    hiss[0] = random.uniform(-1, 1)
    hiss[1] += 0.35 * (hiss[0] - hiss[1])                       # only what lies above about 1 kHz
    turn = 0.6 + 0.4 * math.sin(2 * math.pi * 5 * x)            # 300 turns a minute
    whirr = 0.5 * math.sin(2 * math.pi * 600 * x) + 0.4 * math.sin(2 * math.pi * 1200 * x) + 0.3 * math.sin(2 * math.pi * 1800 * x)
    return whirr * 0.35 + (hiss[0] - hiss[1]) * 0.8 * turn


def step(start, vol):
    """One step of the head: a short, bright click."""
    a, b, c = (f * random.uniform(0.96, 1.04) for f in (1150, 2700, 4600))
    add(start, 0.016, lambda x: math.exp(-x * 320) * (0.7 * math.sin(2 * math.pi * a * x) + math.sin(2 * math.pi * b * x)
        + 0.8 * math.sin(2 * math.pi * c * x) + 0.8 * random.uniform(-1, 1)), vol * 1.15, 0.0002, 0.003)


add(0, total, motor, 0.10, 0.25, 0.35)
for start, count, gap, vol in ((0.08, 9, 0.021, 0.50), (0.33, 5, 0.030, 0.55),        # finds track 0
                               (0.80, 3, 0.055, 0.26), (1.17, 6, 0.024, 0.26), (1.62, 2, 0.070, 0.30),
                               (2.05, 7, 0.022, 0.28), (2.42, 3, 0.050, 0.28), (2.75, 5, 0.026, 0.28)):
    for i in range(count):
        step(start + i * gap, vol)

peak = max(map(abs, out))
end = int((t + 0.55) * R)
with wave.open(sys.argv[1] if len(sys.argv) > 1 else "startton.wav", "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(R)
    w.writeframes(b"".join(struct.pack("<h", int(s / peak * 0.6 * 32767)) for s in out[:end]))
