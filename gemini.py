"""Opt-in Google Gemini requests for Embercut. No persistent settings or credentials."""
import base64
import json
import re

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QComboBox, QDialog, QLineEdit, QVBoxLayout

import style
import util

_MODELS = 'https://generativelanguage.googleapis.com/v1beta/models'
_TEXT = {
    'gemini-helium': 'Gemini Helium',
    'gemini-4-neon': 'Gemini Neon',
    'gemini-4-carbon': 'Gemini Carbon',
    'gemini-3.8-flash': 'Gemini 3.8 Flash',
}
_IMAGE = {
    'gemini-nano-banana-3': 'Nano Banana 3',
    'gemini-nano-banana-2.1': 'Nano Banana 2.1',
    'gemini-3.1-flash-image': 'Nano Banana 2',
    'gemini-3-pro-image': 'Nano Banana Pro',
    'gemini-3.1-flash-lite-image': 'Nano Banana 2 Lite',
    'gemini-2.5-flash-image': 'Nano Banana',
}
_HIGH_RES = {'gemini-nano-banana-3', 'gemini-nano-banana-2.1',
             'gemini-3.1-flash-image', 'gemini-3-pro-image'}
_MODEL_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}')
_SCHEMA = {
    'type': 'object',
    'properties': {
        'title': {'type': 'string', 'description': 'A descriptive title under 90 characters'},
        'description': {'type': 'string', 'description': 'Two sentences about the scene'},
        'tags': {'type': 'string', 'description': 'Comma-separated relevant tags'},
    },
    'required': ['title', 'description', 'tags'],
    'additionalProperties': False,
}


def defaults():
    return {'key': '', 'text': next(iter(_TEXT)), 'image': next(iter(_IMAGE))}


def _key(value):
    key = value.strip()
    if not key:
        raise ValueError('Enter a Gemini API key from Google AI Studio.')
    if not re.fullmatch(r'[!-~]+', key):
        raise ValueError('Check the Gemini key for spaces or invalid characters.')
    return key


def _model(value):
    name = value.strip().removeprefix('models/')
    if not _MODEL_ID.fullmatch(name) or '..' in name:
        raise ValueError('Choose a model or enter its model ID without a URL.')
    return name


def _http():
    # Importing requests and its character set detectors takes about 0.4 s.
    # Defer it from application startup to the first Gemini request.
    import requests
    return requests


def __getattr__(name):
    # Keep gemini.requests available to callers and tests that patch it.
    if name == 'requests':
        return _http()
    raise AttributeError(f'module {__name__!r} has no attribute {name!r}')


def _response(request, url, key, timeout, **kwargs):
    # Neither transport exceptions nor remote error bodies are surfaced to the
    # user. They can contain request details, including credentials or prompts.
    http = _http()
    try:
        response = request(url, headers={'x-goog-api-key': key}, timeout=(12, timeout),
                           allow_redirects=False, **kwargs)
    except http.Timeout:
        raise RuntimeError('Gemini timed out. Check API usage before resubmitting a generation request.') from None
    except http.RequestException:
        raise RuntimeError('Could not reach the Gemini API. Check your connection.') from None
    status = response.status_code
    try:
        data = response.json()
    except ValueError:
        data = None
    if status != 200:
        reason = {
            400: 'Check your key, model and request settings.',
            401: 'Check your Gemini key. A new key may take a minute to activate.',
            403: 'Check key restrictions, project permissions and model availability.',
            404: 'Check the model ID and access for this project.',
            429: 'Check your Gemini quota, rate limits and billing.',
            503: 'The model is temporarily unavailable. Try again later.',
        }.get(status, 'Check the Gemini API service and try again later.')
        if isinstance(data, dict) and isinstance(data.get('error'), dict):
            details = data['error'].get('details')
            if isinstance(details, list) and any(
                    isinstance(d, dict) and d.get('reason') in ('API_KEY_INVALID', 'API_KEY_EXPIRED')
                    for d in details):
                reason = 'The key is invalid or expired. Check the key in Google AI Studio.'
        raise RuntimeError(f'Gemini returned HTTP {status}. {reason}')
    if not isinstance(data, dict):
        raise ValueError('Gemini returned an unreadable response. Check the connection and selected model.')
    return data


def list_models(key, cancelled=lambda: False):
    """Explicit, read-only model discovery. No generation or user input."""
    key = _key(key)
    params = {'pageSize': 1000}
    names, seen = set(), set()
    while not cancelled():
        data = _response(_http().get, _MODELS, key, 25, params=params)
        entries = data.get('models', [])
        if not isinstance(entries, list):
            raise ValueError('Gemini returned an unreadable model list.')
        for item in entries:
            if not isinstance(item, dict) or not isinstance(item.get('name'), str):
                continue
            methods = item.get('supportedGenerationMethods', [])
            name = item['name'].removeprefix('models/')
            if (isinstance(methods, list) and 'generateContent' in methods
                    and _MODEL_ID.fullmatch(name) and name.startswith('gemini-')):
                names.add(name)
        token = data.get('nextPageToken')
        if not token:
            break
        if not isinstance(token, str) or token in seen:
            raise ValueError('Gemini returned an invalid model list. You can enter an ID manually.')
        seen.add(token)
        params = dict(params, pageToken=token)
    return sorted(names)


def _request_body(task, prompt, ratio, model):
    body = {'contents': [{'role': 'user', 'parts': [{'text': prompt}]}]}
    if task == 'art':
        image = {'aspectRatio': ratio}
        if model in _HIGH_RES:
            image['imageSize'] = '2K'
        body['generationConfig'] = {'responseModalities': ['IMAGE'], 'imageConfig': image}
    else:
        config = {'maxOutputTokens': 4096}
        if task == 'copy':
            instruction = (
                'Draft YouTube metadata for an original ambience video based on the scene. '
                'Use the language of the prompt. Write a title under 90 characters, a two-sentence '
                'description and comma-separated tags. Avoid invented claims about duration, '
                'recording location, health, income or music licensing.')
            config.update(responseMimeType='application/json', responseJsonSchema=_SCHEMA)
        else:
            instruction = (
                f'Refine this idea for a single atmospheric {ratio} video background. '
                'Preserve the subject, style and language. Describe framing, textures, lighting '
                'and colors. Keep the scene free of lettering and logos. Return only the '
                'finished image prompt, under 160 words.')
        body['systemInstruction'] = {'parts': [{'text': instruction}]}
        body['generationConfig'] = config
    return body


def _parts(data):
    feedback = data.get('promptFeedback')
    if isinstance(feedback, dict) and feedback.get('blockReason'):
        raise ValueError('Gemini blocked this prompt. Review the content before trying again.')
    candidates = data.get('candidates')
    if not isinstance(candidates, list) or not candidates or not isinstance(candidates[0], dict):
        raise ValueError('Gemini returned no result. Check the prompt and model.')
    candidate = candidates[0]
    reason = candidate.get('finishReason')
    if reason == 'MAX_TOKENS':
        raise ValueError('Gemini stopped before completing the result. Try a shorter prompt.')
    if reason and reason != 'STOP':
        if reason == 'NO_IMAGE':
            raise ValueError('Gemini returned no image. Choose a Nano Banana model and describe a scene.')
        raise ValueError('Gemini stopped generation. Review the prompt and selected model.')
    content = candidate.get('content')
    parts = content.get('parts', []) if isinstance(content, dict) else []
    if not isinstance(parts, list):
        raise ValueError('Gemini returned an unreadable result.')
    return [p for p in parts if isinstance(p, dict) and not p.get('thought')]


def _save_image(parts):
    # Preserve the original file and its metadata. Decode first, using only
    # supported raster formats, and never fetch a URL from model output.
    for part in parts:
        blob = part.get('inlineData')
        if not isinstance(blob, dict) or not isinstance(blob.get('data'), str):
            continue
        fmt = {'image/png': 'png', 'image/jpeg': 'jpg', 'image/webp': 'webp'}.get(str(blob.get('mimeType')))
        if not fmt:
            continue
        try:
            raw = base64.b64decode(blob['data'], validate=True)
        except ValueError:
            continue
        if QImage.fromData(raw, fmt.upper()).isNull():
            continue
        path = util.fresh('Gemini scene', fmt)
        try:
            with open(path, 'xb') as handle:
                handle.write(raw)
        except OSError:
            raise RuntimeError('Could not save the generated image. Check local storage and permissions.') from None
        return path
    raise ValueError('Gemini returned no usable image. Choose a Nano Banana model and describe a scene.')


def api_call(config, task, prompt, ratio='16:9'):
    """Return a local image path, refined text or an editable listing dictionary."""
    if task not in ('art', 'refine', 'copy'):
        raise ValueError('Unknown Gemini task.')
    if not prompt.strip():
        raise ValueError('Enter a prompt first.')
    if ratio not in ('16:9', '9:16', '1:1'):
        raise ValueError('Choose landscape, portrait or square for Gemini.')
    key = _key(config.get('key', ''))
    model = _model(config.get('image' if task == 'art' else 'text', ''))
    if model == key:
        raise ValueError('Enter a model ID in the model field.')
    body = _request_body(task, prompt, ratio, model)
    data = _response(_http().post, f'{_MODELS}/{model}:generateContent', key, 240, json=body)
    parts = _parts(data)
    if task == 'art':
        return _save_image(parts)
    text = ''.join(part['text'] for part in parts if isinstance(part.get('text'), str)).strip()
    if not text:
        raise ValueError('Gemini returned no text. Select a text generation model.')
    if task == 'refine':
        return text
    try:
        doc = json.loads(text)
        if isinstance(doc, dict) and all(isinstance(doc.get(k), str) and doc[k].strip()
                                         for k in _SCHEMA['required']):
            return {k: doc[k].strip() for k in _SCHEMA['required']}
    except ValueError:
        pass
    raise ValueError('Gemini returned an incomplete listing. Check that your text model supports structured output.')


class _ModelBox(QComboBox):
    """Offer friendly model names while accepting any compatible model ID."""
    def __init__(self, choices, value):
        super().__init__()
        self.setMinimumHeight(34)
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.NoInsert)
        self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        for name, label in choices.items():
            self.addItem(f'{label}   ·   {name}', name)
        self.choose(value)

    def choose(self, name):
        index = self.findData(name)
        if index < 0:
            self.setEditText(name)
        else:
            self.setCurrentIndex(index)
            self.setEditText(self.itemText(index))

    def value(self):
        index = self.findText(self.currentText())
        return self.itemData(index) if index >= 0 else self.currentText().strip()


class GeminiConnection(QDialog):
    def __init__(self, parent, config):
        super().__init__(parent)
        self.config = config
        self.job = None
        self.closed = False
        self.setWindowTitle('Gemini connection')
        self.setMinimumWidth(480)
        self.resize(525, 492)
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(22, 20, 22, 20)
        head, line = style.box(True)
        line.addWidget(style.label('Gemini connection', 'head'))
        line.addStretch()
        line.addWidget(style.label('Session key set' if config.get('key') else 'Session only', 'badge'))
        layout.addWidget(head)
        intro = style.label('Your key stays in memory until you disconnect or quit. '
                            'Generating artwork or text sends the prompt to Google and may incur charges.', 'muted')
        intro.setWordWrap(True)
        layout.addWidget(intro)
        entry, line = style.box(True)
        self.key = QLineEdit()
        self.key.setAccessibleName('Gemini API key')
        self.key.setEchoMode(QLineEdit.Password)
        self.key.setPlaceholderText('Keep the current key or enter a new one' if config.get('key') else 'Gemini API key')
        line.addWidget(self.key, 1)
        self.check = style.button('Check models', self.check_models,
                                  tip='Ask Google for model names using your key. Sends no prompt.')
        line.addWidget(self.check)
        layout.addWidget(entry)
        panel, inner = style.box(margin=12, gap=7, style='panel')
        layout.addWidget(panel)
        self.text = _ModelBox(_TEXT, config.get('text', defaults()['text']))
        self.image = _ModelBox(_IMAGE, config.get('image', defaults()['image']))
        for field, label in [(self.text, 'Prompt and listing model'), (self.image, 'Image model')]:
            field.setAccessibleName(label)
            inner.addWidget(style.label(label, 'hint'))
            inner.addWidget(field)
        self.resolution = style.label('', 'hint')
        self.resolution.setWordWrap(True)
        self.image.currentTextChanged.connect(self.update_resolution)
        self.update_resolution()
        inner.addWidget(self.resolution)
        self.status = style.label('Choose a preset or type a model ID. “Check models” sends only your key to Google.', 'muted')
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        links = style.label('<a style="color:#e8c495" href="https://aistudio.google.com/apikey">Google AI Studio keys</a>'
                            '　·　<a style="color:#e8c495" href="https://ai.google.dev/gemini-api/docs/pricing">Pricing</a>'
                            '　·　<a style="color:#e8c495" href="https://ai.google.dev/gemini-api/docs/image-generation">Image models</a>')
        links.setOpenExternalLinks(True)
        layout.addWidget(links)
        actions, line = style.box(True)
        disconnect = style.button('Disconnect', self.clear, 'flat')
        disconnect.setEnabled(bool(config.get('key')))
        line.addWidget(disconnect)
        line.addStretch()
        line.addWidget(style.button('Cancel', self.reject))
        line.addWidget(style.button('Use for session', self.submit, 'accent'))
        layout.addWidget(actions)

    def update_resolution(self):
        name = self.image.value().removeprefix('models/')
        self.resolution.setText('Requests 2K artwork in the project aspect ratio.' if name in _HIGH_RES else
                                'Uses the model’s default resolution in the project aspect ratio.')

    def session_key(self):
        return _key(self.key.text().strip() or self.config.get('key', ''))

    def check_models(self):
        if self.job:
            return
        try:
            key = self.session_key()
        except ValueError as error:
            self.status.setText(str(error))
            return
        self.check.setEnabled(False)
        self.key.setEnabled(False)
        self.status.setText('Checking model names with Google…')
        self.job = style.Job(lambda job: list_models(key, lambda: job.cancel))
        self.job.start(self.models_loaded, self.models_failed)

    def models_loaded(self, names):
        if self.closed:
            return
        self.finish_check()
        for name in names:
            field = self.image if ('-image' in name or '-banana-' in name) else self.text
            if field.findData(name) < 0:
                field.addItem(name, name)
        if names:
            self.status.setText(f'Google listed {len(names)} Gemini models. Presets remain available. '
                                'Access and billing depend on your project.')
        else:
            self.status.setText('Google returned no compatible model names. You can enter a model ID manually.')

    def models_failed(self, error):
        if not self.closed:
            self.finish_check()
            self.status.setText(error)

    def finish_check(self):
        self.job = None
        self.check.setEnabled(True)
        self.key.setEnabled(True)

    def submit(self):
        try:
            key = self.session_key()
            text, image = _model(self.text.value()), _model(self.image.value())
            if key in (text, image):
                raise ValueError('Enter model IDs in the model fields.')
        except ValueError as error:
            self.status.setText(str(error))
            return
        self.config.update(key=key, text=text, image=image)
        self.accept()

    def clear(self):
        self.config['key'] = ''
        self.accept()

    def done(self, result):
        self.closed = True
        if self.job:
            self.job.cancel = True
            self.job = None
        self.key.clear()
        super().done(result)
