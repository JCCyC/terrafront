#!/usr/bin/env python3
"""The enemy formations' loops: one cycle's places each, at TICK_RATE a second.

The first loop flies, at one constant speed, four straight legs, each the
diagonal of a box: northeast across a SQUARE x RISE box, east-southeast
across a RECT x RISE one, southwest across SQUARE x RISE, northwest across
SQUARE x RISE. A cycle takes CYCLE_SECS and leaves the formation RECT -
SQUARE px east of where it started, on the same lines. (The first spec's
boxes were 70x70, 120x70; cut to 58 tall to fit, then all halved, speed
too, the cycle's time kept; then 20 tall, the widths and the cycle's time
kept. main.asm asserts that the formation, 44 px
tall, stays between the top status area and the front's sprite lines.)
The waves take the loops in turn (user's spec: wave w, from 0, flies
LOOPS[w mod 5]), each its own legs, the same FORM_ADVANCE east a cycle and
within the first loop's lines, at the same speed (user's choice: so each
cycle's length is its own, FORM_TICKS_n entries).

Writes sjasmplus source to stdout (with --loops, only the loops' tables,
build/loops.inc: the BIN puts them in page 1, main.asm):
  FORM_SQUARE, FORM_RECT, FORM_RISE  the first loop's boxes, in px
  FORM_ADVANCE    px east a cycle
  FORM_TICKS      the first loop's entries a cycle: TICK_RATE a second of
                  CYCLE_SECS
  FORM_TICK_RATE  entries a second (main.asm steps them by Bresenham on
                  frames, so they need not divide the frame rate)
  FORM_LOOPS      how many loops
  FORM_TICKS_n, FORM_BIAS_n, FORM_DX_MAX_n  loop n's entries a cycle, the
                  amount its dx are stored more (a loop going west of its
                  start: the stored dx stay 0..), its largest stored dx
  FORM_LOOP_n     (--loops) loop n: its tick 0's stored dx (FORM_BIAS_n;
                  dy 0), then a byte a tick from tick 1 on, the step from
                  the tick before (LOOP_DX_INC, LOOP_DX_DEC, LOOP_DY_INC,
                  LOOP_DY_DEC bits: at most 1 px each way a tick), then
                  LOOP_END (alone: the step to the next cycle's tick 0, the
                  formation FORM_ADVANCE px east); dy signed, up is -
  FREE_DIRS       a free enemy's directions (out of a broken pair): direction
                  d is d * 360 / FREE_DIRS degrees clockwise from east (y
                  grows down), so 1..FREE_DIRS/2-1 go down, the rest above
                  FREE_DIRS/2 up
  FREE_VEL_60, FREE_VEL_50  per direction, vx and vy (signed words) in
                  1/256 px a frame: the loop's speed (it's the same on every
                  leg, the square ones too), at that frame rate
"""
import math
import sys

SQUARE = 35         # px: the square boxes' width
RECT = 60           # px: the rectangle's width
RISE = 20           # px: every box's height
CYCLE_SECS = 1.8    # the only timing tunable

FREE_DIRS = 64      # a free enemy's directions

TICK_RATE = 300     # path entries a second: the table's resolution, at least
                    # one new place a frame at 60 Hz
TICKS = round(TICK_RATE * CYCLE_SECS)   # entries a cycle (the cycle is
                    # TICKS / TICK_RATE s: CYCLE_SECS to within 1/600 s)

LEGS = [(SQUARE, -RISE), (RECT, RISE), (-SQUARE, RISE), (-SQUARE, -RISE)]
# The waves' loops in turn (user's spec): the first, then these
LOOPS = [
    LEGS,
    [(60, -RISE), (-45, RISE), (-45, RISE), (55, -RISE)],
    [(0, -20), (12, 0), (0, 40), (13, 0), (0, -20)],
    [(0, -20), (25, 40), (25, 0), (-25, -20)],
    [(60, 0), (-45, 0), (50, 0), (-40, 0)],
]
# A tick's step bits (FORM_LOOP_n)
DX_INC, DX_DEC, DY_INC, DY_DEC, END = 1, 2, 4, 8, 16


def rnd(v):
    return math.floor(v + 0.5)


def walk(legs, ticks):
    """The loop's place at each of its ticks: [(x, y)], rounded"""
    lengths = [math.hypot(dx, dy) for dx, dy in legs]
    total = sum(lengths)
    path = []
    for i in range(ticks):
        s = i * total / ticks
        x = y = 0.0
        for (dx, dy), l in zip(legs, lengths):
            if s <= l:
                x += dx * s / l
                y += dy * s / l
                break
            s -= l
            x += dx
            y += dy
        path.append((rnd(x), rnd(y)))
    return path


def table(label, path, bias):
    """The loop's table: tick 0's stored dx, then each tick's step, LOOP_END"""
    steps = []
    for (x0, y0), (x1, y1) in zip(path, path[1:]):
        dx, dy = x1 - x0, y1 - y0
        assert abs(dx) <= 1 and abs(dy) <= 1, (label, dx, dy)
        steps.append((DX_INC if dx > 0 else DX_DEC if dx < 0 else 0)
                     | (DY_INC if dy > 0 else DY_DEC if dy < 0 else 0))
    steps.append(END)
    print(f'{label}:')
    print(f'        db {bias}')
    for i in range(0, len(steps), 16):
        print('        db ' + ', '.join(f'{b:#04x}' for b in steps[i:i + 16]))


def main():
    rate = TICK_RATE
    assert rate >= 60 and TICKS > rate // 50, (rate, TICKS)
    total = sum(math.hypot(dx, dy) for dx, dy in LEGS)
    loops = []
    for n, legs in enumerate(LOOPS):
        assert sum(dy for _, dy in legs) == 0, n
        assert sum(dx for dx, _ in legs) == sum(dx for dx, _ in LEGS), n
        # the same speed: the cycle's length by its own
        tot = sum(math.hypot(dx, dy) for dx, dy in legs)
        ticks = TICKS if n == 0 else round(TICKS * tot / total)
        path = walk(legs, ticks)
        bias = -min(0, min(dx for dx, _ in path))
        dx_max = max(dx for dx, _ in path) + bias
        assert dx_max < 256 and bias < 256, n
        # within the first loop's lines (main.asm's asserts are on FORM_RISE)
        assert min(y for _, y in path) >= -RISE and max(y for _, y in path) <= RISE, n
        assert path[0] == (0, 0), n
        loops.append((legs, tot, ticks, path, bias, dx_max))
    assert min(y for _, y in loops[0][3]) == -RISE and max(y for _, y in loops[0][3]) == RISE
    print('; Generated by path.py: do not edit')
    if '--loops' in sys.argv[1:]:
        for n, (legs, tot, ticks, path, bias, _) in enumerate(loops):
            print(f'; loop {n}, {legs}: {tot:.1f} px a cycle of {ticks / rate:.4f} s: {tot * rate / ticks:.1f} px/s')
            table(f'FORM_LOOP_{n}', path, bias)
        return
    print(f'FORM_SQUARE     equ {SQUARE}')
    print(f'FORM_RECT       equ {RECT}')
    print(f'FORM_RISE       equ {RISE}')
    print(f'FORM_ADVANCE    equ {sum(dx for dx, _ in LEGS)}')
    print(f'FORM_TICKS      equ {TICKS}')
    print(f'FORM_TICK_RATE  equ {int(rate)}')
    print(f'FORM_LOOPS      equ {len(LOOPS)}')
    for n, (_, _, ticks, _, bias, dx_max) in enumerate(loops):
        print(f'FORM_TICKS_{n}    equ {ticks}')
        print(f'FORM_BIAS_{n}     equ {bias}')
        print(f'FORM_DX_MAX_{n}   equ {dx_max}')
    print(f'LOOP_DX_INC     equ {DX_INC}')
    print(f'LOOP_DX_DEC     equ {DX_DEC}')
    print(f'LOOP_DY_INC     equ {DY_INC}')
    print(f'LOOP_DY_DEC     equ {DY_DEC}')
    print(f'LOOP_END        equ {END}')

    # A free enemy flies at the loop's speed, the square legs' as every leg's:
    # each leg's length over its time (its share of the cycle)
    sq = math.hypot(SQUARE, RISE)
    speed = sq / (TICKS / rate * sq / total)
    print(f'FREE_DIRS       equ {FREE_DIRS}')
    print(f'; free enemies: {speed:.2f} px/s')
    for fps in (60, 50):
        print(f'FREE_VEL_{fps}:')
        for d in range(FREE_DIRS):
            a = 2 * math.pi * d / FREE_DIRS
            vx = rnd(speed * math.cos(a) / fps * 256)
            vy = rnd(speed * math.sin(a) / fps * 256)
            assert (vy > 0) == (0 < d < FREE_DIRS // 2) and (vy < 0) == (d > FREE_DIRS // 2)
            print(f'        dw {vx}, {vy}')


if __name__ == '__main__':
    sys.exit(main())
