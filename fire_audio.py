"""Sound of a scheduled hearth on the same source clock as the visible wood."""
from functools import lru_cache
import math

import numpy as np

if __package__:
    from . import behavior
else:
    import behavior


def _level(value, high):
    try:
        n = float(value)
    except (TypeError, ValueError, OverflowError):
        return 1.
    return max(0., min(high, n)) if math.isfinite(n) else 1.


def _gains(burn, times, start, speed):
    """Shape the low roar and the sharp crackles independently.

    The fire catches with small bright snaps before the roar builds. After
    the logs fall the roar dies first, leaving isolated pops over the coals.
    """
    _, blaze, fall, coals, cool, end = times
    smoke = behavior.smolder_time(burn)
    power = .35 + .65 * math.sqrt(_level(burn.get('intensity'), 1.5))
    # Seconds, low-band level, high-band level.
    points = []
    if blaze:
        if smoke:
            points.append((0., .065, .009))
        points.extend([(smoke, .135, .037),
                       (smoke + .42 * (blaze - smoke), .36 * power, .74 * power)])
    points.extend([(blaze, power, power), (fall, power, power),
                   (coals, .245, .51), (cool, .155, .23)])
    if burn.get('end') != 'cold':
        points.append((end, .12, .07))

    # Evaluate in small audio blocks, independent of the decoder packet size.
    # Use only validated numbers and fixed FFmpeg expressions from here on.
    now = f'(t*{speed}+({start}))'

    def band(i):
        value = str(points[0][i])
        for a, b in zip(points, points[1:]):
            if a[i] != b[i]:
                value += f'+({b[i]-a[i]})*clip(({now}-{a[0]})/{b[0]-a[0]},0,1)'
        if i == 2:
            # Use the two slow pulses from the glowing wood.
            value = f'({value})*(1+.065*sin(1.87*{now})*sin(3.1*{now}))'
        return f"volume='max(0,{value})':eval=frame"

    return band(1), band(2)


# Pitch and horizontal positions of the moving pieces in hearth.hpp.
_WOOD = {'oak': (1., (94, 627, 142, 346, 565)),
         'birch': (1.19, (174, 552, 288, 512)),
         'pine': (1.42, (172, 572, 287, 452, 472))}
_TAIL = .82


@lru_cache(maxsize=16)
def _crumble(wood, piece, lead, rate):
    """Synthesize one stereo break from wood resonances and granular noise.

    'lead' is the sample index of impact. Both that instant and the opening
    split follow the picture, while individual fragments keep their pitch.
    """
    pitch, positions = _WOOD[behavior.log_shape(wood)]
    pan = (positions[piece - 1] - 384) / 600
    rng = np.random.default_rng(7919 * (behavior.FUEL.index(wood) + 1) + piece)
    pitch *= rng.uniform(.84, 1.12)
    out = np.zeros((lead + round(_TAIL * rate), 2))

    def strike(at, gain, hz, decay, position, ring):
        # Each strike excites a short, inharmonic resonance. Larger pieces
        # make broader, darker impacts with a longer release.
        delay = round(position * .00055 * rate)
        n = min(len(out) - at - abs(delay), round(7 * decay * rate))
        if n <= 0:
            return
        t = np.arange(n) / rate
        k = max(2, round(rate / (5 * hz)))
        # Difference of two moving averages gives band-limited, zero-mean grit.
        noise = np.cumsum(rng.standard_normal(n + 2*k))
        body = (noise[2*k:] - 2*noise[k:-k] + noise[:-2*k]) / math.sqrt(2*k)
        for mode, amount in ((1., 1.), (1.67, .58), (2.91, .32)):
            phase = 2*np.pi*hz*mode*rng.uniform(.93, 1.07)*t
            body += ring*amount*np.sin(phase + rng.uniform(0., 2*np.pi))
        body *= gain * (1 - np.exp(-t * min(23000., 8*hz))) * np.exp(-t / decay)
        for side, sign in enumerate((-1, 1)):
            begin = at + max(0, -sign * delay)
            out[begin:begin+n, side] += body * math.sqrt(1 + sign * position)

    # Fibres tear in a short cluster as the log gives way, then the heavy
    # section lands, rebounds, and scatters chips across the coal bed.
    strike(0, .061, 680*pitch, .012, pan, .57)
    for _ in range(9):
        strike(round(lead * rng.random()**2), rng.uniform(.011, .043),
               pitch*rng.uniform(850, 3100), rng.uniform(.002, .009), pan, .26)
    strike(lead, .089, 142*pitch, .029, pan, .84)
    strike(lead, .073, 465*pitch, .013, pan, .48)
    strike(lead + round(rate*rng.uniform(.047, .091)), .035, 210*pitch, .016, pan, .72)
    strike(lead, .018, 267*pitch, .112, pan, 0)
    for _ in range(43):
        t = rng.uniform(0, .79)**2
        strike(lead + round(t*rate), rng.uniform(.009, .044) * math.exp(-4*t),
               pitch*rng.uniform(530, 3400), rng.uniform(.002, .013),
               pan + rng.uniform(-.32, .32), .34)

    # Short, uneven reflections soften the dry impacts in the stone firebox.
    for delay, gain in ((.0081, .17), (.0197, .105), (.032, .074)):
        k = round(delay*rate)
        out[k:] += gain * out[:-k, ::-1]
    return (.49 * np.tanh(1.95 * out)).astype('<f4')


def _bursts(burn, start, speed, samples, rate):
    """Return only audible sample ranges. Merge overlaps on compressed burns."""
    level = _level(burn.get('break_volume'), 1.5)
    if not level:
        return
    # Match the short loss of support in the log animation.
    lead = round(rate * min(.19, .12 * float(burn['collapse'])) / speed)
    length = lead + round(_TAIL * rate)
    origin, group = 0, None
    for impact, piece, force in behavior.break_events(burn):
        offset = round((impact - start) * rate / speed) - lead
        a, b = max(0, offset), min(samples, offset + length)
        if b <= a:
            continue
        wave = _crumble(burn['wood'], piece, lead, rate)[a-offset:b-offset] * (force * level)
        if group is not None and a < origin + len(group):
            overlap = origin + len(group) - a
            group[a-origin:] += wave[:overlap]
            group = np.concatenate((group, wave[overlap:]))
        else:
            if group is not None:
                yield origin, group
            origin, group = a, wave
    if group is not None:
        yield origin, group


def render(graph, source, burn, start, speed, samples, rate):
    """Return one processed stereo stem. Silence between impacts is streamed,
    so even a 12-hour score needs at most a few seconds of temporary audio.
    """
    times = behavior.burn_times(burn)
    low, high = _gains(burn, times, start, speed)
    body = f'[roar{len(graph.lines)}]'
    tips = graph.add(f'{source}asetnsamples=n={rate//100}:p=0,acrossover=split=420:order=2nd{body}')
    streams = [graph.add(body + low), graph.add(tips + high)]
    pieces, cursor = [], 0
    for offset, wave in _bursts(burn, start, speed, samples, rate):
        if offset > cursor:
            pieces.append(graph.add(f'anullsrc=r={rate}:cl=stereo,atrim=end_sample={offset-cursor},'
                                    'aformat=sample_fmts=fltp'))
        path = graph.dir / f'wood-{len(graph.lines)}-{offset}.f32'
        wave.tofile(path)
        n = graph.source(path, ['-f', 'f32le', '-ar', str(rate), '-ac', '2'])
        pieces.append(f'[{n}:a]')
        cursor = offset + len(wave)
    if pieces:
        streams.append(graph.add(''.join(pieces) + f'concat=n={len(pieces)}:v=0:a=1,asetpts=N/SR/TB'))
    mix = ''.join(streams) + f'amix=inputs={len(streams)}:duration=first:normalize=0'
    if burn.get('end') == 'cold':
        # Fade the entire fire, including any tumbling chips that are still
        # audible on a very short burn. A seek can begin inside this fade.
        a, b = [round((t - start) * rate / speed) for t in times[-2:]]
        mix += (f',asettb=1/{rate},asetpts=N+{max(0,-a)},'
                f'afade=t=out:ss={max(0,a)}:ns={max(1,b-a)},asetpts=N')
    return graph.add(mix)
