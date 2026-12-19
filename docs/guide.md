# Embercut editing guide

[Back to the README](../README.md) · [Example projects](../WinterHearth/README.md) · [Sound catalog](../library/README.md) · [Keyboard shortcuts](#keyboard-shortcuts)

Start with **Project menu → Open firelight example** for a 12-second exercise. The project menu is the three-line button next to the Embercut logo. Use **Ctrl+Shift+S** to keep an editable copy before trying a longer render.

## Preview before choosing

Open **Props** or **Layers → Preview props**. Hover over a prop or move with the arrow keys to watch a silent loop. Pause or replay as needed. For a candle or fireplace, switch **Firelight simulation** on and off to compare. It starts on for new lights in this browser. **Add prop** places the choice in Layers. **Apply layers** keeps your edits.

Choose **Flight & timing** for a sky prop. For the other layers, open **Animation sequence**. Hover over a state or motion in its menu to watch one cycle. Press **Esc** to dismiss the menu without selecting the candidate. **Full sequence** plays every step at the configured layer speed. Choose **Set animation** to keep the sequence or **Cancel** to discard it. The layer canvas also previews choices while you browse the prop, wood and smoke menus.

## Light a scene and direct the wind

Try **Project menu → Open firelight example**, then press **Space**. Watch the wind change direction and the candle go out at seven seconds. Select the candle or fireplace and open **Firelight & wind** in the Inspector or Layers. Existing projects retain their original animations until you apply simulation settings.

1. Hover over **Quiet**, **Natural**, **Lively** or **Smoky**. Click to keep a preset. The silent preview shows the complete scene. Use **Close-up** to inspect the flame and **Original** to compare the saved look. **New variation** picks a different repeatable pattern.
2. Adjust **Room light**, **Light reach** and **Cast shadows**. Change **Density** for the amount of smoke, **Linger** for its lifetime from 0.5 to 12 source seconds, and **Turbulence** for curling. At normal speed a second of source time is one timeline second. A candle's **Snuff at** field uses timeline seconds. **At playhead** sets the cue at the current position. Leave time inside the clip for the trail to disperse.
3. **Scene wind** controls every simulated fire. Drag strength left or right, then adjust gusts and their interval. Choose **Add key**, click another time on the graph, and change strength to create a second key. Drag points to retime them. The first and last values hold outside the curve. Use the checkbox under the presets to enable simulation on other visible candles and fireplaces in one edit.
4. Choose **Apply firelight**. If you started in Layers, finish with **Apply layers**. Wind and fire settings are stored in the project and follow undo and redo. Turn off **Simulate this candle** or **Simulate this fireplace** to restore the original animations and smoke choices.

![Candle controls, snuff cue and wind keyframes in the Firelight dialog](firelight.png)

Firelight uses the same native filter for playback, frame capture and export. A candle has a procedural flame. Fireplace motion uses wind deflection inside the existing firebox animation. The filmed iron grate keeps its recorded flame motion. Particle trails follow past wind and fuel, and a cooling burn gradually loses light. Illumination affects the source and layers below it. Soft shadows use the silhouettes of separate props projected onto a local surface. This is a 2D compositor, so objects painted into a background have no independent depth or shadow geometry.

On Linux, simulation requires FFmpeg with the frei0r filter and a C++17 compiler for the first build. Run `python3 firelight.py` to prebuild. Embercut caches the native filter under the user's XDG cache directory and rebuilds it when its sources change. On a slower machine, allow time for the first preview to start. The original animation mode does not use this filter.

## Program a fireplace

1. In **Layers** (Ctrl+L), select the fireplace on the canvas or in the layer stack. Pick the Yule, Gothic or granite surround. You can change the surround later without losing its burn settings.
2. Open **Burn schedule**. Choose birch, pine or oak first. Switching wood redistributes the existing total time. Choose a preset from 30 minutes to 12 hours, enter hours, minutes and seconds, or select **Fit clip**. Edit any individual phase to change the total.
3. Select a phase in the chart or choose **Preview in 30 s** to see the whole progression silently. The preview compresses the fuel schedule and leaves the flames moving at their regular speed. Changes stop the preview. Set flame level from 10% to 150%. Original mode offers five smoke motions and a density control. Simulated fires use the particle settings in **Firelight & wind**.
4. Choose **Keep glowing embers** or **Cool to black**. The last state holds if the clip outlasts the fire. **Match fire sound to the burn** raises and lowers a library fire recording that starts with this hearth. Wind and music keep their own levels.
5. Leave **Extend the clip and timeline** on for a long fire. It extends the ending picture, ambient beds and props that reach the end of the project. Shorter titles keep their timing. Choose **Apply schedule**, then **Apply layers**. Right-click the fireplace on T1 and use **Jump to fire stage** to review a phase in the complete scene with sound.
6. Use **Export → Timeline only** for a single continuous burn. A full 12-hour render processes over a million frames at 24 fps. Allow plenty of time and tens of gigabytes on the export drive. Choosing a longer **Repeat to** duration starts the entire edit over, including ignition.

![The five stages of the 12-hour oak fire](fire.png)

[View the compressed burn preview](live.png) · [Inspect the overnight timeline](overnight.png)

The [overnight example](../WinterHearth/Winter-Chamber-12h.ember) reaches full flame at 01:19:30, begins to collapse at 06:00:00, reaches coals at 07:33:00 and starts cooling at 10:48:00. It ends with warm embers. This is an editable 12-hour timeline. The [24-second demo](https://github.com/hipstereclipse/EmberCut/releases/download/media-v1/Fire-Progression.mp4) uses birch.

Each species has 1,145 simulated fuel poses. Grain, surface cracks, ash, thickness and the placement of individual pieces affect how the wood chars, breaks apart and settles. The renderer times these poses once across the burn. Firelight, flames, smoke, room motion, animal actions and recordings use shorter repeating sources. For a steady fire, turn **Use burn schedule** off and select a wood loop, glowing coals, an empty grate or the [filmed iron grate](../library/props/credits.md).

## Browse the scene collection

Choose **Generate → Browse 36 scenes**. The gallery previews a moving shot. Filter by collection, select **Glacier chalet**, and change the window view. Try a different wood or a holiday decoration, then choose **New variation** to change the timing of the motion. Check **Replace timeline** before adding a scene. Leave it off to keep your existing edit.

![Glacier chalet and its window, firewood, décor and snow controls in the scene browser](scenes.png)

Use **Add scene**, then select the room on **V1** for **Window & holiday décor** or select the firebox on **T1** to edit the fire. A fireplace scene pairs the picture with a full fire recording. For a shorter visual loop, try **Firefly meadow** or **Midnight fjord**. Select the new V1 clip and use **Motion & weather** to change the loop.

## Build and animate a room

Choose **Build editable winter room** or **Build alpine cabin** in the project menu. In **Layers**, select an object directly or choose a prop in the palette. Drag to move, drag a corner to resize, and use the top handle to rotate. Reorder, hide or duplicate items in the stack. Add an image or a multiline title with an adjustable font, color, shadow, outline and background. Double-click a T1 clip to return to its controls.

![Positioning a fireplace in the winter chamber](layers.png)

- **Window & weather** changes the exterior in either room. Keep its original view, choose Arctic lights, Forest at dawn, Moonlit Alps or Coastal sunset, or supply a local PNG or JPEG. Choose clear, snow, rain, fog, blizzard or storm. Adjust intensity from 0 to 100. The editor creates a 16-second room clip when you apply it.
- **Animation sequence** assigns up to 12 actions to one prop, image or title. Set the state, motion, strength and number of six-second cycles for each action. Layer speed ranges from 0.5× to 2×. Sequences repeat until their clip ends. Split a clip to change actions at a specific time.
- The [cat](cat.png) can sleep, twitch an ear, flick its tail or nestle. Plants, linen and velvet have gentle and gust states. Candles can flicker or hold still. Other layers can sway, lift, drift, rise and settle or pulse in brightness. Scheduled fireplaces use the separate one-way control above. Press **Space** on the main timeline to review motion and audio together.

See the artwork prompts for the [rooms and props](../library/props/PROMPTS.md) and [outside views](../library/views/PROMPTS.md). Objects painted into a background remain part of the image. Use separate layers for objects you plan to move or animate.

![Window and weather controls for the alpine cabin](weather.png)

## Time a flyby

Choose **Project menu → Open night sky example**. The 16-second scene combines a mountain lake, a passing craft, a meteor shower and a paper lantern. Scrub to 7.5 seconds to see the craft and lantern together. Select a sky prop on T1, then open **Flight & timing**.

![Flight path and timing controls over Starlit Rockies](flight.png)

To add a flight to your own shot, choose **Props → Sky props**, select an object and choose **Add prop**. Drag it to set the anchor for its flight. Set the layer duration to cover the time the prop can appear.

Open **Flight & timing** in Layers or the Inspector. A UFO can hover, fly past, or arrive, scan and dash away. A meteor can streak diagonally, plunge or skim the horizon. A lantern can rise, drift or sway. Pick a direction, change **Travel** to adjust distance, and tune the searchlight, fragments or glow. For lake shots, turn on **Reflect on water** and set **Shore** to the distance from the top of the frame to the far shore as a percentage of frame height. The reflection assumes open water below that line.

| Appearance | Timing |
| --- | --- |
| **Whole clip** | One continuous flight fills the layer. Hovering and swaying continue throughout. |
| **Once** | Enter a delay from the layer start or choose **At playhead**. Set **Visit length** and a fade for each end. For a two-second pass at 00:12 on a layer starting at 00:10, use a two-second delay and a two-second visit. |
| **Random visits** | Set a visit length and the minimum and maximum time **between** visits. After the delay, the first visit waits up to one maximum gap. **Shuffle visits** generates a new schedule. |

Click a visit on the strip to preview it or turn on **Include gaps** to play the layer in real time. Choose **Apply flight** and, if editing in Layers, **Apply layers**. On T1, the pale bars mark visits. Right-click the clip for **Jump to next visit**. A cut keeps the original timing on both sides. The preview, saved project and export share the same random sequence. Exporting with **Repeat to** repeats the whole edit, including the same visits.

Sky props use the same local C++17 and FFmpeg frei0r setup as Firelight. Their palette images are thumbnails. Embercut renders the hull, lighting, particle trails and paper directly into each frame. Place foreground layers above them to hide parts of a flight behind scenery.

The flight preview is silent. Return to the main timeline to line up **Low Flyby** on A4 with the craft’s exit.

## Make a video

1. Choose **New project** in the menu, or edit the castle example. Click the project name to change its title, output shape, frame rate, description and tags. Use **Ctrl+Shift+S** to save a new .ember project.
2. **Generate** includes the [scene collection](#browse-the-scene-collection), four additional photographic landscape animations and a seeded **Illustrated** mode. The landscape clips run for 16 seconds at 1080p. **Replace timeline** clears the current edit when the new scene is ready. Leave it off to append a scene.
3. Use **Media → Import media** or **Ctrl+I** for footage, stills and audio. Drag media onto the timeline to choose its position. The plus button appends a visual to V1. V2 appears above V1. Titles appear above both. Where two clips overlap in one lane, the later-added picture appears on top and audio clips mix.
4. Select a clip and change its timing, playback speed, zoom, exposure, color, fades or motion. A clip repeats when extended past its source. Drag the edges to trim or extend. Set **Source in** to choose where the source begins. **Loop to end** extends a clip to the current end of the edit.
5. Choose **Thumbnail** above the viewer. Pick a frame, scrub to a specific moment, or import a background. Drag the picture to reframe it after zooming. Try a title, subtitle, font, color, shading and placement. Choose **None** for a clean image. Export JPEG or PNG at 1280×720 or 1920×1080.
6. **Export** renders H.264 video and stereo AAC to an MP4. Use **Timeline only** for a scheduled fire. For a repeating ambience, make one cycle and select **Repeat to → 12 hours**. The encoder renders that edit once and repeats the compressed packets. **Publish** has a separate review step and defaults to private.

![Thumbnail studio showing a playhead frame and four alternatives](thumbnail.png)

## Layer sounds and arrange songs

After a full media install, use **Sounds** to search 182 assets by name, artist, collection or genre. The 62 music selections run for over 14 hours. Search “ballads” for six original instrumentals, “journeys” for 20 individual tracks lasting 5–31 minutes or “soundscapes” for new ambience and effects. Choose **Music → Longest** to browse by duration. Click the colored icon to audition, then click again to stop. Use the star to save favorites. The [sound guide](../library/README.md) lists the sources, artists and [terms for each collection](../library/LICENSE.txt).

- **+** on an ambient loop fills the remaining picture from the playhead. Short **Effects** retain their original length. Drag any sound to a specific position on A1–A5 instead. The mixer names are suggestions for organizing a project. All five lanes accept audio.
- Select a sound to adjust **Inspector → Clip volume**. Use **Mixer → Clips** to adjust or mute any placement, including clips that overlap on one lane. Right-click an overlap to select a covered clip. Use **Mixer → Lanes** for whole lanes.
- Select a built-in fire on an audio lane and choose **Inspector → Fire sound** to switch between ten recordings without moving the clip. Try **Quiet Hearth** for a softer fire or **Close to the Fire** for detailed wood crackles. New winter chambers use Quiet Hearth and alpine cabins use Cabin Embers. Existing projects keep their original sound.
- Click **EQ** beside the clip volume for seven frequency bands from 80 Hz to 14 kHz. Try **Warm hearth** and compare **Solo clip** with **Full mix**. **Preamp** adjusts the level before EQ. Toggle **Bypass EQ** to hear the original. Double-click a fader to zero that band. **Save preset** stores the curve for another clip. Choose **Apply EQ** to keep your edits.
- Open **Arrange music**. Use **+** to queue tracks, drag them into order, double-click to audition, select a row and use the bin to remove it, or choose Shuffle. Set **Song volume** and **EQ** for the selected entry, even when the same song appears twice. Imported audio appears alongside the music catalog.
- Set a crossfade and choose the destination lane. The same overlap connects the last song back to the first. Set zero seconds for a hard join. Enable **Extend picture to include every song** for long playlists. **End on a complete music cycle** rounds up to a full repeat. If the picture ends mid-song, a new partial queue gets a short edge fade.
- Choose **Apply to timeline**. Select the resulting clip and **Edit music queue** to change it later. The editor keeps the ordered song list and renders a local mix. The queue clip has its own level after the individual song volumes are applied. The volume below the viewer affects listening only.

![A fire, wind and a musical bed on independent lanes](mixer.png)

[Inspect a four-song queue](playlist.png) · [See the Warm hearth EQ curve](equalizer.png)

## Optional AI tools

**Generate → Prompt builder** works offline. Pick a setting, style and mood, add a story detail, or click **Surprise me**. Copy the result or save the idea in the project. Edit the finished prompt directly after choosing the controls.

In the [Generate window](creator.png), choose **Gemini** for prompt refinement, listing drafts and Nano Banana artwork. See the [Gemini connection guide](../GEMINI.md) for model selection, session keys and the optional model check. Gemini and OpenAI use separate connections. Image services return stills. Add props, weather, motion or titles in the editor.

**OpenAI connection** accepts a session key and editable text and image model names. The connection button stores the key in memory. It makes no request until you choose and confirm an AI action. **Refine with AI** expands the prompt. **AI listing** drafts the title, description and tags for review. **Generate AI artwork & animate** requests a still image, then applies local camera motion and effects on the timeline. It does not synthesize a full text-to-video clip on the server. Model availability depends on the connected project. Approved requests may incur API charges. Local ambience generation and all editing work without a key. See the [Responses API quickstart](https://developers.openai.com/api/docs/quickstart) and [Image generation guide](https://developers.openai.com/api/docs/guides/image-generation).

## Connect YouTube

Use **Insights → Setup** for the Google Cloud links. Follow the [YouTube setup and publishing guide](../YOUTUBE.md) for Desktop OAuth, account permissions and upload options. Credentials stay in memory for the current session. You can also use **Publish → Save details** with a manual YouTube Studio upload. Add your exported thumbnail in YouTube Studio.

**My channel → Refresh** displays views, watch hours, average time watched, subscribers gained, a daily chart, top videos and search terms. Use the duration filter to examine the long uploads in your results. Select a search query and choose **Compare query** to bring it into Topic finder.

**Topic finder** compares up to five phrases. It uses two equal time windows and retrieves up to 50 relevant public search results per phrase per window, then checks runtimes, visibility and live status. The default duration accepts 11h 30m through 12h 03m. The region controls video availability. Public views are worldwide. Views per day is lifetime views divided by age in days, with a one-day minimum. Change compares arithmetic averages for two different groups of uploads. It needs at least three matches in each group and a positive previous average. Select a row to inspect its matching videos. **Create from topic** starts a new editable prompt.

These samples can suggest ideas. They cannot show total search demand, changes in a particular video's view velocity, or future revenue. The topic suggestions themselves are local examples. The latest results stay in memory for the connected session. The [public search reference](https://developers.google.com/youtube/data/reference/rest/v3/search/list) and [channel reports](https://developers.google.com/youtube/analytics/channel_reports) explain the data sources. YouTube evaluates repetitive and mass-produced material under its [channel monetization policies](https://support.google.com/youtube/answer/1311392). A royalty-free soundtrack alone does not establish eligibility.

## Keyboard shortcuts

| Action | Shortcut |
| --- | --- |
| Play or pause | Space |
| Step one frame | Left / Right |
| Start or last frame | Home / End |
| Toggle side panels | F |
| Add or remove a marker | M |
| Split selected clip at playhead | Ctrl+K |
| Duplicate or remove | Ctrl+D / Delete |
| Scene layers | Ctrl+L |
| Add an image | Ctrl+Shift+I |
| Add a title | Ctrl+T |
| Undo or redo | Ctrl+Z / Ctrl+Shift+Z |
| New, open, save | Ctrl+N / Ctrl+O / Ctrl+S |
| Save a copy | Ctrl+Shift+S |
| Import media | Ctrl+I |
| Generate | Ctrl+G |
| Arrange music | Ctrl+Shift+M |
| Thumbnail | Ctrl+Shift+T |
| Export | Ctrl+E |
