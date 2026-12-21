"""Gemini contract and session checks. No API key or network access required."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import base64
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QBuffer, QIODevice, QThreadPool
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication, QDialog, QLineEdit

import gemini


def response(data, status=200):
    return Mock(status_code=status, json=Mock(return_value=data))


def answer(*parts, finish='STOP'):
    return response({'candidates': [{'finishReason': finish, 'content': {'parts': list(parts)}}]})


def picture(fmt):
    image = QImage(24, 12, QImage.Format_RGB32)
    image.fill(QColor('#412b54'))
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    assert image.save(buffer, fmt)
    return bytes(buffer.data())


class GeminiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.session = dict(gemini.defaults(), key='test-only-session-key')
        self.get = self.enterContext(patch.object(gemini.requests, 'get'))
        self.post = self.enterContext(patch.object(gemini.requests, 'post'))
        self.files = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(gemini.util, 'DATA', self.files))

    def test_prompt_and_transport(self):
        self.post.return_value = answer({'thought': True, 'text': 'do not use'},
                                        {'text': 'A copper '}, {'text': 'lantern.'})
        self.assertEqual(gemini.api_call(self.session, 'refine', 'lantern', '9:16'), 'A copper lantern.')
        args, opts = self.post.call_args
        self.assertEqual(args[0], 'https://generativelanguage.googleapis.com/v1beta/models/' +
                         self.session['text'] + ':generateContent')
        self.assertEqual(opts['headers'], {'x-goog-api-key': self.session['key']})
        self.assertFalse(opts['allow_redirects'])
        self.assertNotIn(self.session['key'], str(opts['json']))
        self.assertEqual(opts['json']['contents'][0]['parts'], [{'text': 'lantern'}])
        self.assertIn('9:16', opts['json']['systemInstruction']['parts'][0]['text'])
        self.post.assert_called_once()
        self.get.assert_not_called()

    def test_listing_schema_and_validation(self):
        listing = {'title': 'Candlelit Hall', 'description': 'Twilight falls. The fire glows.',
                   'tags': 'fire, snow'}
        self.post.return_value = answer({'text': json.dumps(listing)})
        self.assertEqual(gemini.api_call(self.session, 'copy', 'fire'), listing)
        cfg = self.post.call_args.kwargs['json']['generationConfig']
        self.assertEqual(cfg['responseMimeType'], 'application/json')
        self.assertEqual(set(cfg['responseJsonSchema']['required']), set(listing))
        for bad in ('[]', 'not JSON', '{}', json.dumps(dict(listing, title='')),
                    json.dumps(dict(listing, tags=['tag']))):
            self.post.return_value = answer({'text': bad})
            with self.assertRaisesRegex(ValueError, 'listing'):
                gemini.api_call(self.session, 'copy', 'fire')

    def test_artwork_and_resolution(self):
        for fmt, mime, model, ratio, sized in [
                ('PNG', 'image/png', 'gemini-nano-banana-3', '16:9', True),
                ('JPEG', 'image/jpeg', 'gemini-3.1-flash-image', '9:16', True),
                ('PNG', 'image/png', 'gemini-3-pro-image', '1:1', True),
                ('JPEG', 'image/jpeg', 'gemini-2.5-flash-image', '1:1', False)]:
            with self.subTest(model=model):
                raw = picture(fmt)
                data = {'mimeType': mime, 'data': base64.b64encode(raw).decode()}
                self.post.return_value = answer(
                    {'thought': True, 'inlineData': {'mimeType': 'image/png', 'data': 'bad'}},
                    {'text': 'Done'}, {'inlineData': data})
                path = Path(gemini.api_call(dict(self.session, image=model), 'art', 'snow', ratio))
                self.assertTrue(path.is_absolute())
                self.assertEqual(path.read_bytes(), raw)
                self.assertFalse(QImage(str(path)).isNull())
                args, opts = self.post.call_args
                self.assertTrue(args[0].endswith('/' + model + ':generateContent'))
                cfg = opts['json']['generationConfig']
                self.assertEqual(cfg['responseModalities'], ['IMAGE'])
                self.assertEqual(cfg['imageConfig']['aspectRatio'], ratio)
                self.assertEqual(cfg['imageConfig'].get('imageSize'), '2K' if sized else None)

    def test_invalid_image_or_blocked_result_writes_nothing(self):
        for result in [
                response({'promptFeedback': {'blockReason': 'SAFETY'}}),
                answer({'text': 'try elsewhere'}, finish='NO_IMAGE'),
                answer({'text': 'incomplete'}, finish='MAX_TOKENS'),
                answer({'text': 'bad'}, finish='IMAGE_SAFETY'),
                answer({'inlineData': {'mimeType': 'image/png', 'data': 'not valid'}}),
                answer({'inlineData': {'mimeType': 'image/jpeg', 'data': 'YWJjZA=='}}),
                answer({'fileData': {'fileUri': 'https://example.com/'}}),
                response({}), response(None)]:
            self.post.return_value = result
            with self.assertRaises(ValueError):
                gemini.api_call(self.session, 'art', 'snow')
        self.get.assert_not_called()
        self.assertEqual(list(self.files.iterdir()), [])

    def test_errors_hide_provider_details_and_do_not_retry(self):
        secret = self.session['key'] + ' private prompt'
        for status in [301, 400, 401, 403, 404, 429, 500, 503]:
            self.post.return_value = response({'error': {'message': secret}}, status)
            with self.assertRaises(RuntimeError) as error:
                gemini.api_call(self.session, 'art', 'private prompt')
            self.assertNotIn(self.session['key'], str(error.exception))
            self.assertNotIn('private prompt', str(error.exception))
            self.assertIn(str(status), str(error.exception))
        self.post.side_effect = gemini.requests.Timeout(secret)
        with self.assertRaises(RuntimeError) as error:
            gemini.api_call(self.session, 'art', 'private prompt')
        self.assertNotIn(secret, str(error.exception))
        self.assertEqual(self.post.call_count, 9)

    def test_invalid_session_is_local(self):
        for changes in ({'text': 'https://example.com/'}, {'text': 'models/../unsafe'},
                        {'text': 'x?key=secret'}, {'key': ''}, {'key': 'abc\nxyz'},
                        {'text': self.session['key']}):
            with self.assertRaises(ValueError):
                gemini.api_call(dict(self.session, **changes), 'refine', 'snow')
        for task, prompt, ratio in [('bad', 'x', '16:9'), ('art', '', '16:9'), ('art', 'x', '3:1')]:
            with self.assertRaises(ValueError):
                gemini.api_call(self.session, task, prompt, ratio)
        self.post.assert_not_called()
        self.get.assert_not_called()

    def test_list_models_pagination(self):
        def model(name, method='generateContent'):
            return {'name': 'models/' + name, 'supportedGenerationMethods': [method]}

        self.get.side_effect = [
            response({'models': [model('gemini-example'), model('gemini-vector', 'embedContent')],
                      'nextPageToken': 'p2'}),
            response({'models': [model('gemini-example'), model('gemini-example-image')]})]
        self.assertEqual(gemini.list_models(self.session['key']), ['gemini-example', 'gemini-example-image'])
        self.assertEqual(self.get.call_count, 2)
        args, opts = self.get.call_args
        self.assertEqual(args[0], 'https://generativelanguage.googleapis.com/v1beta/models')
        self.assertEqual(opts['params'], {'pageSize': 1000, 'pageToken': 'p2'})
        self.assertFalse(opts['allow_redirects'])
        self.assertEqual(opts['headers'], {'x-goog-api-key': self.session['key']})
        self.post.assert_not_called()

    def test_connection_cancel_apply_disconnect(self):
        initial = dict(self.session)
        d = gemini.GeminiConnection(None, self.session)
        self.assertEqual(d.key.echoMode(), QLineEdit.Password)
        self.assertEqual(d.key.text(), '')
        d.key.setText('replacement')
        d.text.setEditText('new-model')
        d.reject()
        self.assertEqual(self.session, initial)
        self.assertEqual(d.key.text(), '')
        d = gemini.GeminiConnection(None, self.session)
        d.text.setEditText('models/gemini-manual')
        d.image.setCurrentIndex(d.image.findData('gemini-3-pro-image'))
        d.submit()
        self.assertEqual(d.result(), QDialog.Accepted)
        self.assertEqual(self.session['key'], initial['key'])
        self.assertEqual(self.session['text'], 'gemini-manual')
        self.assertEqual(self.session['image'], 'gemini-3-pro-image')
        d = gemini.GeminiConnection(None, self.session)
        d.clear()
        self.assertFalse(self.session['key'])
        self.assertEqual(d.result(), QDialog.Accepted)
        self.get.assert_not_called()
        self.post.assert_not_called()

    def test_connection_model_check_requires_explicit_action(self):
        config = gemini.defaults()
        d = gemini.GeminiConnection(None, config)
        d.submit()
        self.assertFalse(d.closed)
        d.key.setText('session-only')
        self.get.assert_not_called()
        self.get.return_value = response({'models': [
            {'name': 'models/gemini-future-image', 'supportedGenerationMethods': ['generateContent']}]})
        d.check_models()
        self.assertTrue(QThreadPool.globalInstance().waitForDone(3000))
        self.app.processEvents()
        self.assertGreaterEqual(d.image.findData('gemini-future-image'), 0)
        self.assertEqual(config, gemini.defaults())
        self.assertTrue(d.check.isEnabled())
        d.submit()
        self.assertEqual(config['key'], 'session-only')
        self.assertEqual(d.key.text(), '')
        self.post.assert_not_called()


if __name__ == '__main__':
    unittest.main()
