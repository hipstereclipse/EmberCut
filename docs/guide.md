# Embercut editing guide

[Back to the README](../README.md) · [Example projects](../WinterHearth/README.md) · [Sound catalog](../library/README.md) · [Keyboard shortcuts](#keyboard-shortcuts)

Choose **Build 3D room** on the start screen to design a room, furnish it, render camera shots and edit them on the timeline. See the [3D room builder guide](../ROOMS.md).

For animated models, choose **Furnish → Animals & plants**. Place any of 24 animals and nine seasonal trees and plants inside or beyond a wall. **Inspect in 3D** lets you orbit and zoom in. Try the four editable **Pets & wildlife** starter rooms or **Start blank**.

Open **Tools → Plugins → Manage plugins** in the editor to install local Python commands. Try **Add example** to mark picture cuts in one undo step. See the [plugin API guide](../PLUGINS.md) for a working plugin, project events and trust settings.

## Studio tools

Open **Project → Examples → Beyond the glass** to explore a window flyby, a mountain mask, and two animal paths. See the [Studio guide](../STUDIO.md) for foreground masks, keyframes, linked editing, recovery, loop analysis and queued exports.

## Find tools and move around

Press **Ctrl+P** or click **Commands**. Search by task or shortcut, use **↑** and **↓** to select, then press **Enter**. For example, search for `grade` to open Color studio, `soundtrack` to arrange music or `hours` to extend a selected video clip. Press **F1** for shortcuts available in this view.

- **Gallery** · Search with **Ctrl+F**, press **↓** and browse with the arrow keys. Press **S** to favorite a scene, **Space** to preview a scene with a sliders icon, or **Enter** to use it. Use the sort and grid buttons to change the order and thumbnail size. **Add scene** returns to your last browsing position and shows where the new picture will start.
- **Projects** · Click a recent file in the sidebar or drop a single `.ember` file into the window to open it. Drop footage separately to import it.
- **Viewer** · **Ctrl+1** toggles the Library and **Ctrl+2** toggles the Inspector. Press **F** to enlarge the preview. Click or drag along the strip below it to seek, then press **F** or **Esc** to return. **Tools → Workspaces → Reset workspace layout** restores both panels and the timeline.
- **Timeline** · Press **Z** to frame the selected clip or **Backslash** to fit the full edit. The ruler shows time under the pointer. Dragging shows the edge time and clip length. Hold **Alt** to bypass snapping for that drag.
- **Inspector and mixer** · Click a section heading to fold it. Use the percentage fields for exact adjustments. In **Mixer → Clips**, search by clip name or track and page through long mixes.
- **Sound** · Press **↓** from the search field, **Space** to audition, **Enter** to add and **Esc** to return to search. In the music queue, use **Shift+↑** or **Shift+↓** to reorder and **Delete** to remove a song.
- **Export** · Check frame size, frame rate and duration before choosing a destination. A shorter duration trims the output. A longer duration repeats the timeline. Neither changes the edit.

## Start a scene

1. Choose **Project → New project** or press **Ctrl+N**. Click a thumbnail to start editing. Search by name, filter by **Fireplaces** or **Views**, or click a star to keep a scene in **Favorites**. Press **Enter** in search to open the first match. You can also drop in a photo or video, choose **Start blank**, or use **Ctrl+I** to import several files.
2. Click a placed object in the viewer. The scene list, timeline and Inspector select it together. Open **Layers** to move or resize it. Use the **Scene** list to select covered objects, backgrounds or sounds.
3. Use **Props**, **Text** or **Image** above the timeline. Search for a prop and click to insert it. **Play scene** previews motion silently while you edit. Choose **Apply layers**, then press **Space** to hear the mix. Under **Sounds**, use **+** to add a recording.
4. Use **Add scene** above the timeline to place another scene after the picture. Press **Esc** to return without adding one. **Ctrl+Z** undoes an addition. Click the project name for format and frame rate, **Ctrl+S** to save and **Ctrl+E** to export. Exports render in the background, so you can keep editing or start new scenes. Progress appears next to **Export**. Click it to cancel, retry, show the folder or publish. Each export keeps the project as it was when you queued it.

Click the glass to preview a different view. Click the shelf for **Mantel**, the log bed for **Logs**, or the flames for **Fire settings** and **Fire sound**. Try a new surround, adjust intensity, flicker, sparks or smoke, and use **Listen** to audition a recording. Adjust the recording volume or mute it independently of the fire.

Drag the flames or logs in the main preview to move the fire while the mantel stays put. Press **Esc** during a drag to cancel. For finer adjustments, click the flames and choose **Fire position & edges…**. Use **Close-up** to see a small opening.

- In **Move fire**, drag or use the arrow keys to nudge the fire. Adjust **Fire size** to fit the log bed.
- In **Edit edges**, drag the corners to trace the opening. Click an edge to add a point, right-click a point to remove it, or drag inside to move the whole outline. **Edge softness** blends the flames, sparks, smoke and light into the surroundings.
- The outline stays put as you move the fire. **Fit to fire** draws a fresh outline around it. **Reset edges** removes the outline. **Reset position** restores the original location and size. Choose **Apply placement** to return to the fireplace preview.

The standalone **Yule hearth**, **Gothic hearth** and **Granite lodge** have flames built into their artwork. If you adjust placement or edges with **Original fire** selected, Embercut uses the filmed iron grate. You can also choose a wood from **Logs**.

**Play preview** plays the room with the selected fire recording. **Reset** restores the starting fireplace. **Cancel** discards your choices. Choose **Apply changes** to keep everything in one undo step. In **Layers**, finish with **Apply layers** as well. Press **Ctrl+S** to save the project.

Changing wood keeps the burn schedule. In a fire sequence it changes only the current step. Adjusting the flames leaves the selected wood in place. The recording remains on its own audio track. Use **Décor** for garlands. **Flame color** is available for simulated fires. A filmed fire keeps its recorded color.

**My backgrounds** on the start screen and under **Add scene** shows artwork saved on this computer by OpenAI and Gemini. Choose an image to reuse it or click a star to add it to **Favorites**. You can also choose it as a window view. Keep the original file in Embercut’s local data folder so it stays available.

Choose **Weather** above the viewer to edit a room’s sky. In a photographic room, choose a replacement **Outside** view or your own photo. Drag the preview to move it behind the windows and scroll to zoom. Use **View zoom**, **X** and **Y** for precise adjustments. The first drag can zoom in to keep the glass filled. **Reset view** restores framing and keeps your weather and aurora. The original view is part of the room photo. In a [3D room](../ROOMS.md#animate-the-view-outside), **Sky & weather** can reframe any view, including the original, for each camera.

For the winter chamber or cabin, choose **Apply in background**. Keep editing while the bottom bar shows progress. **Cancel** keeps the original view. Wait for the new picture and save again to include it. Moving or replacing the room can invalidate the pending change. Inside **Layers**, the weather edit stays in that dialog until you apply the layers.

![Embercut editing the medieval Christmas scene](editor.png)

## Browse the scene collection

The 167 starters include the 85 layered arrangements and all 82 original choices (76 generated scenes, two classic rooms and four animated views). Click **Add scene** to add one at the end of the picture. When a preview offers **Replace timeline**, leave it unchecked to append. Replacing removes current clips and markers.

Choose **Layered** for 85 arrangements in 11 collections. The sliders icon previews the whole arrangement. Every selection opens a fresh copy. You can change the weather, move or remove placed objects and adjust the sounds separately. For example, search for **Snowbound with a book**. **Start blank** opens an empty timeline.

Choose **All collections → New starters** to see the 29 newest arrangements together. You can also select any of the four collections by name.

- **In motion** has eight scenes. In **Crossing the clearing**, watch the doe pass behind the tree and return in front. In **Signal over Santa Fe**, listen for the hum moving across the window.
- **Slow burns** has five fireplaces. Try **Cedar at sundown** to watch the wood catch, collapse and cool. Extend the scene to stretch the burn with the recording.
- **Changing light** has six camera moves. In **First light on the dunes**, the camera moves in as the light rises. Scrub to the midpoint, then to the end to see the framing and light return to their starting values.
- **Estate escapes** pairs five kitchens with five baths. Edit the steam duration in **Persimmon season** or try a new water tint and bubble pattern in **Bellagio mineral springs**.

Search for **timed prop cues**, **burn schedule** or **rug** to find editable examples across collections. In **Build 3D room**, choose [**Designer lounges**](../ROOMS.md) for seven furnished rooms with four cameras each.

Open **All collections → Wide rooms** for 12 spacious interiors. Search for **angled** to find fireplaces seen from the side. Use the same mantel choices from either direction, including after you mirror the room. **Room mantel** returns to the original masonry.

## Kitchens and bathrooms

Search for **private estate** under **Add scene** to see all ten rooms. Filter by **Kitchens** or **Bathrooms**, or search for **Lake Como**, **Alps**, **Big Sur**, **Kyoto** or **Paris** to find a pair. Each bathroom has its own tub shape. Choose a different scene to switch between carved marble, hammered copper, travertine, a round hinoki bath and a clawfoot tub.

Select a bathroom clip and open **Tub, bubbles & weather** in the Inspector.

- Under **Tub & water**, adjust **Tub finish** to tint the front of the tub and keep its original grain and detail. **Water tint** changes the water separately.
- Set **Water ripples** and **Reflection**. The water reflects the current window view, weather and aurora. Separate layers such as text and props are drawn afterward.
- Choose **Effervescence**, **Foam** or **Spa jets** under **Bubble style**. Use **Bubbles** to set the amount. Try a little steam over moving water, or set each effect to zero to turn it off.
- Under **View & weather**, change the landscape, reframe it or mirror the room. Use **Apply changes** to keep your edits.

For a kitchen clip, open **Steam & weather**. For a movable mug, teacup or kettle, select the object in **Layers** or the Inspector and choose a steam animation.

**Steam** goes from 0 to 150%. **Steam duration** works the same way for baths and drinks. Leave it at **Continuous** (zero) or enter a time in seconds. For example, 60 seconds gives 45 seconds of full steam and a 15-second fade. The water, reflections, weather and bubbles continue. The timer follows the clip’s source time through trims, splits and speed changes. Extend the clip to see a longer fade.

## Grade the timeline

Press **Ctrl+Shift+C** or choose **Color** above the viewer. Choose a look, set **Amount**, then tune the light and color controls. Type exact values into the number fields. Double-click a slider to reset it. **Neutral** removes the grade.

- Use **Compare** or **C** and drag the divider. The left side shows the original image. The right side shows the grade. Scrub through other shots without moving the editor playhead.
- **Waveform** shows the brightness of the graded preview from left to right. **RGB parade** separates red, green and blue. Both sample the 8-bit viewer image, so use them as editing guides.
- **My looks** stores a named look on this computer. **Export LUT** saves a 33-point RGB `.cube` for other editors. Both work before you apply the grade.
- **Apply grade** finishes the entire timeline, including titles, transitions and other layers, in one undo step. The grade stays editable in the `.ember` file and carries into playback, thumbnails and export. **Cancel** leaves the timeline unchanged.

## Navigate a long edit

Click the timecode or press **Ctrl+J** to search by clip name, track or marker. Type **00:01:15:08** for a timecode, **90s** for an absolute time or **+12f** to advance twelve frames. Use the arrow keys to choose a result and press **Enter** to jump.

Add a marker with **M**. Click one on the ruler or press **Shift+Left** or **Shift+Right** to jump between them. **Ctrl+wheel** zooms at the pointer. Scroll to pan, use **Backslash** to fit the whole edit and press **Esc** to cancel a clip drag.

Open a recent file from the start screen or **Project → Open recent**. The ten most recent paths stay on this computer. **Clear recent list** keeps the files on disk.

## Choose a photographic scene

Open **Add scene** and search for **Glacier chalet**. Click the picture to use it immediately. For a silent preview first, click the sliders icon beside its name. Try **New variation** or filter by fireplace position. Choose **Add scene** and press **Space** to play the timeline with sound.

![Glacier chalet and its window, firewood, décor and snow controls in the scene browser](scenes.png)

Try **Project → Examples → Scene sampler** for twelve editable shots. [Watch the 48-second sampler](https://github.com/hipstereclipse/EmberCut/releases/download/scenes-and-firelight/Embercut-by-Firelight.mp4) · [Open its editable project](../WinterHearth/Embercut-by-Firelight.ember)

![Astronomer's tower above the twelve-shot timeline in the scene sampler](sampler.png)

- **Frame the fire.** The 46 fireplace rooms have separate fire layers fitted to the stonework. Filter by left, center, right or angled fireplaces. **Mirror room** also moves the linked fire and garland. Choose a 16∶9 project and leave the camera fixed on V1 to keep separate T1 layers aligned. Mirror before splitting the room into several clips.
- **Change the fire.** Choose oak, birch, pine, hickory, cherry, cedar, glowing embers, the filmed iron grate or an unlit hearth. An unlit preset starts with its A1 recording muted. Select the firebox insert on T1 for **Firelight & wind** or **Burn schedule**. Use **Layers** to edit the wood and smoke. Each new fireplace room starts with a stereo fire recording whose length is a whole number of 16-second weather loops and six-second fire cycles.
- **Dress the room.** Choose Christmas, Thanksgiving, Halloween, Easter, New Year's Eve or Valentine's Day under **Holiday**. The garland is an editable T1 image. Changing holidays keeps its placement. **No extra décor** removes that layer. Objects already in the room photograph stay in place, including the tree and stockings in Christmas hearth.
- **Choose the view.** The ten kitchens and bathrooms, all 46 fireplace rooms and Christmas Eve have replaceable views. The windows in each room share one continuous landscape. Keep the original, choose one of 18 animated exteriors, four classic stills or six still views of mosques and Arab landscapes, or use the folder button to select a local JPEG or PNG. Keep custom files at their saved paths. Snow, rain, fog, blizzards and storms stay behind the glass. For believable results, match the outside light to the room. Changing the view preserves the indoor exposure and reflections.
- **Add northern lights.** Try **Starlit Rockies** under **Outside**, choose an **Aurora** such as **Emerald**, **Emerald & rose** or **Polar spectrum**, then adjust **Brightness**. To build your own, edit the swatches under the menu. **Foreground** colors run left to right along the bright front curtain and **Background** colors along the dimmer curtain behind it, up to four each. **Crown** tints the high rays. Click a swatch to recolor it, drag it to rearrange or move it to the other curtain, and right-click to duplicate or remove it. **Flow** carries the colors along the curtains once (**Drift**) or twice (**Flow**) per loop. Any edit switches the menu to **Custom**. **New variation** changes how the curtains move. They loop every 16 seconds and work with any weather, including Clear. Dark views with open sky show the most detail. **Off** leaves any lights already in the landscape intact.
- **Layer the weather.** Under **Weather**, choose **Add weather** to stack up to four kinds, such as rain outside with fog drifting through the room. Besides snow, rain, fog, blizzard and storm you can choose **Drizzle**, **Sleet**, **Hail**, **Dust motes**, **Fireflies**, **Falling leaves** and **Petals**. Each layer has its own intensity, depth and wind. **Outside** keeps it behind the glass. **In the room** fills the picture but passes behind any furniture you trace in **Foreground & depth**, like an outside layer or a rug behind a sofa. **In front** passes over everything in the picture with larger, faster flakes, and a storm's lightning lights the whole room. Open landscapes offer **Background** and **Foreground**. Drag the wind slider left or right to blow a layer sideways. The first layer is the one that **Opening light** and **Closing light** cues fade.
- **Animate the outdoors.** Try tree sway in Carpathian dawn and Golden larches, shooting stars at Milky Way arch, ripples at Lake Como or the rotating light at Hebrides lighthouse. The Christmas lights offer Twinkle, Waves and Chase. Adjust motion and weather independently. Select V1 and use **Motion & weather** or **Window, weather & décor** to revise an existing shot.

[Watch the five-room aurora preview](https://github.com/hipstereclipse/EmberCut/releases/download/scenes-and-firelight/Aurora-Through-the-Glass.mp4) · [Open the editable project](../WinterHearth/Aurora-Through-the-Glass.ember)

The original [scene artwork and generation prompts](../scenes/PROMPTS.md) describe AI-generated stills. The local renderer adds motion in the preview and export. On Linux, the first animated preview requires a C++17 compiler and FFmpeg with frei0r. The renderer caches its build. Windows setup includes the compiled renderer. Run `python3 scenes/make_posters.py` to regenerate the scene thumbnails or `python3 scenes/make_posters.py --rooms` for the 3D gallery. Append one or more scene or room keys to rebuild just those previews.

## Extend a scene to hours

Right-click a video clip on **V1** or **V2** and choose **Extend to X hours…**. Pick a preset or enter the new total in decimal hours. For example, enter **1.5** for a 90-minute scene. Review the resulting scene and timeline lengths, then choose **Extend scene**. The 12-hour timeline limit includes the other clips. **Use remaining time** fills the available space.

Embercut loops the source at its current speed. Matching layers, ambient beds and music queues continue with the picture. Scheduled fire stages and wind keys follow the longer scene. Random visits keep their cadence, while a single flyby or short title keeps its original length. An ending title follows the cut. Later clips and markers move together. **Ctrl+Z** reverses the whole edit. Choose **Export → Timeline only** for one continuous timeline.

## Transition between video clips

[Watch the 26-second preview](https://github.com/hipstereclipse/EmberCut/releases/download/scenes-and-firelight/Twelve-Transitions.mp4) · [Open all twelve transitions on an editable timeline](../WinterHearth/Twelve-Transitions.ember)

![Film burn preview across a cut between Starlit Rockies and Bavarian citadel](transitions.png)

Snap two clips edge to edge on the same video lane. Double-click their cut, or right-click either clip and choose **Transition to next…** or **Transition from previous…**. This works with imported video, stills and generated scenes. Leave a gap or overlap to keep the clips independent.

1. Try **Light dissolve** for subtle changes, **Film burn** for a warm sweep or **Whip pan** for fast motion. Set duration in frames or seconds, choose easing, and adjust direction when available. The preview loops silently. Press **Space** to pause and drag the strip to check individual frames.
2. Leave **Crossfade audio** on to blend clip sound and matching ambience. Preview the sound with **Space** on the main timeline. A separate music queue continues through the cut.
3. Choose **Apply transition** for one cut or check **Apply to all** for that lane. Double-click the crossed lines at a cut to change or remove the effect. Save the project to keep these choices.

Each transition straddles the cut without shortening the edit. Its duration ranges from two frames to the shorter of the two clips, up to ten seconds. The renderer uses available source frames beyond the trim. At a file boundary it holds the edge frame and tapers the audio when there is no extra recording to blend. Looping sources can continue moving throughout. The first preview builds the local filter using C++17, OpenMP and FFmpeg with frei0r.

## Place wildlife, plants and trees

Choose **Layered** and filter by **Wildlife & gardens** to try a finished example. In any project, open **Props** and search for `wildlife`, `plants` or `trees`. You can also choose **Preview props → Animals** or **Plants & trees** and audition actions before adding the subject.

- **Scene object** places a regular movable layer. **Outside** puts it behind the other objects. Built-in window frames and foreground furniture mask the outside layer. Imported images have no built-in window cutout. Use **Scene object** to place a subject over a photo or an empty background.
- Drag a subject or change **X** and **Y**. Pull a corner or change **Size** to resize it with its feet, roots or waterline anchored. **Flip** changes the facing direction. After moving, choose **Match light** to sample the local picture again. Use **Light** and **Opacity** to fine-tune the result. **Reset to preset position** returns a misplaced outside subject to the glass.
- Try a sleeping retriever, red fox, cottontail, red squirrel, doe, robin, owl or mallard. Each has three movements and a still pose. Select **Loop** or **Animation** and choose **Use natural sequence** to mix quiet and active periods. Edit the order, cycles and speed or keep a single action. The original cat retains its four animations.
- Choose **Season** for a maple, cherry, birch, willow, spruce, lemon, fern, bonsai or lavender. Try **Seasonal drift** on a tree for falling petals, leaves or snow. Use different seasons or motions on neighboring plants.
- **Play scene** previews the result. The first playback or export of each motion builds a transparent six-second loop in the local cache. **Apply layers** commits the editable stack. Save the project with **Ctrl+S**. The [3D room guide](../ROOMS.md#place-3d-animals-and-plants) describes how to place the same new animals and seasonal plants in a 3D view.

The wildlife uses original [AI-assisted cutouts](../wildlife/PROMPTS.txt) with animated joints and contact shadows. The plants use procedural branches and foliage.

## Place and animate catalog objects

Choose **Props** above the timeline, or press **Ctrl+L** and open **Objects**. The shelf adds 520 original designs and variations, rendered from 3D models as transparent layers. You can move, scale and rotate them in the picture. Their camera angle is fixed.

1. Choose a room and a function, or search for a name, material or animation. **Filters** combines color, material and animation. Sort by name, size, recent use, room, function, color or material. Star a favorite on its card and use the star in the toolbar to see saved items.
2. Drag a card onto the picture to preview its size and place it. Clicking a card adds it at its preset position. The layer starts at the playhead. The triangle on a card previews motion before you add it. With a card focused, press **Space** to preview, **F** to favorite or **Enter** to add.
3. Each object starts at the light of the picture behind it. After moving it, choose **Match light** to sample again, then fine-tune with **Light** and **Shadow**. Use **Loop** or **Animation sequence** for a repeating program. **Schedule cues** adds timed changes. Choose **Apply layers** to keep your edits.
4. To trigger one action, place the playhead inside the object's T1 clip, right-click the clip and choose **Trigger at playhead**. To set a precise start and duration, use **Schedule cues**. An amber bar marks each cue. Double-click it to edit, or use **Jump to next cue**.

Each object has at least three actions and a still pose. A cue overrides the repeating state while leaving any extra movement in place. The most recently started active cue wins. Earlier cues and the underlying loop resume at their current time. One cycle is six seconds at 1× speed. Changing layer speed retimes its cues. Moving, splitting and trimming preserve their positions relative to the original clip. Each object can store up to 256 cues.

For example, place an alarm clock on a shelf and set its loop to **Tick**. Put the playhead at four seconds, choose **Trigger at playhead → Time lapse**, then double-click its bar and set the duration to three seconds. The hands run fast from four to seven seconds. Select **Play scene** to check the result.

Every other prop works the same way: mantels, candles, curtains, plants, tabletop pieces, log baskets and the firebox insert also start at the local light and have **Light** and **Match light** in the Layers inspector, and a **Light** slider in the main Inspector. Highlights such as flames, brass and lit glass keep most of their brightness, so dimming a mantel to suit a dark room leaves its fire bright. Props saved before this setting existed are unchanged until you adjust them. Sky objects such as the UFO, meteor and lantern make their own light and have no Light control.

These objects use Embercut’s C++17 and FFmpeg frei0r renderer for preview and export. The artwork and thumbnails are bundled under `atelier/`. Blender is only used to create the original artwork.

## Preview before choosing

Open **Layers → Preview props**. Hover over a prop or move with the arrow keys to watch a silent loop. Pause or replay as needed. For a candle or fireplace, switch **Firelight simulation** on and off to compare. It starts on for new lights in this browser. **Add prop** places the choice in Layers. **Apply layers** keeps your edits.

For sky props, open **Flight & timing**. For other layers, open **Animation sequence**. Hover over a state or motion in its menu to watch one cycle. Press **Esc** to dismiss the menu without selecting the candidate. **Full sequence** plays every step at the configured layer speed. Choose **Set animation** to keep the sequence or **Cancel** to discard it. The layer canvas also previews choices while you browse the prop, wood and smoke menus.

## Time a flyby

Try **Project → Examples → Night sky** and press **Space**. To add a flight to your own footage, move the playhead to the start of the scene and choose **Layers → Preview props → Sky props**. Select an object, choose **Add prop** and drag it into position. Its position anchors the flight path. Set the layer length to cover the part of the timeline where it can appear.

![Flight path and timing controls over Starlit Rockies](flight.png)

Open **Flight & timing** in Layers or the Inspector. A UFO can hover, fly past, or arrive, scan and dash away. A meteor can streak diagonally, plunge or skim the horizon. A lantern can rise, drift or sway. Pick a direction, change **Travel** to adjust distance, and tune the searchlight, fragments or glow. For lake shots, turn on **Reflect on water** and set **Shore** to the distance from the top of the frame to the far shore as a percentage of frame height. The reflection assumes open water below that line.

| Appearance | Timing |
| --- | --- |
| **Whole clip** | One continuous flight fills the layer. Hovering and swaying continue throughout. |
| **Once** | Enter a delay from the layer start or choose **At playhead**. Set **Visit length** and a fade for each end. For a two-second pass at 00:12 on a layer starting at 00:10, use a two-second delay and a two-second visit. |
| **Random visits** | Set a visit length and the minimum and maximum time **between** visits. After the delay, the first visit waits up to one maximum gap. **Shuffle visits** generates a new schedule. |

Click a visit on the strip to preview it or turn on **Include gaps** to play the layer in real time. Choose **Apply flight** and, if editing in Layers, **Apply layers**. On T1, the pale bars mark visits. Right-click the clip for **Jump to next visit**. A cut keeps the original timing on both sides. The preview, saved project and export share the same random sequence. Exporting with **Duration** repeats the whole edit, including the same visits.

Sky props use the same local C++17 and FFmpeg frei0r setup as Firelight. Their palette images are thumbnails. Embercut renders the hull, lighting, particle trails and paper directly into each frame. To hide part of a flight behind a ridge or a tree, draw a flight path and set its depth, as described below. You can also place foreground layers above the sky prop.

## Draw a motion or flight path

Any prop, image, title or sky prop can follow a path you draw. Select it and choose **Motion path** (**Draw flight path** for a UFO, meteor or lantern) in the Inspector, in Layers, from the T1 right-click menu, or with **Ctrl+Alt+M**. Start from **Fly across**, **Swoop**, **Arc over**, **Rise up**, **Arrive and land**, **Into the distance**, **Circle** or **Figure eight**, or drag the points into your own shape.

- Drag a point to move it. Double-click a segment to insert a point, or Shift-click to add one at the end. Put a point in the side margin to enter or leave the frame. **Size** at each point scales the object along the way, so a shrinking path reads as flying into the distance.
- **Smooth curve** passes through every point. Clear it for straight legs and sharp corners. **Speed** chooses **Steady**, or eases in, out or both.
- For other layers, set a **Delay** from the clip start, the **Travel time**, and **Hold**, **Fade away**, **Repeat** or **Return** at the end. **Face direction** mirrors the art when it turns back. **Follow the curve** also tilts it to climb and dive. **Mirror artwork** flips art that faces the wrong way.
- A sky prop flies the path once per visit, so **Once** and **Random visits** in **Flight & timing** repeat the same route. A UFO banks into turns and switches on its searchlight where it slows. A meteor's head leads along the curve. Motion, Direction and Travel are paused while a path is drawn.

**Foreground and background.** A layer in the foreground stays in front of the picture. Choose **Move outside** in the Inspector to put it in the background, behind the room and the window frames. Then draw masks around trees, hills or buildings in **Foreground & depth**. In the path editor, set **Depth** at any point to **Behind scenery** or **In front of scenery**. The choice holds until the next point, so a UFO can drop behind a ridge and come back in front of it. Blue dashes mark the stretches behind the scenery, and **Show scenery masks** tints the masks. The preview, Play scene and export share the same depth.

A path controls position and size, and rotation when it follows the curve. Keyframes still animate opacity, and rotation otherwise. Dragging the object moves the whole path. **Remove path** returns the layer to its keyframes or flight. A prop on a drawn path does not cast a firelight shadow. Candles and fireplaces stay in place.

## Light a scene and direct the wind

Try **Project → Examples → Firelight**, then press **Space**. Watch the wind change direction and the candle go out at seven seconds. Select the candle or fireplace and open **Firelight & wind** in the Inspector or Layers. Scene wind, room lighting and cast shadows take effect when you enable simulation.

1. Hover over **Quiet**, **Natural**, **Lively** or **Smoky**. Click to keep a preset. The silent preview shows the complete scene. Use **Close-up** to inspect the flame and **Original** to compare the saved look. **New variation** picks a different repeatable pattern.
2. Adjust **Room light**, **Light reach** and **Cast shadows**. Change **Density** for the amount of smoke, **Linger** for its lifetime from 0.5 to 12 source seconds, and **Turbulence** for curling. At normal speed a second of source time is one timeline second. A candle's **Snuff at** field uses timeline seconds. **At playhead** sets the cue at the current position. Leave time inside the clip for the trail to disperse.
3. **Scene wind** controls every simulated fire. Drag strength left or right, then adjust gusts and their interval. Choose **Add key**, click another time on the graph, and change strength to create a second key. Drag points to retime them. The first and last values hold outside the curve. Use the checkbox under the presets to enable simulation on other visible candles and fireplaces in one edit.
4. Choose **Apply firelight**. If you started in Layers, finish with **Apply layers**. Wind and fire settings are stored in the project and follow undo and redo. Turn off **Simulate this candle** to restore the original wick animation. Turn off **Simulate this fireplace** to return to the smoke preset and local firelight.

![Candle controls, snuff cue and wind keyframes in the Firelight dialog](firelight.png)

Firelight uses the same native filter for playback, frame capture and export. During playback, Embercut softens fine detail in large fireplace close-ups to keep the motion smooth. Click a frame on the timeline to inspect the bark and flame edges at the preview resolution. Exports retain full detail. A candle has a procedural flame. Wood fires respond to changing drafts as hot gases rise. Smoke curls and disperses above the wood, and sparks leave short trails. The filmed iron grate keeps its recorded flame motion. Particle trails follow past wind and fuel, and a cooling burn gradually loses light. Illumination affects the source and layers below it. Soft shadows use the silhouettes of separate props projected onto a local surface. This is a 2D compositor, so objects painted into a background have no independent depth or shadow geometry.

On Linux, the native fire renderer requires FFmpeg with the frei0r filter and a C++17 compiler with OpenMP for the first build. Run `python3 firelight.py` to prebuild. Embercut caches the native filter under the user's XDG cache directory and rebuilds it when its sources change. On a slower machine, allow time for the first preview to start. If the compiler or filter is unavailable, fireplaces with simulation disabled use the bundled animation clips.

## Bring painted candles and lights to life

Candles, sconces, torches, lanterns and string lights painted into a still picture now flicker on their own. You do not need to rebuild a scene. Open **Highland banquet hall** or **Captain's quarters** and press **Space** to see the sconces and oil lamps. The same applies to scene plates, imported photos and plain prop images such as the **Brass lantern**.

Embercut looks for clipped, compact highlights that cast a coloured pool of light. Steel, marble and sunlit-wall glints do not qualify. Each light is treated by kind:

- **Flames** flicker, stretch and lean from the wick. A shared draft reaches each one a moment apart and sometimes makes them gutter. Warm air shimmers above large flames, and the wall glow rises and falls with each flame.
- **Bulbs** shimmer softly, and some dim and recover. As a bulb dims, the colour of its glass shows through.
- **Lamp glow** breathes slowly. Use it for lanterns and shaded lamps.

The search picks one of those three. You can give any light one of these kinds instead:

- **Torch** flickers faster and deeper than a candle, crackles now and then, and leans hard in the draft. Use it for torches, braziers and campfires.
- **Slow pulse** rises and falls evenly every few seconds, like a beacon or a fading festive light.
- **Blink** switches off and on. Lights set to **Flicker in step** blink together.
- **Chase** sends a wave of brightness along a strand of lights, from left to right.
- **Sparkle** flares briefly now and then. Use it for glitter, jewels, crystal and stars.
- **Failing lamp** stays steady, then stutters and buzzes for a moment.

A small glint in brass or copper beside a flame flickers in step with that flame. Some lights are left still: lights the scene already animates, such as the Christmas scenes' tree lights and the city windows, and anything in window glass or the fireplace opening. Electric lamps in modern rooms such as **Manhattan sky lounge** are found but start still. Outdoor nature plates start with living lights off. Videos, candle and fireplace props, and catalog objects with their own animation are never changed.

To adjust a picture, select the clip or layer and choose **Living lights…** in the Inspector. Each ring on the moving preview marks a light. **Liveliness**, **Draft**, **Twinkle** and **Heat shimmer** apply to every light in the picture. **Intensity** sets Liveliness in one click: **Subtle**, **Natural**, **Lively** or **Dramatic**. Liveliness goes up to 300%.

The preview helps you see what changed:

- After each change, a note at the top of the picture names it, and the rings of the lights it affected pulse once. The note also tells you when a control affects none of the animated lights. For example, **Twinkle** only affects bulbs.
- **Close-up** magnifies the selected lights in a corner of the preview. If the selected lights are far apart, it shows the first one.
- The trace under the picture plots the brightness of the selected lights over the last six seconds. With nothing selected, it plots the first animated lights. It redraws as soon as you change a setting, so a faster **Speed** or a bigger **Amount** shows at once.
- **Changes** dims the picture and colours only what the animation changes. Warm marks pixels that get brighter, and blue marks pixels that get dimmer.
- **Original** shows the painted picture for comparison. Choose **Apply living lights** when you're done. Edits are saved with the clip and follow undo and redo. **Reset clip adjustments** in the Inspector returns to the automatic choice.

To select lights:

- Click a ring, or pick a light from the list.
- Shift-click or Ctrl-click to add or remove a light from the selection. Drag a box across the picture to select every light inside it.
- **All** (Ctrl+A) selects every light. **Same kind** adds lights of the same kind and about the same size. **Clear** (Esc) selects none.

The panel under the list then sets the whole selection at once: **Animate**, **Kind**, **Amount** (up to 300%), **Speed** and **Sway**. **Sway** sets how far flames and torches lean, stretch and ripple. When the selected lights differ, a checkbox shows a dash and **Kind** shows *Mixed*. A slider starts at their average and gives them all the same value when you move it.

Select two or more lights and turn on **Flicker in step** for a chandelier or a strand. The group then shares one rhythm and feels the draft together. A small number beside each ring names its group. Each light keeps its own **Speed** and **Sway**. **Restore** returns the selected lights to what the search chose. **Find again** does the same for every found light and keeps the lights you added.

To add lights the search missed, turn on **Add lights**:

- Each click adds a light. A drag from its centre sets its height.
- The new light takes its glow colour from the picture.
- If a light is selected, the new one copies its kind, motion and group. With nothing selected, Embercut guesses the kind from the picture.
- Press **Esc** to finish.

**Remove added** (Delete) removes the selected lights you added.

Living lights render through the same native frei0r filter for playback, stills and export, so a paused frame matches the exported one. On Linux, the filter is built on first use, like the firelight filter, and cached under the XDG cache directory. Windows setup includes the compiled filter.

## Choose a mantel and firewood

[Watch the 36-second comparison](https://github.com/hipstereclipse/EmberCut/releases/download/scenes-and-firelight/Mantels-and-Embers.mp4) or [open its editable timeline](../WinterHearth/Mantels-and-Embers.ember). Each room cuts to a close-up of the logs breaking apart. Jump to 00:30 for the glowing coals.

Open **Layers → Preview props → Mantels**. Select **Close-up** to inspect the grain, then pick a species under **Wood**. **Auto** follows the mantel. A specific wood stays selected as you compare designs.

| Mantel | Automatic pairing | Detail to look for |
| --- | --- | --- |
| Chestnut & brick | Shagbark hickory | Torn fibers and a knot in the split face |
| Calacatta marble | Black cherry | Fine growth rings and cracks in the cut ends |
| Walnut & tile | Red cedar | Shaggy bark around pale, angled splits |
| Verdigris iris | White birch | Bronze irises and glazed lilies |
| Gilded rococo | Black cherry | Carved scrolls and gilded shells |
| Dragon oak | Split oak | A pair of carved dragons |
| Deco sunburst | Shagbark hickory | Fluted brass and black marble |
| Delft blue | White birch | Blue and white painted tiles |
| Alhambra lace | Red cedar | A scalloped arch and patterned tiles |

To keep the room’s original masonry, choose **Room mantel** in the fireplace editor or **Firebox insert** in **Layers**. Choose **Logs** to switch wood during a scheduled burn.

Choose **Glowing embers** for a bed of coals or **Keep glowing embers** to hold the warmth after a scheduled burn. In **Firelight & wind**, enable simulation and adjust **Ember glow** from 0 to 200% without changing the flame height. Try a gentle draft and watch separate pockets brighten under the ash. When a log lands, nearby coals flare briefly and reflect off the ledge. **Cool to black** lets the glow die away.

The new wood textures and animated glow use the native renderer. If the renderer is unavailable and simulation is off, hickory, cherry and cedar fall back to the original oak, birch and pine animations. [View the artwork and prompts](../hearth/PROMPTS.md).

[Compare the mantels, grain and ember bed side by side](mantels-and-embers.jpg)

## Program a fireplace

Compare [oak at full blaze](https://github.com/hipstereclipse/EmberCut/releases/download/scenes-and-firelight/Oak-at-Full-Blaze.mp4) with [birch from first smoke](https://github.com/hipstereclipse/EmberCut/releases/download/scenes-and-firelight/Birch-from-First-Smoke.mp4). Both [oak](../WinterHearth/Oak-at-Full-Blaze.ember) and [birch](../WinterHearth/Birch-from-First-Smoke.ember) are editable projects.

Watch [Three wood fires](https://github.com/hipstereclipse/EmberCut/releases/download/scenes-and-firelight/Three-Wood-Fires.mp4) or open the [editable project](../WinterHearth/Three-Wood-Fires.ember) to compare blue over oak, green over birch and violet over pine. Each shot runs for 18 seconds.

1. In **Layers** (Ctrl+L), select the fireplace or firebox insert and open **Burn schedule**. Choose a wood first. Switching wood redistributes the current total. Try a preset, enter a total or choose **Fit clip**.
2. Edit the six **Duration** fields in hours, minutes, seconds and milliseconds. **Smolder** sets how long the wood warms before the first flames. **Flame rise** sets how long those flames take to reach full height. Adjust **Full blaze**, **Log collapse**, **Glowing coals** and **Cooling** independently. Choose **Keep glowing embers** or **Cool to black** for the finish.

   Set **Smolder** to zero for an immediate rise. **Start at full blaze** transfers both opening durations to the blaze, keeping later stages in place. Clear it to restore the opening. Older projects keep their original ignition timing.
3. Choose **Flame color** to match the glowing cracks, sparks and coals to the flames. Select **Smolder** or **Glowing coals** to compare colors at that stage. Lower **Color mix** to blend in natural amber. **Aurora** keeps shifting as the coals cool. For a steady fire, choose any of the six woods or **Glowing embers** in Layers and use the same **Flame color** menu.
4. Turn on **Match fire sound to the burn** to shape the roar and crackles of a library fire recording that starts with this hearth. If there is no matching recording, **Add Quiet Hearth and match the burn** adds an editable audio clip when you apply the schedule. **Log breaks** adjusts the stereo snaps, impacts and falling fragments independently. Set it to zero for the recording alone. The recording’s mute, volume, fades and EQ apply to both.

   Select a phase for a still or use **Preview in 30 s** to watch and hear the whole burn. The preview changes the stage lengths while the flames move at normal speed. Editing a setting stops playback.
5. Leave **Extend the clip and timeline** on for a long fire. It extends the ending picture, ambient beds and props that reach the end of the project. Shorter titles keep their timing. Choose **Apply schedule**, then **Apply layers**. Right-click the fireplace on T1 and use **Jump to fire stage** to review a phase in the complete scene with sound.
6. Use **Export → Timeline only** for a single continuous burn. A full 12-hour render processes over a million frames at 24 fps. Allow plenty of time and tens of gigabytes on the export drive. Choosing a longer **Duration** restarts the entire edit with the selected opening stage.

![Blue oak fire with six timed stages and controls for color and log sounds](fire-progression.png)

[View the compressed burn preview](live.png) · [Inspect the overnight timeline](overnight.png)

The [overnight example](../WinterHearth/Winter-Chamber-12h.ember) reaches full flame at 01:19:30, begins to collapse at 06:00:00, reaches coals at 07:33:00 and starts cooling at 10:48:00. It ends with warm embers. This is an editable 12-hour timeline. The [24-second demo](https://github.com/hipstereclipse/EmberCut/releases/download/media-v1/Fire-Progression.mp4) uses birch.

The native renderer uses a separate high-resolution texture for each of the six woods. As the bark chars, cracks brighten, the logs shift and break apart, and the exposed coals cool under ash. You can jump to any frame of a long burn without playing it from the start. For a steady fire, turn **Use burn schedule** off and select a wood species, glowing coals, an empty grate or the [filmed iron grate](../library/props/credits.md).

## Build and animate a room

Choose **Winter chamber** or **Alpine cabin** on the start screen or under **Add scene**. In **Layers**, select an object directly or pick one from the prop palette. Drag to move, drag a corner to resize, and use the top handle to rotate. Reorder, hide or duplicate items in the stack. Add an image or a multiline title with an adjustable font, color, shadow, outline and background. Double-click a T1 clip to return to its controls.

![Positioning a fireplace in the winter chamber](layers.png)

- **Window & weather** changes the exterior in either classic room. Keep its original view, choose a classic video, pick any of 24 landscapes as a still, or supply a local PNG or JPEG. Set **Aurora** and **Brightness** independently of weather intensity, and arrange the foreground and background aurora colors with the same swatches as in Scene studio. Use **Window detail** to inspect the frame. In the main editor, **Apply in background** renders a new 16-second room clip. Reapply older classic views to use the new glass and frame blending.
- **Animation sequence** assigns up to 12 actions to one prop, image or title. Set the state, motion, strength and number of six-second cycles for each action. Layer speed ranges from 0.5× to 2×. Sequences repeat until their clip ends. Split a clip to change actions at a specific time.
- The [cat](cat.png) can sleep, twitch an ear, flick its tail or nestle. Plants, linen and velvet have gentle and gust states. Candles can flicker or hold still. Other layers can sway, lift, drift, rise and settle or pulse in brightness. Scheduled fireplaces use the separate one-way control above. Use **Play scene** to check motion. Apply the edits and press **Space** for motion and audio.

See the built-in image generation prompts for the [rooms and props](../library/props/PROMPTS.md) and [outside views](../library/views/PROMPTS.md). Objects painted into a background remain part of the image. Use separate layers for objects you plan to move or animate.

![Window and weather controls for the alpine cabin](weather.png)

## Make a video

1. Choose **New project** in the menu, or edit the castle example. Click the project name to change its title, output shape, frame rate, description and tags. Use **Ctrl+Shift+S** to save a new .ember project.
2. **Generate** also offers four photographic landscape animations and a seeded **Illustrated** mode. The landscape clips run for 16 seconds at 1080p. **Replace timeline** clears the current edit when the new scene is ready. Leave it off to append a scene.
3. Use **Media → Import media** or **Ctrl+I** for footage, stills and audio. Drag media onto the timeline to choose its position. The plus button appends a visual to V1. V2 appears above V1. Titles appear above both. Where two clips overlap in one lane, the later-added picture appears on top and audio clips mix.
4. Select a clip and change its timing, playback speed, zoom, exposure, color, fades or motion. A clip repeats when extended past its source. Drag the edges to trim or extend. Set **Source in** to choose where the source begins. **Loop to end** extends a clip to the current end of the edit.
5. Choose **Thumbnail** above the viewer. Pick a frame, scrub to a specific moment, or import a background. Drag the picture to reframe it after zooming. Try a title, subtitle, font, color, shading and placement. Choose **None** for a clean image. Export JPEG or PNG at 1280×720 or 1920×1080.
6. **Export** renders H.264 video and stereo AAC to an MP4. Use **Timeline only** for a scheduled fire. For a repeating ambience, make one cycle and select **Duration → 12 hours**. The encoder renders that edit once and repeats the compressed packets. **Publish** has a separate review step and defaults to private.

![Thumbnail studio showing a playhead frame and four alternatives](thumbnail.png)

## Layer sounds and arrange songs

Open **Suggested scores** below the scene list or in **Arrange music**. Move the playhead to a starter scene or a furnished 3D shot to see matching scores first. Search the scores by style, mood or artist. Preview individual songs and star favorites without changing the queue. Suggestions depend on your installed music packs.

Select a score and click **Use score**. Adjust the songs and mix, then choose **Apply to timeline**. **Append** keeps the current crossfade and mix level. **Replace queue** uses the new score’s settings. **Start blank** clears the draft and opens **Individual songs**. **Restore queue** recovers the draft from before the last score change, clear, removal or shuffle. **Cancel** leaves the timeline untouched.

After a full media install, use **Sounds** to search 182 assets by name, artist, collection or genre. The 62 music selections run for over 14 hours. Search “ballads” for six original instrumentals, “journeys” for 20 individual tracks lasting 5–31 minutes or “soundscapes” for new ambience and effects. Choose **Music → Longest** to browse by duration. Click the colored icon to audition, then click again to stop. Use the star to save favorites. The same filters work in **Arrange music**. Sort by composer, artist, title, category, mood or duration. The [sound guide](../library/README.md) lists the sources, artists and [terms for each collection](../library/LICENSE.txt).

Choose **Tools → YouTube music credits** to review, copy or save your track list. **Arrange music → Credits…** previews one queue. **Publish → Music credits…** can append the list to the video description. Add any missing credit details for imported audio. See [music credits](../YOUTUBE.md#copy-a-music-track-list) for timing and repeat options.

- **+** on an ambient loop fills the remaining picture from the playhead. Short **Effects** retain their original length. Drag any sound to a specific position on A1–A5 instead. The mixer names are suggestions for organizing a project. All five lanes accept audio.
- Select a sound to adjust **Inspector → Clip volume**. Use **Mixer → Clips** to adjust or mute any placement, including clips that overlap on one lane. Right-click an overlap to select a covered clip. Use **Mixer → Lanes** for whole lanes.
- Select a built-in fire on an audio lane and choose **Inspector → Fire sound** to switch between ten recordings without moving the clip. Try **Quiet Hearth** for a softer fire or **Close to the Fire** for detailed wood crackles. New winter chambers use Quiet Hearth and alpine cabins use Cabin Embers. Existing projects keep their original sound.
- While the scene plays, click **EQ** beside a clip’s volume. **Full mix** keeps the scene running as you change the seven bands from 80 Hz to 14 kHz. Use **Editing clip** to switch targets, **Solo clip** to isolate one sound, or **Loop clip** to repeat that section. **Jump to clip** moves to its start.
- Try **Low embers**, **Gentle wind** or **Under narration**. Use **Preamp** to match levels and **Bypass EQ** to compare. **Save preset** keeps the curve and preamp for other projects. **Apply EQ** commits the edited clips in one undo step. **Cancel** restores their previous settings. The music queue’s individual songs have a solo preview. Apply the queue to hear it as a clip in the scene.
- Open **Arrange music**. Use **+** to queue tracks, drag them into order, double-click to audition, select a row and use the bin to remove it, or choose Shuffle. Set **Song volume** and **EQ** for the selected entry, even when the same song appears twice. Imported audio appears alongside the music catalog.
- Set a crossfade and choose the destination lane. The same overlap connects the last song back to the first. Set zero seconds for a hard join. Enable **Extend picture to include every song** for long playlists. **End on a complete music cycle** rounds up to a full repeat. If the picture ends mid-song, a new partial queue gets a short edge fade.
- Choose **Apply to timeline**. Select the resulting clip and **Edit music queue** to change it later. The editor keeps the ordered song list and renders a local mix. The queue clip has its own level after the individual song volumes are applied. The volume below the viewer affects listening only.

![A fire, wind and a musical bed on independent lanes](mixer.png)

[Inspect a four-song queue](playlist.png) · [See the Warm hearth EQ curve](equalizer.png)

## Optional AI tools

**Generate → Prompt builder** works offline. Pick a setting, style and mood, add a story detail, or click **Surprise me**. Copy the result or save the idea in the project. Edit the finished prompt directly after choosing the controls.

In the [Generate window](creator.png), choose **Gemini** for prompt refinement, listing drafts and Nano Banana artwork. See the [Gemini connection guide](../GEMINI.md) for model selection, session keys and the optional model check. The two providers have separate connections. Image services return stills. Add props, weather, motion or titles in the editor.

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
| Find a command or browse shortcuts | Ctrl+P / F1 |
| Search scenes on the start screen or find a time, clip or marker in the editor | Ctrl+F |
| Go to a time, clip or marker | Ctrl+J |
| Toggle Library or Inspector | Ctrl+1 / Ctrl+2 |
| Enlarge viewer / return to editing | F / F or Esc |
| Zoom to selected clip / fit timeline | Z / Backslash |
| Zoom at the pointer | Ctrl+wheel |
| Temporarily bypass snapping | Hold Alt while dragging |
| Jump to previous or next marker | Shift+Left / Shift+Right |
| Add or remove a marker | M |
| Color studio | Ctrl+Shift+C |
| Split selected clip at playhead | Ctrl+K |
| Duplicate or remove | Ctrl+D / Delete |
| Scene layers | Ctrl+L |
| Draw a motion path | Ctrl+Alt+M |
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
