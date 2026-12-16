"""Sintetiza los micro-SFX del reel con la biblioteca estándar (sin licencias de terceros).

Uso: python3 scripts/sfx.py  → escribe public/sfx/{whoosh,tick,pop}.wav
"""

import math
import random
import struct
import wave
from pathlib import Path

RATE = 48000
OUT = Path(__file__).resolve().parent.parent / "public" / "sfx"


def write(name: str, samples: list[float]) -> None:
    peak = max(abs(s) for s in samples) or 1.0
    frames = b"".join(struct.pack("<h", int(32767 * 0.9 * s / peak)) for s in samples)
    with wave.open(str(OUT / f"{name}.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(frames)


def whoosh(dur: float = 0.55) -> list[float]:
    """Ruido blanco filtrado con un paso bajo que se abre y se cierra (barrido)."""
    rng = random.Random(7)
    n = int(RATE * dur)
    out, y = [], 0.0
    for i in range(n):
        t = i / n
        cutoff = 300 + 5200 * math.sin(math.pi * t) ** 2
        a = 1 - math.exp(-2 * math.pi * cutoff / RATE)
        y += a * (rng.uniform(-1, 1) - y)
        env = math.sin(math.pi * t) ** 1.6
        out.append(y * env)
    return out


def tone(freq: float, dur: float, decay: float, click: float) -> list[float]:
    """Seno con caída exponencial y un transitorio corto de ataque."""
    n = int(RATE * dur)
    out = []
    for i in range(n):
        t = i / RATE
        body = math.sin(2 * math.pi * freq * t * (1 + 0.6 * math.exp(-t * 60))) * math.exp(
            -t / decay
        )
        out.append(body + click * math.exp(-t * 900) * (1 if i % 2 else -1))
    return out


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    write("whoosh", whoosh())
    write("tick", tone(1800, 0.09, 0.018, 0.5))
    write("pop", tone(880, 0.12, 0.03, 0.15))
