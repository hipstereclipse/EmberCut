# Gemini and Nano Banana in Embercut

Use Gemini to refine a scene prompt, draft a YouTube listing or generate a still with Nano Banana. Embercut applies the selected camera motion and effects locally. You can keep using the local scene builder and editor without a Google key.

## Connect for one session

1. Create or select a Gemini API key in [Google AI Studio](https://aistudio.google.com/apikey). Choose your own project and check [pricing](https://ai.google.dev/gemini-api/docs/pricing) and [rate limits](https://ai.google.dev/gemini-api/docs/rate-limits). Model access and charges depend on your project.
2. In Embercut, open **Generate**, choose **Gemini** and open **Gemini connection**. Paste the key into the masked key field.
3. Choose a text model and an image model, or type their IDs directly. Embercut accepts a bare ID or one starting with `models/`. Use Google's [model directory](https://ai.google.dev/gemini-api/docs/models) for current IDs.
4. Optionally choose **Check models**. This sends an authenticated [list models request](https://aistudio.google.com/api-reference/models/list-models) to Google without a prompt. The menus keep their presets and add names advertised for `generateContent`. The check groups models by name and cannot confirm whether every model supports a specific output or billing tier.
5. Choose **Use for session**. This saves the choice in memory without generating anything. **Cancel** discards uncommitted changes. Reopen the dialog to change models without entering the key again, or select **Disconnect** to remove the session key.

## Generate from a prompt

- **Refine with AI** uses [Gemini text generation](https://ai.google.dev/gemini-api/docs/generate-content/text-generation) to revise the prompt while keeping the subject and frame shape. Edit the result before using it.
- **AI listing** uses [structured output](https://ai.google.dev/gemini-api/docs/generate-content/structured-output) to draft a title, description and comma-separated tags. Review the text before applying it. This operation does not publish anything.
- **Generate AI artwork & animate** requests one [Nano Banana image](https://ai.google.dev/gemini-api/docs/generate-content/image-generation) in landscape (16:9), portrait (9:16) or square (1:1) format. Embercut validates the returned PNG, JPEG or WebP and saves the original image bytes in its local application data folder. The timeline references this file. Keep it with the project when moving to another machine.

The default text model is Gemini Helium (`gemini-helium`). Other presets include Gemini Neon, Gemini Carbon and Gemini 3.8 Flash. For listings, select a model that supports JSON Schema.

| Image preset | Model ID | Requested resolution |
| --- | --- | --- |
| Nano Banana 3 (default) | `gemini-nano-banana-3` | 2K |
| Nano Banana 2.1 | `gemini-nano-banana-2.1` | 2K |
| Nano Banana 2 | `gemini-3.1-flash-image` | 2K |
| Nano Banana Pro | `gemini-3-pro-image` | 2K |
| Nano Banana 2 Lite | `gemini-3.1-flash-lite-image` | Model default |
| Nano Banana | `gemini-2.5-flash-image` | Model default |

Other image IDs use the model’s default resolution. The video export resolution is a separate setting. Google documents its [SynthID watermark](https://ai.google.dev/gemini-api/docs/image-generation) for generated images.

## Privacy and troubleshooting

Embercut keeps the key in memory for the current session. It sends the key in the `x-goog-api-key` header to `generativelanguage.googleapis.com` over HTTPS. It does not write the key to project files, application settings or logs. The connection dialog's **Disconnect** action clears the local session key. To revoke the key at Google, use [AI Studio key management](https://ai.google.dev/gemini-api/docs/api-key).

A generation request sends your prompt, task instructions and generation settings to Google's [generateContent endpoint](https://ai.google.dev/api/generate-content). The connector never uploads project files, media, timeline contents or YouTube credentials. Avoid sensitive information in prompts and review [Google’s data terms](https://ai.google.dev/gemini-api/terms). A prompt and generated content can become part of your saved project.

Requests do not follow redirects or retry automatically. Stopping a local operation cannot reverse a request already received by Google. Check usage before repeating a timed-out request.

| Problem | What to check |
| --- | --- |
| Invalid key, HTTP 401 or 403 | Verify the key, project permissions and API restrictions. A new key may take a minute to activate. |
| HTTP 400 or 404 | Verify the model ID and whether it supports the requested output. Try **Check models**. |
| HTTP 429 | Review the project’s rate limits, quota and billing. |
| Missing image or incomplete listing | Check that the image model supports Nano Banana output and that the text model accepts structured output. Review any content warning. |

## Offline verification

Run `QT_QPA_PLATFORM=offscreen python3 -m unittest test_gemini -v` from the Embercut directory. Tests use simulated responses for text, metadata, model discovery, image decoding, connection settings and failure handling. They make no live requests.
