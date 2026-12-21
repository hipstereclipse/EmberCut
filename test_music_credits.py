"""Offline checks for the public song list generated from an Embercut timeline."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import unittest

from music_credits import format_credits, timeline


def song(name, artist, duration):
    return dict(kind='Music', name=name, artist=artist, duration=duration,
                path=f'/private/library/{name}.flac', file=f'library/{name}.flac',
                license='CC0 1.0 Universal', license_url='https://creativecommons.org/publicdomain/zero/1.0/',
                source=f'https://music.example.org/{name}/')


def clip(row, start=0, track='A3', **edits):
    return dict(dict(path=row['path'], name=row['name'], start=start, track=track,
                     duration=row['duration']), **edits)


class MusicCreditTests(unittest.TestCase):
    def setUp(self):
        self.a = song('Zinnia', 'Lucía Grey', 30)
        self.b = song('Aster', 'Leo Reed', 20)
        self.stock = [self.a, self.b]
        # Four seconds are removed at each join, including the wrap back to Zinnia.
        self.queue = dict(name='Music queue', path='/private/cache/mixed.flac', track='A3',
                          playlist=self.stock, crossfade=4, cuts=[26], start=3, duration=42)

    def cues(self, *clips, mix=None, repeats=False):
        return timeline(dict(clips=list(clips), mix=mix or {}), self.stock, repeats=repeats)

    def assertSongs(self, cues, expected):
        self.assertEqual([row['name'] for _, row in cues], [name for _, name in expected])
        for (actual, _), (seconds, _) in zip(cues, expected):
            self.assertAlmostEqual(actual, seconds)

    def test_direct_cues_are_chronological_and_shareable(self):
        cues = self.cues(clip(self.b, 3661, 'A5'), clip(self.a, 65, 'A1'))
        self.assertSongs(cues, [(65, 'Zinnia'), (3661, 'Aster')])
        full = format_credits(cues)
        compact = format_credits(cues, links=False)
        for text in (full, compact):
            self.assertIn('01:05', text)
            self.assertIn('1:01:01', text)
            self.assertLess(text.index('Zinnia'), text.index('Aster'))
            self.assertNotIn('/private/', text)
            for row in self.stock:
                self.assertIn(row['artist'], text)
        for row in self.stock:
            self.assertIn(row['source'], full)
            self.assertIn(row['license_url'], full)
        self.assertNotIn('https://', compact)

    def test_only_audible_music_on_audio_lanes(self):
        fire = dict(song('Hearth', 'Recorder', 90), kind='Fire')
        stock = self.stock + [fire]
        clips = [clip(self.a, 1, 'A1'), clip(self.a, 2, 'A2'), clip(self.a, 3, muted=True),
                 clip(self.a, 4, hidden=True), clip(self.a, 5, volume=0), clip(fire, 6),
                 dict(self.queue, muted=True), clip(self.a, 7, 'V1'), clip(self.b, 8, 'A4')]
        mix = {'A1': {'off': True}, 'A2': {'level': 0}, 'A4': {'level': .1}}
        self.assertSongs(timeline(dict(clips=clips, mix=mix), stock), [(8, 'Aster')])

    def test_source_in_speed_and_partial_pass(self):
        # The second song takes over at 3 + (26 - 5) / 2 seconds.
        edited = dict(self.queue, speed=2, offset=5, duration=11)
        self.assertSongs(self.cues(edited), [(3, 'Zinnia'), (13.5, 'Aster')])
        self.assertSongs(self.cues(dict(edited, duration=10.5)), [(3, 'Zinnia')])
        self.assertSongs(self.cues(dict(edited, offset=30, duration=5)), [(3, 'Aster')])

    def test_circular_crossfade_and_repeat_boundary(self):
        # Each pass is (30 + 20 - 2*4) / 2 = 21 seconds on the timeline.
        edited = dict(self.queue, speed=2, duration=34)
        once = [(3, 'Zinnia'), (16, 'Aster')]
        self.assertSongs(self.cues(edited), once)
        self.assertSongs(self.cues(edited, repeats=True), once + [(24, 'Zinnia')])
        longer = dict(edited, duration=42)
        self.assertSongs(self.cues(longer, repeats=True), once + [(24, 'Zinnia'), (37, 'Aster')])

    def test_silent_queue_entries_still_take_time(self):
        for gain in ({'level': 0}, {'volume': 0}):
            with self.subTest(gain=gain):
                queue = dict(self.queue, playlist=[dict(self.a, **gain), self.b])
                self.assertSongs(self.cues(queue), [(29, 'Aster')])

    def test_imported_audio_does_not_inherit_a_license_or_expose_paths(self):
        audio = dict(kind='Audio', name='Field tape', path='/private/imports/Field tape.wav', duration=30)
        queue = dict(self.queue, playlist=[audio, self.b], duration=20)
        for source in (clip(audio), queue):
            with self.subTest(source=source['name']):
                cues = self.cues(source)
                self.assertSongs(cues, [(source['start'], 'Field tape')])
                text = format_credits(cues)
                self.assertIn('Field tape', text)
                self.assertNotIn('CC0', text)
                self.assertNotIn('/private/', text)
        original = dict(self.a, license='Embercut Originals', source='ballads/scores.py')
        text = format_credits(timeline(dict(clips=[clip(original)], mix={}), [original]))
        self.assertIn('Embercut Originals', text)
        self.assertNotIn('scores.py', text)

    def test_set_tracks_use_their_own_titles_times_and_public_links(self):
        tracks = [dict(title=name, start=t, source=f'https://music.example.org/part/{i}/')
                  for i, (name, t) in enumerate([('Sunrise', 0), ('Noon', 11), ('Dusk', 24)])]
        collection = dict(self.a, tracks=tracks)
        stock = [collection, self.b]
        cues = timeline(dict(clips=[clip(collection, 8)], mix={}), stock)
        self.assertSongs(cues, [(8, 'Sunrise'), (19, 'Noon'), (32, 'Dusk')])
        text = format_credits(cues)
        for (_, row), part in zip(cues, tracks):
            self.assertEqual(row['artist'], collection['artist'])
            self.assertEqual(row['license'], collection['license'])
            self.assertEqual(row['source'], part['source'])
            self.assertIn(part['source'], text)
        queue = dict(self.queue, playlist=stock, offset=14, speed=2, duration=8)
        cues = timeline(dict(clips=[queue], mix={}), stock)
        # The renderer moves the first four seconds to the wrap. Dusk begins
        # at source second 20 in the mix, or 3 + (20 - 14) / 2 on the timeline.
        self.assertSongs(cues, [(3, 'Noon'), (6, 'Dusk'), (9, 'Aster')])
