"""Fireside Ballads. Original eight-bar themes and arrangements for Embercut.

One letter in a form represents one eight-bar phrase. Each phrase selects a
written theme and an arrangement. Dynamics, orchestration, accompaniment,
articulation and tempo evolve across the performance.
"""
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'source'))
from score import Piece


def perform(piece):
    """Give each phrase a little breathing room. Reserve a tail after the coda."""
    # Map the conductor's steady pulse onto continuous, gently varied bar times.
    n = piece.bars
    seconds = int(piece.lines[0].split()[0])
    edges = [0.]
    for bar in range(n):
        breathing = math.cos(math.pi * ((bar % 8) + .5) / 4)
        hold = (.16, .30, .6)[bar-(n-3)] if bar >= n-3 else 0
        edges.append(edges[-1] + 1 + breathing * piece.rubato + hold)
    edges = [.14 + t * (seconds - 5) / edges[-1] for t in edges]

    def time(t):
        bar = t * n / seconds
        i = max(0, min(n-1, math.floor(bar)))
        return edges[i] + (bar-i)*(edges[i+1]-edges[i])

    lines = [piece.lines[0]]
    for line in piece.lines[1:]:
        patch, start, duration, tail = line.split(maxsplit=3)
        start, duration = float(start), float(duration)
        t = time(start)
        lines.append(f'{patch} {t:.7f} {time(start+duration)-t:.7f} {tail}')
    return '\n'.join(lines)+'\n'


def arrange(number, seconds, themes, form, meter=8, rubato=.025, **sound):
    chords = ' '.join(themes[letter][0] for letter in form)
    s = Piece(number, seconds, chords, meter=meter, **sound)
    s.rubato = rubato
    assert len(form)*8 == s.bars

    def parts():
        for i, chord in s.run():
            section, bar = divmod(i, 8)
            melody = themes[form[section]][1]
            assert len(melody.split('|')) == 8
            level = .88 + .13 * math.sin(math.pi * bar / 7)
            yield section, bar, chord, melody, level
    return s, parts()


def ferry(seconds):
    themes = {
        'A': ('Dm C F C Bb F Gm A',
              'd2 f a2 g|e d c g2 e|f a C2 a g|e2 c g2 .|'
              'f d f bb2 a|g f c a2 g|bb a g d e f|e3 c#2 .'),
        'B': ('Dm F C Gm Bb C Am Dm',
              'a2 D F E D|C2 a f g a|g e c g2 a|bb a g d2 .|'
              'f bb D F2 D|E D C g a g|a g e c2 e|d4 .2'),
        'C': ('F C Dm Am Bb F Gm C',
              'C2 F E2 C|D E D C2 g|a C D2 a f|e2 c a2 .|'
              'bb2 a f g bb|a2 C F2 C|D bb g d e f|e3 g3'),
        'D': ('Gm Dm Bb C Gm Dm A7 Dm',
              'g3 bb2 g|a d e f2 a|bb2 D C bb f|g3 e2 .|'
              'd g bb D2 C|a f d a2 g|e c# _a c# d e|d5 .'),
        'E': ('Dm C Bb F Gm Dm A7 Dm',
              'd2 f a3|g2 e c3|d f bb2 a g|a3 f3|g2 d bb2 g|'
              'f d _a d2 f|e2 c# _a2 .|d6')
    }
    s, parts = arrange(70, seconds, themes, 'AABABCCDABDACCBDAE', 6,
                       room=2.1, wet=1.25, timing=.011)
    # Lute introduction, whistle and fiddle answer one another, then the harp solo.
    voices = ('lute flute flute lute flute bow flute bow harp harp bow '
              'flute lute flute flute bow lute harp').split()
    for k, b, c, tune, v in parts:
        voice = voices[k]
        ending = k == 17
        if ending and b == 7:
            s.n('bow', 0, 3.2, 38, .14, -.1)
            s.stack('harp', 0, 4, .41, 52, strum=.08)
            s.n('lute', .7, 3, 74, .4, .15)
            continue
        v *= (.91,1,.96,.88)[k%4]
        if ending:
            v *= 1 - b*.063
        s.tune(voice, tune, (.39 if voice in ('flute','bow') else .55)*v, .11,
               gate=.83 if voice == 'flute' else .92, wet=.96)
        if k in (4, 6, 10, 13, 14, 15):
            s.tune('lute', tune, .18*v, .37, 12, gate=.72)
        if k in (0, 8, 9, 17):
            s.n('harp', 0, 5, c.bass, .34*v, -.15)
            s.n('harp', 3, 2.1, c[2], .23*v, -.32)
            if k != 0:
                s.n('bow', .3, 4.9, c[0], .108*v, .44)
        else:
            pattern = ([0,2,3,1,2,3], [0,1,3,2,4,3], [0,2,None,1,3,2])[(k+b//2)%3]
            s.arp('lute' if voice != 'lute' else 'nylon', pattern, .26*v, -.46, 1.63)
            s.bass('bow', [(0,2.48,0),(3,2.05,7,.7)], .189*v)
            if k in (2,4,5,6,7,10,11,13,14,15):
                s.hit('tom', 0, .32*v, -.03, .174, 38)
                s.hit('tom', 3, .23*v, .07, .138, 42)
                if b%4 == 3:
                    s.hit('tom', 5, .17*v, .13, .132, 47)
                for t in (1,2,4,5):
                    s.hit('jingle', t, (.047 if t%3 == 1 else .07)*v, .47, .071)
            if b in (3,7) and k in (1,2,4,6,11,13,14):
                s.arp('harp', [2,3,4], .24*v, .24, 1.8, offset=3, span=3)
    return s


def diner(seconds):
    themes = {
        'A': ('Ebmaj9 Cm7 Fm9 Bb9 Gm7 C7 Fm7 Bb9',
              '.2 g bb D3 bb|g2 eb d c3 .|. ab C Eb2 C g2|f3 d .4|'
              'g bb D2 F2 D bb|.2 g bb C2 bb e|f3 g ab C2 ab|g2 f2 .4'),
        'B': ('Ebmaj7 Abmaj7 Dm7b5 G7 Cm9 F9 Fm7 Bb7',
              'g bb D F2 Eb2 D|C3 ab .4|ab2 c d f2 ab c|b2 a g2 f d2|'
              'eb g bb D3 .2|. a C Eb2 C a2|ab3 f c2 eb f|d3 _bb .4'),
        'C': ('Abmaj9 Abm6 Gm7 C9 Fm9 Bb7 Ebmaj7 Eb7',
              'C2 Eb2 G2 F Eb|F3 Cb ab2 .2|. bb D F G2 F D|E2 C bb g2 .2|'
              'ab C Eb G3 F Eb|D2 bb ab f2 g ab|g3 d eb3 .|.2 db eb g2 bb db'),
        'D': ('Cm9 Dm7b5 G7 Cm9 Abmaj7 Fm9 Dm7b5 G7',
              '. g . g bb2 D2|F2 ab c2 d f ab|b3 D F D2 b|g4 .4|'
              'C2 ab . eb g ab C|.2 g ab Eb2 C ab|f ab c2 d3 f|. b a g2 .3'),
        'E': ('Abmaj7 Abm6 Ebmaj7 C7 Fm7 Bb9 Eb6 Eb6',
              'eb4 g ab C2|Cb3 ab eb3 .|g2 bb D3 bb2|g2 e c2 _bb3|'
              'c3 f ab3 g|f3 d _bb3 .|g2 f eb5|.')
    }
    s, parts = arrange(71, seconds, themes, 'AAABCBDAABCDDBCE', rubato=.007,
                       room=1.38, wet=.98, swing=.203, timing=.013)
    voices = ('keys vibes piano vibes piano keys vibes keys piano '
              'vibes vibes piano keys vibes piano keys').split()
    for k, b, c, tune, v in parts:
        voice = voices[k]
        v *= (.90, .98, 1, .91)[k%4]
        if k == 15:
            v *= 1 - b*.054
            if b == 7:
                s.n('upright', 0, 3, c.bass, .32)
                s.stack('keys', .06, 4.1, .19, 56, strum=.037)
                s.n('vibes', .9, 3.4, 75, .168, .21)
                continue
        if k == 0 and b < 4:
            s.arp('keys', [0,2,3,4, None,3,1,None], .25, -.18, 2.7)
            s.n('upright', 0, 4, c.bass, .305)
            continue
        s.tune(voice, tune, (.45 if voice == 'vibes' else .36)*v,
               .185, gate=.79, wet=.8, slide=.078)
        # Compact voicings leave the root to the bass player.
        comp = sorted(54 + (p - 54)%12 for p in c.notes[1:])
        for t, length, force in ([(0,3.4,1),(5,1.2,.78)] if b%2 == 0 else
                                 [(1,1.3,.87),(3.9,2.2,1)]):
            s.stack('keys' if voice != 'keys' else 'felt', t, length, .184*v*force,
                    pan=-.26, width=.29, strum=.014, wet=.52, notes=comp)
        quiet = k in (0, 7, 12, 15)
        if k in (4, 5, 10, 11, 14):
            approach = s.next.bass-c.bass + (1 if b%2 == 0 else -1)
            line = [(0,1.8,0),(2,1.6,c[1]-c[0],.79),(4,1.8,7,.85),(6,1.68,approach,.73)]
        else:
            line = [(0,3.1,0),(5 if b%2 else 4,2.17,7,.68)]
        s.bass('upright', line, .422*v)
        if not quiet:
            s.hit('kick', 0, .45*v, length=.117, pitch=34)
            s.hit('kick', 3.5 if b%2 else 5, .30*v, length=.102, pitch=34)
            for t in (2,6):
                s.hit('brush', t-.15, .32*v, .22, .156)
                s.hit('snare', t, .095*v, .09, .081)
            for t in (0,2,3,4,6,7):
                s.hit('ride' if k in (5,10,11,14) else 'hat', t,
                      (.078 if t%2 else .118)*v, -.39, .125 if t%2 else .088)
        if k in (2, 6, 8, 11) and b in (1,3,7):
            s.arp('vibes' if voice != 'vibes' else 'piano', [1,2,3],
                  .183*v, -.49, 1.4, offset=5, span=3)
    return s


def snow(seconds):
    themes = {
        'A': ('Fmaj7 C Am7 Dm7 Bbmaj7 F Gm7 C',
              '. a C E3 D C|g4 .2 e g|a2 e c2 e g2|f5 . d e|'
              'f2 a D3 C a|g f c3 . a c|d2 bb a g3 f|e5 .3'),
        'B': ('Dm7 Am Bbadd9 F Gm7 Dm Asus4 A7',
              'f2 a E D3 c|e4 . e g a|C3 bb f2 d2|a5 . f e|'
              'd g bb D3 C bb|a2 f d2 _a d2|e2 d e a2 g2|e4 c#2 .2'),
        'C': ('Bbmaj7 C Dm7 Am7 Bbmaj7 Gm9 C7 Fmaj7',
              'D2 C a f2 a2|g2 e c2 . e g|f a C E F3 E|C4 a2 .2|'
              'a bb D F3 D C|bb3 a g2 d2|e g bb D2 C g2|a5 .3'),
        'D': ('Am Em7 Fmaj7 C Dm7 Am Bm7b5 E7',
              'c2 e b3 a g|b3 g e2 .2|f2 a C E3 C|D2 C g3 .2|'
              'a3 f e d2 f|e2 c _a c3 e|f d b a f2 d2|e3 _b _g#3 .'),
        'E': ('Fmaj7 C Dm7 Bb F Gm7 C7 Fadd9',
              '. a C E3 D C|g4 e2 .2|f2 d _a d f g a|bb4 f2 .2|'
              'a3 g f2 c2|d2 f g bb3 a|g3 e c3 .|f6 .2')
    }
    s, parts = arrange(72, seconds, themes, 'AABACBDDBCAACBE', rubato=.049,
                       room=3.35, wet=1.48, timing=.018)
    for k, b, c, tune, v in parts:
        v *= (.77, .89, 1., .86, 1.12)[k%5]
        if k == 14:
            v *= 1 - b*.059
            if b == 7:
                s.n('felt', 0, 5, 41, .35, -.2)
                s.stack('felt', .08, 4.8, .21, 52, strum=.092)
                s.n('felt', .94, 4, 77, .21, .29)
                continue
        # Bass, fifth and third voiced below a singing upper register.
        s.n('felt', 0, 5.83, c.bass, .39*v, -.29)
        left = [c.bass+7, c.bass+12, c.bass+12+c[1]-c[0]]
        if c.name == 'Bm7b5':
            left[0] -= 1
        if k in (0, 6, 10, 14):
            s.n('felt', 1.32, 4.6, left[0], .20*v, -.18)
            s.n('felt', 2.42, 2.8, left[2], .178*v, -.11)
            if b%2:
                s.n('felt', 6.35, 1.7, left[1], .135*v, -.22)
        elif k in (2, 4, 7, 9, 12):
            for j, index in enumerate([0,1,2,1,0,2,1]):
                s.n('felt', j+1, 2.54, left[index], (.185 if j%2 else .148)*v, -.24+index*.08)
        else:
            for t, index in ((1,0),(2,2),(4,1),(5,0),(6,2)):
                s.n('felt', t, 2.7, left[index], .163*v, -.25+index*.078)
        if k == 0 and b < 4:
            s.n('felt', .2, 5, c.voicing(65)[0], .29, .18)
        else:
            s.tune('felt', tune, .47*v, .2, gate=1.07, wet=.95, slide=.052)
        if k in (4, 7, 9, 12):
            s.tune('piano', tune, .114*v, .31, 12, gate=.96, wet=1., slide=.067)
        if k in (1, 3, 5, 8, 11, 13) and b%2:
            s.arp('felt', [2,3,4], .166*v, .17, 2.1, offset=5, span=3)
    return s


def solstice(seconds):
    themes = {
        'A': ('G Bm C G Em Am D7 G',
              'd2 g b2 a|f#2 b d3|e g C E2 D|b3 g2 .|'
              'e2 g b e g|a C b a2 e|f# a D C2 a|g4 .2'),
        'B': ('C G Am Em C Bm Am D',
              'E2 D C2 g|b2 D g3|a C E D C b|g3 e2 .|'
              'g C E G2 E|F#3 D2 b|C b a e f# g|a4 .2'),
        'C': ('Em D G B7 C G A7 D7',
              'e g b E2 b|a f# d a3|b D G F# E D|D#2 b f#3|'
              'g2 e C2 b|a g d b2 g|e g a C#2 g|f#4 .2'),
        'D': ('D A7 D Bm G D Em A7',
              'a2 f# D2 a|g2 e c#2 e|f# a D F#2 E|D3 b2 .|'
              'g b D G2 F#|E2 D a2 f#|g e b a g e|c#3 e2 .'),
        'E': ('G Bm C G Am G D7 G',
              'd2 g b2 a|f#2 d b3|C E D C2 g|b3 g2 d|'
              'e2 a C2 b|a g d b2 g|f#2 e d2 .|g6')
    }
    s, parts = arrange(73, seconds, themes, 'AABACBDDBACCBADBAE', 6,
                       rubato=.036, room=2.47, wet=1.37, timing=.012)
    voices = ('celesta flute celesta flute horn celesta bow flute celesta '
              'harp harp bow celesta horn flute celesta flute celesta').split()
    for k, b, c, tune, v in parts:
        voice = voices[k]
        v *= (.9, .94, 1, .98)[k%4]
        if k == 17:
            v *= 1 - b*.05
            if b == 7:
                s.n('harp', 0, 4, 43, .34)
                s.stack('felt', .1, 3.7, .16, 52, strum=.06)
                s.n('celesta', .34, 3.61, 79, .23, .14)
                s.n('chime', .45, 3.1, 67, .12, -.27)
                continue
        quiet = k in (0,9,10,17)
        s.tune(voice, tune, {'celesta':.44,'harp':.45,'horn':.26}.get(voice,.32)*v,
               .12, 12 if voice == 'celesta' else 0, .87, wet=.91)
        s.n('harp' if quiet else 'upright', 0, 3.35, c.bass, .36*v, -.084)
        if quiet:
            s.arp('felt', [None,1,2,3,2,1], .166*v, -.37, 1.96)
        else:
            for t in (2,4):
                s.stack('felt', t, 1.45, (.162 if t==2 else .123)*v, 53, -.18, .35)
            if k in (2,4,5,7,8,11,13,15,16):
                s.stack('bow', .19, 4.96, .065*v, 48, width=.67)
                s.hit('jingle', 0, .083*v, -.39, .15)
                s.hit('jingle', 4, .048*v, -.35, .072)
            if k in (3,6,12,14):
                s.n('bow', 3, 2.3, c.bass+7, .16*v, .28)
                s.arp('harp', [2,3,4], .21*v, .22, 1.72, offset=3, span=3)
        if b in (0,4) and k in (0,2,5,8,10,12,15,17):
            s.n('chime', 0, 3.7, c.voicing(67)[0], .123*v, -.45, 1.12)
        if b in (3,7) and voice != 'celesta':
            s.n('celesta', 4.28, 1.6, c.voicing(74)[0], .21*v, .45)
    return s


def harbor(seconds):
    themes = {
        'A': ('Dmaj7 Bm7 Em9 A7 F#m7 B7 Em7 A9',
              '. f# a C#3 b a|f#3 d _b2 d2|e2 g b D e2 f#|a2 g e2 .3|'
              'a2 e c# f# a2 c#|d#2 f# a b3 f#|g3 e d2 _b d|c#2 e2 .4'),
        'B': ('Dmaj7 D7 Gmaj7 Gm6 F#m7 Bm7 Em7 A7',
              'f# a C# E3 D a|C3 a f#2 d2|g2 b D F# E2 D|bb3 g e3 .|'
              'c# e f# a3 g e|f#3 d b3 f#|g b D C# b2 g e|c#4 .4'),
        'C': ('Gmaj9 F#m7 Em7 Dmaj7 Gmaj7 C9 F#m7 B7',
              'g b D E F#2 E D|C#2 a f#2 .3|b a g e d e2 g|f#2 d _a d2 .2|'
              'b3 d g2 a b|bb2 g e2 . g e|a2 c# f#2 a c# e|d#3 _b .4'),
        'D': ('Bm7 F#m7 Gmaj7 Dmaj7 Em7 Bm7 C#7 F#7',
              '_b d f# a2 b f#2|a2 e c#2 .3|b2 D g a b2 d|f#2 d _a3 .2|'
              'e3 g b2 e g|f# d _b d f#2 a2|g# b C# b g#2 f2|a#2 f# c#2 .3'),
        'E': ('Gmaj7 Gm6 Dmaj7 B7 Em7 A7 D6 D6',
              'g b D F# E2 D2|bb3 g e3 .|a2 f# d _a2 d f#|a3 f# d#2 .2|'
              'e3 g b2 g d|c#3 e g2 .2|f#2 e d4 .|.')
    }
    s, parts = arrange(74, seconds, themes, 'AABACBADDCABDBCE',
                       rubato=.016, room=1.77, wet=1.1, timing=.012)
    voices = ('nylon nylon flute nylon vibes nylon flute nylon '
              'keys nylon nylon flute vibes nylon flute nylon').split()
    for k, b, c, tune, v in parts:
        voice = voices[k]
        if k == 15:
            v *= 1 - b*.054
            if b == 7:
                s.n('nylon', 0, 4.1, 50, .31, -.18)
                s.stack('nylon', .12, 4.3, .226, 56, strum=.077)
                continue
        quiet = k in (0,7,10,15)
        if k == 0 and b < 4:
            s.arp('nylon', [0,2,3,4,3,2,1,2], .32*v, -.16, 2.42)
            continue
        s.tune(voice, tune, (.28 if voice == 'flute' else .445)*v, .21,
               gate=.94, wet=.81, slide=.036)
        # A second guitar tumbles between syncopated three-note voicings.
        if k in (3,6,8,11,13):
            s.arp('nylon', [0,2,3,1,None,2,1,3], .21*v, -.51, 2.32)
        else:
            shape = sorted(52 + (p-52)%12 for p in c.notes[1:4])
            if quiet:
                pattern = [0,3,6]
            else:
                pattern = [0,3,4.5,6] if b%2 == 0 else [1,2.5,4,7]
            for t in pattern:
                s.stack('nylon', t, 1.33 if t%2 else 1.61, .151*v, pan=-.29,
                        width=.27, strum=.023, notes=shape)
        if quiet:
            s.n('nylon', 0, 3.12, c.bass+12, .30*v, -.1)
            s.n('nylon', 4, 2.4, c.bass+7, .21*v, -.08)
        else:
            s.bass('upright', [(0,2.55,0),(3,.66,7,.48),(4,2.3,7,.82)], .36*v)
            for t in range(8):
                s.hit('hat', t, (.058 if t%2 == 0 else .086)*v, .39, .072)
            for t in ((0,3,6) if b%2==0 else (2,4)):
                s.n('mallet', t, .14, 79, .104*v, -.42, .36)
            if k in (2,4,5,8,9,11,12,14):
                s.hit('brush', 1.82, .244*v, .32)
                s.hit('brush', 5.84, .216*v, .34)
                s.hit('kick', 0, .256*v, pitch=36, length=.126)
        if k in (1,3,5,9,13) and b%2:
            s.n('vibes', 5.5, 2.2, c.voicing(70)[0], .17*v, .42)
    return s


def aurora(seconds):
    themes = {
        'A': ('Cm9 Abmaj7 Ebmaj7 Bbsus4 Cm7 Abmaj9 Eb Bb',
              'g4 . eb f g|C3 bb g4|.2 d g bb3 g|f3 eb bb2 .2|'
              'eb2 c g bb3 .|C3 Eb2 C bb g|g3 eb d2 eb g|f5 .3'),
        'B': ('Fm7 Abmaj7 Cm7 Bb Fm9 Abmaj7 Gm7 Cm7',
              'f2 ab C Eb3 C|.2 g ab C3 g|bb3 g eb2 f g|f5 .3|'
              'C2 ab g f2 eb c|eb g ab C Eb3 C|D2 bb g3 d2|eb5 .3'),
        'C': ('Ebadd9 Bb Cm9 Abmaj7 Ebmaj7 Bb Fm7 Ab',
              'g bb Eb F3 Eb2|D3 f bb3 .|C3 bb eb2 g bb|ab5 .3|'
              'g2 bb D Eb3 D|bb2 f d2 . d f|ab C Eb2 C3 bb|ab5 .3'),
        'D': ('Gm7 Abmaj7 Bb Cm7 Gm7 Abmaj9 Fm7 Gsus4',
              'd3 g bb2 .2|ab3 eb c3 .|d f bb D2 C bb f|g5 .3|'
              'bb3 g d3 .|C2 bb g eb2 f g|ab2 eb c ab2 f2|g5 .3'),
        'E': ('Fm9 Abmaj7 Eb Bb Abmaj7 Gm7 Cm9 Cm9',
              'g4 f3 c|eb2 g bb C4|g5 . eb g|f3 d _bb3 .|'
              'eb3 c g3 bb|d2 f g bb3 g|eb2 d c4 .|.')
    }
    s, parts = arrange(75, seconds, themes, 'AABACCDDBACABDDCACBE',
                       rubato=.004, room=3.68, wet=1.44, echo=.282)
    # The beat drops out beneath a pair of interlocking arpeggios at mid-song.
    voices = ('vibes keys keys triangle vibes triangle keys keys vibes '
              'vibes keys triangle keys vibes triangle keys triangle vibes keys vibes').split()
    for k, b, c, tune, v in parts:
        v *= (.86, .93, .99, .91)[k%4]
        beat_free = k in (0,1,6,9,10,13,18,19)
        if k == 19:
            v *= 1 - b*.073
            if b == 7:
                s.stack('pad', 0, 3.5, .064, 48, width=.69)
                s.n('vibes', .15, 4.5, 72, .171, .17, 1.3, .79)
                continue
        s.stack('pad', .07, 6.85, .096*v, 48, width=.72, wet=.81)
        s.n('mono', 0, 5.22 if beat_free else 2.79, c.bass, .186*v, wet=.11)
        if k or b >= 4:
            voice = voices[k]
            s.tune(voice, tune, (.214 if voice == 'triangle' else .321)*v, .13,
                   gate=.82, wet=1.1, delay=.58)
        if k in (0,1,3,4,6,7,9,10,12,13,15,16,18):
            s.arp('keys', [0,None,2,3,None,2,1,None], .15*v, -.55, 1.63, delay=.5)
        if k in (4,5,8,9,10,11,14,15,16,17):
            s.arp('celesta', [None,3,None,1,2,None,3,2], .10*v, .26, 2.14, 12, delay=.67)
        if not beat_free:
            s.n('mono', 4, 1.8, c.bass+7, .113*v, wet=.09)
            s.hit('kick', 0, .426*v, length=.18, pitch=32)
            s.hit('kick', 5.5 if b%2 else 3, .307*v, length=.148, pitch=32)
            s.hit('clap', 4, .155*v, .09, .118)
            for t in (1,3,5,7):
                s.hit('hat', t, (.077 if t%4 == 1 else .046)*v, -.37, .067)
        if k in (5,7,8,11,14,16,17) and b%2:
            s.n('vibes', 5, 2.8, c.voicing(70)[0], .115*v, -.27, 1.31, .78)
    return s


# Render the complete decay, then trim excess silence for the playlist crossfade.
# Title, genre, performance length in seconds, seconds to trim, notes, score.
pieces = [
    ('The Last Ferry', 'Celtic folk · Lute & flute', 366, 0,
     'A lilting six-eight air in D minor. The lute passes its tune to flute and '
     'fiddle, with a quieter harp interlude and a final unhurried crossing.', ferry),
    ('After Closing Time', 'Lo-fi jazz · Electric piano', 403, 3,
     'A late-night swing tune for electric piano, vibraphone, double bass and brushes. '
     'Walking bass verses alternate with half-time passages.', diner),
    ('Snow Under the Eaves', 'Soft piano · Nocturne', 438, 2,
     'A slow piano nocturne in F. An A minor middle section gives way to an '
     'octave reprise, with the final phrase played almost at a whisper.', snow),
    ('The Solstice Fair', 'Winter waltz · Celesta', 388, 0,
     'A music-box waltz in G for celesta, flute, horns and strings. A short harp '
     'interlude separates two rounds of the dance.', solstice),
    ('Harbor Lights', 'Bossa nova · Nylon guitar', 422, 3,
     'Two nylon-string guitars trade syncopated chords and a bossa nova melody. '
     'Flute and vibraphone take turns over a quiet rhythm section.', harbor),
    ('Northern Signal', 'Downtempo · Ambient synth', 546, 0,
     'A spacious electronic ballad in C minor. Two rippling keyboard parts '
     'meet over a half-time beat and drift apart again.', aurora),
]
