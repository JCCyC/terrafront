#!/usr/bin/env python3
"""Sound effects for the PSG, one table per frame rate (60 and 50 Hz).

SHOT_60, SHOT_50: the player's laser, a "cheeoom" SHOT_SECS long on one
channel. A burst of noise mixed with the tone for the first
SHOT_NOISE_SECS ("ch"), then the tone falls from SHOT_F0 to SHOT_F1 Hz.
The fall is exponential in time^SHOT_CURVE, so it lingers high ("ee")
and then drops fast ("oom"). The volume holds at SHOT_V0 and fades to
SHOT_V1 over the last part. Each frame plays the values at its middle.
Per frame: volume (1..15), tone period (2 bytes), mixer bits to switch on
(SHOT_NOISE_BIT for the noise, else 0); a 0 volume ends the table.
Also SHOT_NOISE (the noise period, R6).

The explosions, all on channel C (main.asm's exp_start picks by priority).
Per frame: volume (1..15), noise period, tone period (2 bytes); with
EXP_NO_TONE set in the noise period's byte, noise alone, and no tone
period follows (2 bytes a frame). A 0 volume ends the table.

DEATH_60, DEATH_50: a free enemy dying, Skyfighter's
ship-blown-up sound (its sfx.py's BOOM_SHIP, the same generator and
values: U-boat Killer's "water, loud" explosion), DEATH_SECS long. PSG
noise gated by a low tone on the same channel (the PSG ANDs tone and
noise when both are on), for a rumble. The top volume is held DEATH_HOLD
s, then fades linearly in PSG steps to 0 at the end; along the way the
noise period rises from its start value to its end value and the tone
falls exponentially (down to the PSG's lowest, 27.3 Hz, where it stays),
so the pitch drops. DEATH_FRAMES_60/50.

BREAK_60, BREAK_50: an enemy pair breaking up, a boss hit: U-boat
Killer's "miss" (its BOOM_WATER, a depth charge exploding on the seabed
with no sub near; Skyfighter's BOOM_ROCK, the same tables): the death
sound's generator with a lower top volume, BREAK_SECS long.
BREAK_FRAMES_60/50.

BLAST_60, BLAST_50: a player ship dying, louder and harsher: noise alone
(no tone gating it, which halves it), the top volume held BLAST_HOLD s,
then a linear fade to BLAST_SECS; the noise period rises from BLAST_N0 to
BLAST_N1 (brighter than the death sound's), every other frame
BLAST_CRACKLE more (31, the PSG's most, at most), for a rasp.
BLAST_FRAMES_60/50.

ROAR_60, ROAR_50: a boss dying, the blast's generator, as loud but
lower-pitched and longer (ROAR_*). ROAR_FRAMES_60/50.

BONUS_60, BONUS_50: a reserve ship gained, a "happy beep" BONUS_SECS long
on channel A (it wins over the shot there): a quick rising arpeggio of
BONUS_NOTES (Hz), square tone only, each note BONUS_V0 on its first frame
and BONUS_V1 after (a short "ping" each). Per frame: volume (1..15), tone
period (2 bytes); a 0 volume ends the table. BONUS_FRAMES_60/50.

The siren, the background "wee-ooo" of a game (channel B, square tone):
SIREN_PAIRS pitch pairs, each gliding from its low pitch up an octave and
back (even to the ear, eased at the ends: a cosine), the low ones from
SIREN_LOW to SIREN_LOW_TOP Hz in equal steps to the ear. Both rates share
the tables: SIREN_PERIODS, tone periods SIREN_GRID to the octave from
SIREN_LOW up; SIREN_GLIDE, 64 entries, half a cycle's way up as entries of
SIREN_PERIODS; pair k starts SIREN_PAIR_STEP*k entries up. A cycle is
65536 phase steps: SIREN_WAVE_60/50 and SIREN_BOSS_60/50 a frame (a cycle
in SIREN_SECS, in a boss fight SIREN_BOSS_SPEED times as fast).
Writes sjasmplus source to stdout.
"""
import math
import sys

PSG_CLOCK = 1789773         # Hz: half the 3.579545 MHz master clock
SHOT_SECS = 0.25
SHOT_F0, SHOT_F1 = 2400.0, 160.0
SHOT_CURVE = 1.6
SHOT_NOISE_SECS = 0.035
SHOT_V0, SHOT_V1 = 15, 5
SHOT_FADE_FROM = 0.4        # fraction of the sound where the fade starts
SHOT_NOISE = 2              # noise period: a high hiss
SHOT_NOISE_BIT = 0x08       # mixer bit 3: channel A's noise (0 = on)

DEATH_SECS = 1.4
DEATH_HOLD = 0.05           # s at the top volume
DEATH_TOP = 15
DEATH_N0, DEATH_N1 = 18, 31  # noise period, start and end
DEATH_F0, DEATH_F1 = 55.0, 22.5  # tone Hz, start and end

BREAK_SECS = 0.8
BREAK_TOP = 13
BREAK_N0, BREAK_N1 = 20, 31
BREAK_F0, BREAK_F1 = 50.0, 25.0

BLAST_SECS = 1.4
BLAST_HOLD = 0.35           # s at the top volume
BLAST_TOP = 15
BLAST_N0, BLAST_N1 = 6, 20  # noise period, start and end ...
BLAST_CRACKLE = 8           # ... and this much more every other frame
ROAR_SECS = 1.8
ROAR_HOLD = 0.5
ROAR_TOP = 15
ROAR_N0, ROAR_N1 = 22, 31
ROAR_CRACKLE = 9
EXP_NO_TONE = 0x80          # in the noise period's byte: noise alone

BONUS_SECS = 0.25
BONUS_NOTES = (1046.5, 1318.5, 1568.0, 2093.0)  # C6 E6 G6 C7
BONUS_V0, BONUS_V1 = 14, 11

SIREN_PAIRS = 5
SIREN_LOW, SIREN_LOW_TOP = 200.0, 600.0     # Hz: the first and last pairs' low pitch
SIREN_SECS = 1.2            # a wee-ooo
SIREN_BOSS_SPEED = 1.5
SIREN_GRID = 48             # pitches an octave (25 cents apart)


def shot(fps):
    n = int(SHOT_SECS * fps + 0.5)
    rows = []
    for i in range(n):
        t = (i + 0.5) / n
        f = SHOT_F0 * (SHOT_F1 / SHOT_F0) ** (t ** SHOT_CURVE)
        period = round(PSG_CLOCK / 16 / f)
        u = max(0.0, (t - SHOT_FADE_FROM) / (1 - SHOT_FADE_FROM))
        vol = round(SHOT_V0 + (SHOT_V1 - SHOT_V0) * u)
        noise = SHOT_NOISE_BIT if (i + 0.5) / fps < SHOT_NOISE_SECS else 0
        assert 1 <= vol <= 15 and 0 < period < 4096
        rows.append((vol, period, noise, f))
    return rows


def boom(fps, secs, top, n0, n1, f0, f1):
    n = round(secs * fps)
    hold = round(DEATH_HOLD * fps)
    rows = []
    for i in range(n):
        u = i / (n - 1)
        noise = round(n0 + (n1 - n0) * u)
        f = f0 * (f1 / f0) ** u
        period = min(4095, round(PSG_CLOCK / 16 / f))  # 27.3 Hz at the lowest
        vol = top if i < hold else round(top * (n - i) / (n - hold))
        vol = max(1, min(15, vol))
        assert 1 <= noise <= 31 and period < 4096
        rows.append((vol, noise, period, f))
    return rows


def blast(fps, secs=BLAST_SECS, hold=BLAST_HOLD, top=BLAST_TOP, n0=BLAST_N0, n1=BLAST_N1, crackle=BLAST_CRACKLE):
    n = round(secs * fps)
    hold = round(hold * fps)
    rows = []
    for i in range(n):
        noise = min(31, round(n0 + (n1 - n0) * i / (n - 1)) + crackle * (i & 1))
        vol = top if i < hold else max(1, round(top * (n - i) / (n - hold)))
        assert 1 <= noise <= 31 and 1 <= vol <= 15
        rows.append((vol, noise))
    return rows


def roar(fps):
    return blast(fps, ROAR_SECS, ROAR_HOLD, ROAR_TOP, ROAR_N0, ROAR_N1, ROAR_CRACKLE)


def bonus(fps):
    n = int(BONUS_SECS * fps + 0.5)
    rows = []
    last = -1
    for i in range(n):
        k = int((i + 0.5) / n * len(BONUS_NOTES))
        f = BONUS_NOTES[k]
        period = round(PSG_CLOCK / 16 / f)
        vol = BONUS_V0 if k != last else BONUS_V1
        last = k
        assert 1 <= vol <= 15 and 0 < period < 4096
        rows.append((vol, period, f))
    return rows


def main():
    print('; Generated by sfx.py: do not edit')
    print(f'SHOT_NOISE      equ {SHOT_NOISE}')
    print(f'SHOT_NOISE_BIT  equ {SHOT_NOISE_BIT:#04x}')
    for fps in (60, 50):
        rows = shot(fps)
        print(f'SHOT_FRAMES_{fps}  equ {len(rows)}')
        print(f'SHOT_{fps}:')
        for vol, period, noise, f in rows:
            print(f'        db {vol},{period & 255},{period >> 8},{noise:#04x}   ; {f:4.0f} Hz')
        print('        db 0')
    booms = [('DEATH', (DEATH_SECS, DEATH_TOP, DEATH_N0, DEATH_N1, DEATH_F0, DEATH_F1)),
             ('BREAK', (BREAK_SECS, BREAK_TOP, BREAK_N0, BREAK_N1, BREAK_F0, BREAK_F1))]
    for name, args in booms:
        for fps in (60, 50):
            rows = boom(fps, *args)
            print(f'{name}_FRAMES_{fps} equ {len(rows)}')
            print(f'{name}_{fps}:')
            for vol, noise, period, f in rows:
                print(f'        db {vol},{noise},{period & 255},{period >> 8}   ; {f:5.1f} Hz')
            print('        db 0')
    print(f'EXP_NO_TONE     equ {EXP_NO_TONE:#04x}')
    for name, sound in (('BLAST', blast), ('ROAR', roar)):
        for fps in (60, 50):
            rows = sound(fps)
            print(f'{name}_FRAMES_{fps} equ {len(rows)}')
            print(f'{name}_{fps}:')
            for vol, noise in rows:
                print(f'        db {vol},EXP_NO_TONE|{noise}')
            print('        db 0')
    for fps in (60, 50):
        rows = bonus(fps)
        print(f'BONUS_FRAMES_{fps} equ {len(rows)}')
        print(f'BONUS_{fps}:')
        for vol, period, f in rows:
            print(f'        db {vol},{period & 255},{period >> 8}   ; {f:4.0f} Hz')
        print('        db 0')
    step = SIREN_GRID * math.log2(SIREN_LOW_TOP / SIREN_LOW) / (SIREN_PAIRS - 1)
    assert abs(step - round(step)) < 0.1    # (the pairs on the grid)
    step = round(step)
    print(f'SIREN_PAIRS     equ {SIREN_PAIRS}')
    print(f'SIREN_PAIR_STEP equ {step}')
    for fps in (60, 50):
        print(f'SIREN_WAVE_{fps}   equ {round(65536 / (SIREN_SECS * fps))}')
        print(f'SIREN_BOSS_{fps}   equ {round(65536 * SIREN_BOSS_SPEED / (SIREN_SECS * fps))}')
    print('SIREN_GLIDE:')
    for i in range(64):
        print(f'        db {round(SIREN_GRID * (0.5 - 0.5 * math.cos(math.pi * (i + 0.5) / 64)))}')
    print('SIREN_PERIODS:')
    for i in range(step * (SIREN_PAIRS - 1) + SIREN_GRID + 1):
        f = SIREN_LOW * 2 ** (i / SIREN_GRID)
        print(f'        dw {round(PSG_CLOCK / 16 / f)}   ; {f:6.1f} Hz')


if __name__ == '__main__':
    sys.exit(main())
