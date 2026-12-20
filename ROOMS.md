# Build a 3D room

Choose **Build 3D room** on the start screen or **Project → 3D room builder…** in the editor. Search the 52 starter rooms by occasion, furniture or weather. Select a room to preview its cameras, weather and style, then choose **Create room**. The star saves a favorite. You can also **Start blank** or **Open room…** to load a saved design.

Try **Christmas Eve** for a decorated fir and a tartan throw, or **Silver skyline** for an icy blue palette. To try another layout while editing, choose **Room → Browse starter rooms**. Editing a timeline shot opens its existing room directly.

## Decorate a room

- **Style this room** previews coordinated palettes on your current layout. Embercut ranks them using the colors, furnishings, holiday objects, weather and view in your room. Clear either checkbox to keep your finishes or lighting. Cameras and furniture stay in place. **Ctrl+Z** undoes the whole change.
- Under **Furnish**, choose **For this room** for complementary pieces, or **All holidays** to filter by occasion. Choose an item and click to place it. Use **Work on surface** on a table to arrange smaller decorations.
- Select a couch and open **Object → Sofa textiles**. Choose a suggested set or pick a **Throw** pattern, then adjust the drape, color and trim. A throw can hang over the back, over either arm or across the seat. Choose **None** to remove it.
- For an imported GLB couch, enable **Use as sofa** and set **Seat faces** to match its front. The fit follows the model geometry. Try another drape for an unusual shape. If the draft shows a box, use **Render preview** to check the fit.
- Select a Christmas tree and open **Object → Tree decorations**. Pick a set or change the ornaments, lights, garland, topper, skirt and gifts separately. To leave the tree bare, turn the lights **Off** and set the other decorations to **None**.

## Arrange throw pillows

1. In **Furnish**, select a Cove sofa, Elm loveseat, Loft sofa or Club chair. Open **Starting pillows** to preview six layouts. **Bare** leaves just the furniture and its fixed cushions. Click in the room to place the seat.
2. Select the seat and choose **Object → Arrange pillows**. Drag any pillow or click **Add pillow** and then click the seat. **Ctrl+D** copies the selected pillow for placement. **Delete** removes it. With multiple seats, use **Move to seat…** to transfer it.
3. Select a pillow to change its shape, fabric, color, pattern, size and angle. **Incline** goes from flat at 0° to upright at 90°. Use **Side tilt** to lean it against an arm. The pillows follow the seat when you move or rotate it.
4. Click **Seat → Replace pillow layout…** for a fresh arrangement. This replaces the loose pillows. **Bare** also takes off the throw. **Ctrl+Z** restores your previous arrangement. Choose **Full room** when finished.

Older rooms open with the built-in furniture’s throw pillows ready to edit. Save the room to keep your changes. For an imported sofa, set **Use as sofa**, **Seat faces** and **Seat height** before placing pillows. Pillows modeled into the imported mesh stay part of that model.

## Set up rendering

Follow the [Windows](README.md#install-on-windows) or [Linux](README.md#install-on-linux) instructions for the app, FFmpeg and media. Windows setup includes the placement renderer in `windows/bin/embercut_room.dll`. On Linux, the placement view compiles on first use with g++ and C++17.

**Draft · placement** works without Blender. It shows shadows where objects rest on surfaces, light from windows and lamps, and a reflection in the largest visible mirror. Draft simplifies geometry and materials, and some imported objects appear as boxes.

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
2. In **Light**, adjust room fill, window sky, sun direction and exposure. Select a window or lamp in **Object** to tune its output. The landscape and weather under **Room** are static backgrounds. Check the lighting with **Render preview**. In **Camera**, adjust **Look** and **Strength** directly on the preview. Click the image to resume editing.
3. Use **Save room** to save an editable `.emberroom`. Press **Ctrl+O** inside the builder to reopen it.
4. Under **Timeline output**, choose quality, **Active shot** or **All cameras**, and seconds per shot. **Add to timeline** renders one still per camera. Cycles reuses the same geometry for each uncached angle. Embercut keeps the last four previews while the builder stays open. **Animate visible fire with sound** adds a repeating six-second flame and crackle to suitable shots. Frame a lit **Marble hearth** head-on with the firebox fully visible. Obstructed or sharply angled shots stay still. The preview is always static.
5. Double-click a room shot on the timeline or select it and choose **Edit 3D room → Update shot** to revise just that clip. Add motion, titles and audio in the editor. Save the `.ember` project with **Ctrl+S** and export an MP4 with **Ctrl+E**.

## Files and credits

Embercut stores rendered media in `Rooms` and downloads in `Room models` under its data directory, usually `~/.local/share/Embercut` on Linux or `%LOCALAPPDATA%\Embercut` on Windows. Keep rendered files for playback and export. Duplicate the timeline shot to keep the 3D editor available. Importing a generated PNG by itself gives you a still image. Rooms reference models by path, so keep imports and downloads in place for future edits.

Use **Replace from 3D library** on seating and décor to keep their position and rotation when changing models. **Import GLB** accepts self-contained GLB 2.0 files up to 512 MiB. **Browse 3D library** searches 7,913 models including variants. Photos and downloads require internet access. Photos can show a different variant. Use **On device** for downloaded models.

Library models and photos © Amazon.com, [Amazon Berkeley Objects](https://amazon-berkeley-objects.s3.amazonaws.com/index.html), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Use **Copy model credit** and describe your edits when sharing. See the [model library guide](room_catalog.md). Globe and atlas maps use public domain data from [Natural Earth](https://www.naturalearthdata.com/about/terms-of-use/).
