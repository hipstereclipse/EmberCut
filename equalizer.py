"""Equalizer settings shared by timeline clips, song entries and solo playback."""
import math

FREQUENCIES = (80, 200, 500, 1250, 3150, 8000, 14000)
FLAT = (0,) * len(FREQUENCIES)
PRESETS = {
    "Flat": FLAT,
    "Soft crackle": (-2, 1, 0, -1, -3, -4, -3),
    "Warm hearth": (-3, 2, 1, 0, -1.5, -2.5, -2),
    "Clear sparks": (-5, -1, -1, 0, 2, 1.5, 0),
    "Low embers": (-1, 2, 1, -2, -4, -6, -8),
    "Distant fireplace": (-4, -1, 0, -1, -3, -6, -10),
    "Crisp kindling": (-6, -3, 0, 1, 2, 3, 1),
    "Soft rain": (-4, -1, 1, 0, -2, -3, -1),
    "Gentle wind": (-7, -2, 0, -1, -2, -1, -3),
    "Night ambience": (-4, 0, 1, -1, -3, -4, -5),
    "Reduce rumble": (-9, -3, 0, 0, 0, 0, 0),
    "Soften hiss": (0, 0, 0, 0, -1, -4, -7),
    "Reduce muddiness": (0, -3, -2, 0, 1, 0, 0),
    "Tame harshness": (0, 0, 0, -1, -4, -2, 0),
    "Voice clarity": (-4, -1, -2, 1, 3, 1, 0),
    "Under narration": (-1, 0, -1, -3, -4, -1, 0),
    "Fuller music": (3, 1, -1, -1, 0, 2, 1),
    "Acoustic strings": (-2, 1, -1, 0, 1, 2, 1),
    "Mellow piano": (-2, 1, 1, 0, -1, -2, -2),
    "Deep bass": (5, 2, -1, 0, 0, 0, 0),
    "Open highs": (0, 0, -1, 0, 1, 2, 4),
}


def settings(eq):
    """Ignore malformed settings and clamp gains before building any filter text."""
    if not isinstance(eq, dict):
        eq = {}
    gains = eq.get('gains')
    if not isinstance(gains, (list, tuple)) or len(gains) != len(FREQUENCIES):
        gains = FLAT

    def clean(value):
        if type(value) not in (float, int) or (isinstance(value, float) and not math.isfinite(value)):
            return 0.
        return float(max(-12, min(12, value)))

    data = dict(enabled=eq.get('enabled', True) is True, gains=[clean(v) for v in gains])
    trim = clean(eq.get('trim'))
    if trim:
        data['trim'] = trim
    return data


def active(row):
    data = settings(row.get('eq'))
    return data['enabled'] and ('trim' in data or any(data['gains']))


def apply(row, eq):
    """Keep bypassed curves for later comparison, omit flat EQ in saved projects."""
    data = settings(eq)
    if 'trim' in data or any(data['gains']):
        row['eq'] = data
    else:
        row.pop('eq', None)


def filters(eq):
    """Build zero-latency shelves and bells for a 48 kHz floating-point signal."""
    data = settings(eq)
    chain = []
    if data['enabled']:
        if 'trim' in data:
            chain.append(f"volume={data['trim']:g}dB:precision=double")
        for hz, db in zip(FREQUENCIES, data['gains']):
            if not db:
                continue
            kind = {80: 'bass', 14000: 'treble'}.get(hz, 'equalizer')
            width = 1.1 if kind == 'equalizer' else .7071
            chain.append(f'{kind}=f={hz}:t=q:w={width}:g={db:g}:r=f64')
    return chain
