"""Independent flame controls and the recording paired with one fireplace."""
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtWidgets import QCheckBox, QFrame, QScrollArea, QSlider
import behavior
import firelight
import style
import util


@lru_cache(maxsize=1)
def recordings():
    return tuple(r for r in util.stock() if r['kind']=='Fire' and r['file'].startswith('recordings/'))


def matching_bed(clips, fire):
    """Use an explicit pair first. Older rooms paired by start time and order."""
    tag = fire.get('fire_id')
    def matches(c):
        return abs(c['start'] - fire['start']) < .04 and c.get('fire_id') == tag
    beds = [c for c in clips if c.get('bed') and c['track'].startswith('A') and matches(c)
            and Path(c['path']).parent.resolve() == (behavior.LIB/'recordings').resolve()]
    if not beds:
        return None
    # An unlinked second fireplace must never silently take the first one's
    # sound. New pairs are explicitly linked when their sound is changed.
    fires = [c for c in clips if c.get('prop') in behavior.HEARTHS and matches(c)]
    slot = next((i for i, c in enumerate(fires) if c is fire), 0)
    return beds[slot] if slot < len(beds) else None


def link_bed(fire, bed):
    if not fire.get('fire_id') or fire['fire_id'] != bed.get('fire_id'):
        fire['fire_id'] = bed['fire_id'] = uuid4().hex


def add_bed(project, fire):
    start, duration = fire['start'], fire['duration']
    busy = {c['track'] for c in project['clips'] if c['start'] < start + duration
            and c['start'] + c['duration'] > start}
    tracks = ('A1', 'A2', 'A4', 'A5', 'A3')
    usable = [t for t in tracks if not project.get('mix', {}).get(t, {}).get('off')]
    track = next((t for t in usable if t not in busy), (usable or tracks)[0])
    bed = dict(track=track, bed=True, start=start, duration=duration, fade=min(.18, duration/2))
    link_bed(fire, bed)
    project['clips'].append(bed)
    return bed


def flame_settings(fire):
    """Keep the existing smoke level on first enabling adjustable firelight."""
    settings = firelight.settings(fire)
    if not fire.get('firelight'):
        source = fire.get('burn') or fire
        smoke = source.get('smoke', 'none') != 'none'
        settings['density'] = firelight.number(source.get('density'), .55, 0, 1) if smoke else 0.
    return settings


class FireControls(QScrollArea):
    """All mutations are confined to the open HearthDialog's private project."""
    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setWidgetResizable(True)
        self.setFixedWidth(265)
        self.setStyleSheet('QCheckBox::indicator:unchecked {border:1px solid #737883;'
                           'border-radius:3px;background:#181a20;}')
        panel, form = style.box(gap=8, margin=(0, 0, 6, 0))
        self.setWidget(panel)
        form.addWidget(style.label('Fire settings', 'title'))
        self.enabled = QCheckBox('Simulate firelight')
        self.enabled.setToolTip('Adjusting the flame sliders enables lighting and animated smoke.')
        self.enabled.toggled.connect(lambda on: self.adjust('enabled', on))
        form.addWidget(self.enabled)
        self.color = None
        if hasattr(behavior, 'FLAMES'):
            row, fields = style.box(True)
            fields.addWidget(style.label('Flame color', 'muted'))
            self.color = style.combo([v[0] for v in behavior.FLAMES.values()])
            self.color.setAccessibleName('Flame color')
            self.color.currentIndexChanged.connect(editor.change_color)
            fields.addWidget(self.color, 1)
            form.addWidget(row)
        self.color_note = style.label('', 'hint')
        self.color_note.setWordWrap(True)
        form.addWidget(self.color_note)
        self.sliders = {}
        for key, label in (('power', 'Intensity'), ('flicker', 'Flicker'),
                           ('sparks', 'Sparks'), ('density', 'Smoke')):
            _, low, high = firelight.FIELDS[key]
            self.sliders[key] = self.slider(form, label, low, high,
                                           lambda value, k=key: self.adjust(k, value))

        form.addSpacing(3)
        form.addWidget(style.line())
        form.addWidget(style.label('Fire sound', 'title'))
        self.sounds = recordings()
        self.recording = style.combo([])
        self.recording.setAccessibleName('Fire recording')
        self.recording.currentIndexChanged.connect(self.choose)
        form.addWidget(self.recording)
        row, fields = style.box(True, gap=12)
        self.listen = style.button('Listen', self.audition, '', 'play',
                                   tip='Audition this recording alone. Play preview includes the burn schedule.')
        fields.addWidget(self.listen, 1)
        editor.transport.audition.playingChanged.connect(self.listening)
        self.mute = QCheckBox('Mute')
        self.mute.setAccessibleName('Mute fire sound')
        self.mute.toggled.connect(lambda checked: self.sound_setting('muted', checked))
        fields.addWidget(self.mute)
        form.addWidget(row)
        self.volume = self.slider(form, 'Volume', 0, 2, lambda v: self.sound_setting('volume', v))
        self.match = self.breaks = None
        if editor.fire.get('burn'):
            self.match = QCheckBox('Follow burn schedule')
            self.match.toggled.connect(lambda on: self.schedule_setting('sound', on))
            form.addWidget(self.match)
            if hasattr(behavior, 'break_events'):
                self.breaks = self.slider(form, 'Log breaks', 0, 1.5,
                                          lambda v: self.schedule_setting('break_volume', v))
        self.track = style.label('', 'hint')
        self.track.setWordWrap(True)
        form.addWidget(self.track)
        form.addStretch()
        self.reset()

    def slider(self, form, label, low, high, change):
        row, fields = style.box(True)
        title = style.label(label, 'muted')
        title.setMinimumWidth(74)
        fields.addWidget(title)
        slider = QSlider(Qt.Horizontal)
        slider.setAccessibleName(label)
        slider.setRange(round(low*100), round(high*100))
        slider.setPageStep(10)
        fields.addWidget(slider, 1)
        number = style.label(f'{slider.value()}%', 'hint')
        number.setMinimumWidth(number.fontMetrics().horizontalAdvance('200%'))
        number.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        fields.addWidget(number)
        form.addWidget(row)
        slider.valueChanged.connect(lambda x: number.setText(f'{x}%'))
        slider.valueChanged.connect(lambda x: change(x/100) if not self.syncing else None)
        return slider

    def reset(self):
        self.bed = matching_bed(self.editor.project['clips'], self.editor.fire)
        self.syncing = True
        combo = self.recording
        with QSignalBlocker(combo):
            combo.clear()
            if self.bed is None:
                combo.addItem('Add fire sound…')
            for sound in self.sounds:
                combo.addItem(sound['name'], sound['path'])
                combo.setItemData(combo.count()-1, sound['genre'], Qt.ToolTipRole)
            if self.bed:
                path = self.bed['path']
                if combo.findData(path) == -1:
                    combo.addItem(self.bed.get('name', Path(path).stem), path)
                combo.setCurrentIndex(combo.findData(path))
        self.sync_sound()
        self.syncing = False

    def sync(self, fuel):
        fire = self.editor.fire
        settings = flame_settings(fire)
        self.syncing = True
        with QSignalBlocker(self.enabled):
            self.enabled.setChecked(settings['enabled'])
        for key, slider in self.sliders.items():
            slider.setValue(round(settings[key]*100))
        if self.color:
            fixed = behavior.fire_state(fire, fuel) not in behavior.FUEL
            with QSignalBlocker(self.color):
                self.color.setCurrentIndex(list(behavior.FLAMES).index(behavior.flame_color(fire)))
                self.color.setEnabled(not fixed)
            self.color_note.setVisible(fixed)
        else:
            self.color_note.setVisible(fuel == 'empty')
        if fuel == 'empty':
            self.color_note.setText('Unlit hearth. These settings apply when the fire is lit.')
        else:
            self.color_note.setText('Recorded flames have a fixed color.')
        self.syncing = False

    def adjust(self, key, value):
        fire = self.editor.fire
        settings = flame_settings(fire)
        settings['enabled'] = True
        settings[key] = value
        fire['firelight'] = settings
        self.editor.refresh()

    def sync_sound(self):
        self.syncing = True
        bed = self.bed or {}
        mix = self.editor.project.get('mix', {}).get(bed.get('track'), {})
        muted = bed.get('muted', False)
        self.volume.setEnabled(bool(bed))
        self.volume.setValue(round(bed.get('volume', 1)*100))
        self.mute.setEnabled(bool(bed))
        with QSignalBlocker(self.mute):
            self.mute.setChecked(muted)
        self.listen.setEnabled(bool(bed) and not muted and self.volume.value() > 0)
        if self.match:
            burn = self.editor.fire['burn']
            self.match.setEnabled(bool(bed))
            with QSignalBlocker(self.match):
                self.match.setChecked(burn.get('sound', True))
            if self.breaks:
                self.breaks.setEnabled(bool(bed) and self.match.isChecked())
                self.breaks.setValue(round(burn.get('break_volume', 1)*100))
        if not bed:
            self.track.setText('Choose a recording to add it with this fire.')
        elif bed.get('hidden') or mix.get('off') or mix.get('level') == 0:
            self.track.setText(f"{bed['track']} is silent in the timeline mix.")
        elif muted or not self.volume.value():
            self.track.setText(f"Fire sound is silent on {bed['track']}.")
        else:
            self.track.setText(f"Plays on {bed['track']} with this fire.")
        self.syncing = False

    def choose(self, row):
        path = self.recording.itemData(row)
        if not path:
            return
        was_playing = self.editor.transport.audition.isPlaying()
        if was_playing:
            self.editor.stop()
        self.editor.update_playing()
        if self.bed is None:
            self.bed = add_bed(self.editor.project, self.editor.fire)
            with QSignalBlocker(self.recording):
                self.recording.removeItem(0)
        link_bed(self.editor.fire, self.bed)
        self.bed.update(path=path, name=self.recording.currentText())
        self.sync_sound()
        if was_playing:
            self.audition()

    def sound_setting(self, key, value):
        if not self.bed:
            return
        link_bed(self.editor.fire, self.bed)
        self.bed[key] = value
        transport = self.editor.transport
        self.editor.update_playing()
        if transport.audition.isPlaying():
            if self.bed.get('muted') or not self.bed.get('volume', 1):
                self.editor.stop()
            else:
                transport.set_trim(self.bed.get('volume', 1))
        self.sync_sound()

    def schedule_setting(self, key, value):
        self.editor.update_playing()
        self.editor.fire['burn'][key] = value
        if self.bed:
            link_bed(self.editor.fire, self.bed)
        self.sync_sound()

    def audition(self):
        if self.bed:
            if self.editor.transport.stream or self.editor.resume.isActive():
                self.editor.stop()
            self.editor.transport.listen(self.bed['path'], trim=self.bed.get('volume', 1))

    def listening(self, playing):
        self.listen.setText('Stop' if playing else 'Listen')
        self.listen.setIcon(style.icon('pause' if playing else 'play'))
