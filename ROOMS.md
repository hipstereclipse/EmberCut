# Build a 3D room

Choose **Build 3D room** on the start screen or **Project → 3D room builder…** in the editor. Search the starter rooms by occasion, furniture or weather. Select a room to preview its cameras, weather and style, then choose **Create room**. The star saves a favorite. You can also **Start blank** or **Open room…** to load a saved design.

Browse **Fireside**, **Studios & shops**, **Gatherings** and **Hideaways** for 24 furnished rooms with at least three camera angles each. Try **The bookbinder** for a reading chair by the fire, **Wax & walnut** for an indie record shop or **Moons of the mesa** for a desert retreat. Each opens as an editable copy. Change the floor plan, furniture, lighting, view or cameras. For your own floor plan, choose **Start blank**.

The gallery suggests a score for each furnished room. After placing the shot on the timeline, open **Suggested scores** at that shot to audition the music or build your own queue.

Try **Christmas Eve** for a decorated fir and a tartan throw, or **Silver skyline** for an icy blue palette. To try another layout while editing, choose **Room → Browse starter rooms**. Editing a timeline shot opens its existing room directly.

## Decorate a room

- **Style this room** previews coordinated palettes on your current layout. Embercut ranks them using the colors, furnishings, holiday objects, weather and view in your room. Clear either checkbox to keep your finishes or lighting. Cameras and furniture stay in place. **Ctrl+Z** undoes the whole change.
- Under **Furnish**, choose **For this room** for complementary pieces, or **All holidays** to filter by occasion. Choose an item and click to place it. Use **Work on surface** on a table to arrange smaller decorations.
- Select a couch and open **Object → Sofa textiles**. Choose a suggested set or pick a **Throw** pattern, then adjust the drape, color and trim. A throw can hang over the back, over either arm or across the seat. Choose **None** to remove it.
- For an imported GLB couch, enable **Use as sofa** and set **Seat faces** to match its front. The fit follows the model geometry. Try another drape for an unusual shape. If the draft shows a box, use **Render preview** to check the fit.
- Select a Christmas tree and open **Object → Tree decorations**. Pick a set or change the ornaments, lights, garland, topper, skirt and gifts separately. To leave the tree bare, turn the lights **Off** and set the other decorations to **None**.

## Add a staircase and balcony

Open **Magnolia Estate** for two sweeping walnut flights meeting over an arch, or **Amber Palace** for a flared marble staircase with an emerald runner, carved balusters and twin upper flights. Both have furnished galleries and a camera facing the seasonal weather outside. **Grand foyer** has two curved wings and **The spiral hall** shows a walnut spiral with a bow balcony. Switch shots in **Camera** to inspect the treads, rails and landings.

1. For a full storey, try a room with a 5–7 m **Ceiling**. Choose **Furnish → Staircases**, then click in the room to place a flight. New stairs adjust to a low ceiling. **Rise** measures the climb from the base to the landing. The rail adds another 1.10 m. Leave headroom above the landing.
2. In **Object**, choose **Steps** or keep automatic spacing. Set **Turn** on a spiral or turning stair. Change the **Wood grain**, **Railing**, **Treads** and **Risers** independently. Choose a **Carpet runner**, set its width and colors, or choose **None** to expose the treads. Use **Render preview** for the grain, woven fabric and brass fittings.
3. Choose **Add matching balcony…** on the stair. For **Grand foyer** or **Palace staircase**, choose **Twin gallery** to meet both wings. The two flights of **Estate horseshoe** meet at a single landing, so try **Mezzanine**. To start with a balcony, place one from **Furnish → Interior balconies**, set its **Deck level**, then choose **Add staircase…**. Use **Front rail → Continuous** where no stairs meet the deck.
4. The two pieces move independently. After moving, rotating or resizing either one, select the stairs and use **Fit to balcony…** to align them again. This can adjust the flight width and open the front rail. **Ctrl+Z** undoes the fit.
5. On the balcony, choose **Work on surface** to place furniture or plants. They follow the deck when it moves. Choose **Full room** when finished.

## Animate the view outside

Start with **The observatory** and switch to **Orion over the peaks** for a wide view of the stars. In any room, choose **Room → Outside → Sky & motion…** to preview the landscape through the active camera lens. This preview hides the room so you can see the whole sky.

1. Choose a **View** with open sky, such as **Starlit Rockies**, **Hebrides lighthouse** or **Milky Way arch**. Mountains, buildings and trees stay in place. Dense forest views reveal very little sky.
2. Choose **Earth day**, **Golden hour** or **Earth night**. For a different world, try **Twin suns**, **Triple suns**, **Red giant**, **Violet nebula**, **Ringed planet** or **Binary moons**. **Original** keeps the sky in the landscape image. Existing rooms open with their original sky.
3. Click the preview to place the first sun, moon or planet at the start of the shot. Set **Count** to 1, 2 or 3. Change each color and apparent distance independently. A distance of 1× gives the apparent size of the Sun or Moon from Earth. Smaller values make the disc larger. Change **Zenith** and **Horizon** to tint the atmosphere.
4. Set **Sky speed** to 1× for real time, 0× to freeze the sky or 120× for two sky minutes per second of video. At 3600×, each second covers an hour. Press **Play** or drag the time slider. Choose **Apply to room**, then check the view through the window in **Camera**. **Ctrl+Z** restores the previous settings.
5. At night, **Find in sky…** brings a star group such as Orion or the Southern Cross toward the center of the shot. This sets latitude, north bearing and sidereal time. You can also set them by hand and adjust star brightness and Moon phase.

**Earth night** uses 9,096 entries from the [Yale Bright Star Catalog](https://github.com/aduboisforge/Bright-Star-Catalog-JSON). The sky follows [sidereal rotation](https://aa.usno.navy.mil/data/siderealtime), the Sun follows a mean solar day and the Moon follows its [mean orbital and phase cycles](https://science.nasa.gov/moon/moon-phases/). You choose the starting positions. The builder does not calculate them for a calendar date. The sky palette tints the terrain, distant haze, water and light through the windows. Indoor lighting, shadows and reflections stay fixed during the shot. A long sky animation takes more time and storage to render than a repeating weather loop.

Choose **Hurricane**, **Blizzard**, **Falling leaves**, **Cherry blossoms** or **Fireflies** under **Weather** and enable **Animate weather** for a repeating six-second effect. Set **Intensity** to zero to clear the effect. Weather can move independently of the sky. The room, furniture and window frames mask both effects.

## Set the fire and time a 3D shot

1. Select a **Marble hearth** or **Wood stove**. Set its output above zero and frame the whole firebox from the front. Check **Animate visible fire with sound**. The camera needs a clear view of the log bed.
2. Open **Wood & flame color…** for that fire. Choose oak, birch, pine, hickory, cherry or cedar, pick a flame color and adjust its mix. You can also leave embers or an unlit grate.
3. For a changing fire, open **Burn schedule…**. Fit the burn to the shot or set the time for smoldering, ignition, full flame, collapse, coals and cooling. Pick the final state and scrub through the stages. Each hearth has its own settings. The largest visible burning hearth drives the shared crackle track.
4. Select an animal or plant and open **Schedule cues…**. Set the action, start and duration. Use **Hold still** as its usual action if it should move only on cue. The latest active cue takes priority. The previous action resumes when the cue ends.
5. Use **Play 3D motion** in Camera view to check timing. With **All cameras**, the burn and scheduled actions continue across the camera cuts. After adding the shots to the timeline, you can edit each shot separately.

On the timeline, select a 3D shot to use the Inspector or right-click it for fire settings and cues. Move the playhead inside the shot and choose **Trigger at playhead** to start an action there. Double-click an amber cue bar to change it. **Jump to fire stage** and **Jump to next cue** help you review long edits.

Changing a model action refreshes that shot at its saved render quality. The first fire edit on an older shot may also need a render. Later wood, color and timing changes on a visible fire use the existing room image. Save the project to keep the editable settings.

## Place 3D animals and plants

Open **Pets & wildlife** in the starter gallery for four editable rooms. Try **The warmest spot** for a tabby by the fire, **Sunday snooze** for a retriever in the sun, **Under the maple** for a fox in autumn grass or **Orchard at first light** for a doe under a flowering cherry. Each has three camera angles and suggested music. **Start blank** is always available.

1. In **Furnish**, open **Animals & plants**, or filter by **Cats**, **Dogs**, **Birds**, **Woodland**, **Butterflies**, **Trees** or **Plants**. You can also open the library from **Room → Outside → 3D animals & plants**.
2. Click a floor, table, seat or deck. For outdoor placement, switch to **Floor plan**, zoom out, and click beyond a wall. A window, doorway or outdoor camera provides a sight line. Under **Room → Outside → Ground**, choose meadow, autumn grass, snow, stone or no ground. Automatic ground follows the outdoor season and weather.
3. In **Object**, choose an **Action** or a plant’s **Season** and **Wind**. Use **Breed** to switch cats or dogs in place. **Scale** keeps the proportions intact. Change the color, position, rotation and elevation individually. Attached models follow their support until detached. Press **Ctrl+D** to place a second copy.
4. Choose **Inspect in 3D**. Drag to orbit, scroll to zoom, and use the play button next to Snap to see movement. **Full room** returns to the layout. **Aim camera here** reframes the active camera. **Render preview** shows a single Cycles frame with detailed materials, hairs and shadows.
5. Set **Start at** for a different point in a movement and **Speed** for its pace. Stagger trees of the same species. **Hold still** stops one model. Turn off **Animate 3D models** to keep every model at its starting pose for timeline output while preserving the motion settings. The preview play button only controls the editor.
6. With animation enabled, Draft and Cycles both render poses at 24 frames per second. Normal motion repeats over six seconds, or twelve with a half-speed model. Start with Draft for timing. Cycles calculates light, shadows and reflections for each frame and can take considerably longer. Reopening the timeline shot keeps all models editable.

For a close portrait, aim the camera at the head, move to eye level and place a window to one side of the animal. A second light behind the subject brings out the edges of ears, whiskers and fur. When you pause the 3D inspection view, Embercut loads finer geometry. Use **Render preview** to check the full coat, wet nose and reflections in the eyes under the room's actual lighting. Draft uses fewer hairs and simpler reflections so you can check timing.

## Place distant plants and wildlife

Try **The poet’s window** for a mallard on the pond, **Chess lodge** for a grazing doe or **Candle sanctuary** for spruce moving in the mist. Open **Room → Outside → Distant plants & wildlife…**. Choose a species and press **Add**. Click the preview where the animal’s feet, plant roots or waterline should sit. Scroll over the preview to resize it, or adjust **Size**. Turn off **Show room** to see past the walls while positioning a layer.

Choose **Animation** for each layer and **Season** for each plant. Press **Play** to check the six-second loop. Offset neighboring trees with **Time offset** and adjust **Brightness** to match the landscape. **Back** and **Forward** change the order where layers overlap. Press **Apply to room** to save the edit. The layers stay at fixed directions on the landscape across camera shots. Window frames and furniture hide them, and weather passes in front of them.

## Arrange throw pillows

1. In **Furnish**, select a Cove sofa, Elm loveseat, Loft sofa or Club chair. Open **Starting pillows** to preview six layouts. **Bare** leaves just the furniture and its fixed cushions. Click in the room to place the seat.
2. Select the seat and choose **Object → Arrange pillows**. Drag any pillow or click **Add pillow** and then click the seat. **Ctrl+D** copies the selected pillow for placement. **Delete** removes it. With multiple seats, use **Move to seat…** to transfer it.
3. Select a pillow to change its shape, fabric, color, pattern, size and angle. **Incline** goes from flat at 0° to upright at 90°. Use **Side tilt** to lean it against an arm. The pillows follow the seat when you move or rotate it.
4. Click **Seat → Replace pillow layout…** for a fresh arrangement. This replaces the loose pillows. **Bare** also takes off the throw. **Ctrl+Z** restores your previous arrangement. Choose **Full room** when finished.

Older rooms open with the built-in furniture’s throw pillows ready to edit. Save the room to keep your changes. For an imported sofa, set **Use as sofa**, **Seat faces** and **Seat height** before placing pillows. Pillows modeled into the imported mesh stay part of that model.

## Set up rendering

Follow the [Windows](README.md#install-on-windows) or [Linux](README.md#install-on-linux) instructions for the app, FFmpeg and media. Windows setup includes the placement renderer in `windows/bin/embercut_room.dll`. On Linux, the placement view compiles on first use with g++ and C++17.

**Draft · placement** works without Blender. While you move around, Draft adjusts the resolution to keep the view responsive. Pause briefly to let edges, textures and shadows sharpen automatically. Moving again interrupts that extra pass. In **Camera**, you can see the selected **Look** while you frame the shot.

Draft shows light from windows and lamps, shadows where objects rest on surfaces, and a reflection in the largest visible mirror. It uses simplified glass and indirect lighting. Some imported objects appear as boxes. The temporary resolution changes during navigation do not affect saved shots.

Use **Render preview** to check details like book bindings, glass and reflections before adding a shot to the timeline. Preview and final Cycles shots use Blender 4.2 or later. Embercut checks `PATH` and standard Windows install folders. You can also set `EMBERCUT_BLENDER` to the executable path.

Saved rooms use the current built-in models when you reopen them. To refresh a previously rendered timeline shot, double-click it and choose **Edit 3D room → Update shot**.

Cycles uses the CPU by default. Set `EMBERCUT_CYCLES_DEVICE` to a supported backend such as `OPTIX`, `CUDA`, `HIP` or `ONEAPI` to try GPU rendering. If Blender finds no compatible device, Embercut falls back to the CPU.

## Shape and furnish the room

- In **Room**, choose a footprint or load **Meridian Library** or **Grand archive**. **Clear furnishings** also removes windows and doors.
- In **Floor plan**, drag corners, double-click a straight wall to add a corner or press **Delete** to remove a selected corner. Choose **Curve** and drag a blue midpoint to bend a solid wall. Windows and doors snap to straight walls only. Move them before bending a wall.
- In **3D layout**, drag empty space to orbit, right-drag to pan and scroll to zoom. Choose a model under **Furnish**, then click to place it. Drag to move it or use **Object** for dimensions, rotation and elevation. **Ctrl+D** duplicates the selection. **Ctrl+Z** undoes an edit.
- On a sofa, chair, bench, ottoman or pillow, use **Object → Upholstery** to select linen, velvet, leather or bouclé. Render a preview to see the fabric.
- Use **Build a wall of books** on a solid straight or curved wall. Pick a bay, change its **Frame** and choose a collection. **Vary arrangement** changes the mix and keeps hand-placed items. **Apply to wall** copies the style across the run. Moving, rotating or changing the width of a bay detaches it. Extend freestanding cases with **Bay left** or **Bay right**.
- Choose **Work on shelves** to select a row and change its preset or place your own items. Placing an item clears that row’s preset contents. Choose a row in the toolbar to zoom in. Move or detach your items before applying another preset to the row. Use **Work on surface** for tabletops and **Full room** to return.

## Frame, save and export

1. In **Floor plan**, drag a numbered camera and its blue target. In **Camera**, drag to look around and scroll to change focal length. Use **Aim camera here** on a selected object or shelf and set **Aperture** to focus on the target in Cycles. Smaller f-numbers give shallower focus. Use **Add camera** for another angle.
2. In **Light**, adjust room fill, window sky, sun direction and exposure. Select a window or lamp in **Object** to tune its output. Check the opening frame with **Render preview**. In **Camera**, adjust **Look** and **Strength** directly on the preview. Click the image to resume editing.
3. Use **Save room** to save an editable `.emberroom`. Press **Ctrl+O** inside the builder to reopen it.
4. Under **Timeline output**, choose quality, **Active shot** or **All cameras**, and seconds per shot. **Add to timeline** renders stills or clips with visible motion. The sky advances for the entire duration and continues across cuts in **All cameras**. Cycles reuses the same geometry for each uncached angle. Embercut keeps the last four previews while the builder stays open. Use **Animate visible fire with sound** for the editable hearths and stoves described above.
5. Double-click a room shot on the timeline or select it and choose **Edit 3D room → Update shot** to revise just that clip. Add motion, titles and audio in the editor. Save the `.ember` project with **Ctrl+S** and export an MP4 with **Ctrl+E**.

## Files and credits

Embercut stores rendered media in `Rooms` and downloads in `Room models` under its data directory, usually `~/.local/share/Embercut` on Linux or `%LOCALAPPDATA%\Embercut` on Windows. Keep rendered files for playback and export. Duplicate the timeline shot to keep the 3D editor available. Importing a generated PNG by itself gives you a still image. Rooms reference models by path, so keep imports and downloads in place for future edits.

Use **Replace from 3D library** on seating and décor to keep their position and rotation when changing models. **Import GLB** accepts self-contained GLB 2.0 files up to 512 MiB. **Browse 3D library** searches 7,913 models including variants. Photos and downloads require internet access. Photos can show a different variant. Use **On device** for downloaded models.

Library models and photos © Amazon.com, [Amazon Berkeley Objects](https://amazon-berkeley-objects.s3.amazonaws.com/index.html), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Use **Copy model credit** and describe your edits when sharing. See the [model library guide](room_catalog.md). Globe and atlas maps use public domain data from [Natural Earth](https://www.naturalearthdata.com/about/terms-of-use/).
