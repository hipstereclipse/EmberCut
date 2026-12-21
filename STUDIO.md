# Embercut Studio

Open **Project → Examples → Beyond the glass** and press **Space**. This editable film demonstrates four ways to stage movement. The times below are in seconds.

| Time | Select on T1 | Try this |
| --- | --- | --- |
| 0–8 | UFO in the chalet | Double-click **Outside · UFO**. Choose **Flight & timing** to change the approach, scan or exit. |
| 8–16 | UFO over the lake | Open **Foreground & depth**. Toggle the snow ridge mask and scrub across the peak to compare. |
| 16–25 | Doe among the larches | Open **Animal path**. Drag a point to move the animal between tree trunks. Compare its feet to the ground line in the depth editor. |
| 25–37 | White-tailed doe | Select the last point and change its size to control how far away the animal appears. |

Use **Ctrl+Shift+S** to keep a separate copy. **Ctrl+P** searches commands. **Studio** contains scene, motion, sound and delivery tools.

## Build the view outside

1. Select the room, landscape, image or video on V1 or V2. Choose **Outside** in the viewer or press **Ctrl+Shift+W**. Right-clicking a picture on the timeline also opens the outside editor.
2. Select **Add UFO**, **More sky**, **Animals**, **Image** or an object from the catalog. Drag to place an object and use the handles to turn or resize it. Use **Keyframes** to animate properties. **Show full paths** reveals objects that are currently behind the scenery while you arrange them.
3. Built-in windowed scenes use the shape of the glass. For an imported room or a rendered 3D shot, use **Window mask** and drag a rectangle inside each pane, leaving out the frame. Without a window mask, the entire picture is available.
4. Choose **Play scene** for the rendered composite. **Apply outside scene** returns to the timeline in one undo step. Outdoor layers have teal strips on T1. They travel with the shot and can also be selected individually. The Inspector and right-click menu let you move an existing layer outside or bring it inside.

### Make objects pass behind the scenery

Open **Foreground & depth** from Outside, the Inspector or Studio. A mask restores visible detail from the underlying picture over selected objects. You can still animate the background.

- For a mountain, try **Trace skyline**. It estimates the boundary between land and sky. Use **Edit points** to drag vertices, double-click an edge to insert one, or right-click a vertex to remove it. Check the result in fog, foliage and scenes with multiple openings.
- For tree trunks, choose **Outline**. Click along the edges and double-click to close. **Brush** adds detail, **Cut out** makes holes, and **Eraser** removes coverage. **Feather** softens the edge in pixels relative to a 1080-pixel-high picture.
- Add a separate mask for each depth you need. Rename the mask and check the objects that should pass behind it. Clear an object's checkmark to let it pass in front.
- Turn on **Use ground line** and set it at the foot of a tree. An animal above the line passes behind that tree. A route below the line takes the animal in front. Use different heights for different trees.
- For props, images, titles and sky props, open **Motion path** (**Ctrl+Alt+M**). Set **Depth** at each point to **Behind scenery** or **In front of scenery**. That depth holds until the next point.
- Hide **Show mask** and scrub to check the result. The path and mask editors animate objects over a reference frame. Review the complete motion using **Play scene** or the main timeline. Masks stay fixed to the original picture and follow Embercut camera transforms. They do not track motion already recorded in a video.

### Animate an animal

Choose an animal in Outside or select its strip on T1. Use **Animal path** or **Ctrl+Alt+P**. Try **Wander**, **Cross frame**, an entrance or exit, **To the horizon** or **From the horizon**. You can combine an entrance and distant exit by moving the first point into the side margin of a horizon path.

Drag the points at ground level. Double-click the route to insert another point. Adjust **Size** independently at each point to create depth. **Travel time** sets the duration of the movement. **Stride rate** controls the leg cycle. Choose **Hold**, **Fade away**, **Repeat** or **Return** at the end. Use the T1 strip to schedule the entrance.

Walking, hopping and swimming use the animal's own motion cycle. A path controls position and scale while active. Other keyframes can animate rotation and opacity. Remove the path to resume the animal's regular behavior sequence. The owl travels by short hops.

### Draw a motion path

Select a prop, image, title or sky prop and choose **Studio → Motion path** or press **Ctrl+Alt+M**. Drag points across the picture or into the margins. Double-click to insert a point, and Shift-click to extend the path. Set **Size** and **Depth** at each point. Timed layers have **Delay**, **Travel time**, **Speed**, an ending and **Facing**. A sky prop flies the path once per visit. See the [README](docs/guide.md#draw-a-motion-or-flight-path) for details.

## Edit, mix and compare

- **Timeline** opens selection, grouping, ripple and magnetic controls. Ctrl-click clips to build a selection. **Ctrl+Alt+G** groups it and **Ctrl+Alt+U** ungroups it. Enable linked scene editing to include related layers and aligned sound beds. With the timeline focused, **Ctrl+C**, **Ctrl+X** and **Ctrl+V** use Embercut's clip clipboard. **Ctrl+D** duplicates immediately.
- **Shift+Delete** closes a gap. For a ripple trim, place the playhead inside the clip and choose which side to trim. Magnetic editing reorders V1 shots. Hold **Alt** during a drag for free placement.
- **Studio → Clip keyframes** provides per-property curves including editable Bézier handles. Use **Clip color grade** for individual pictures and regular layers, **Adjustment layers** for a timed look across a stack including sky effects, and **Color studio** for the complete cut.
- **Atmosphere automation** blends two timed light and weather settings. **Scene variations** previews and saves alternative lighting, weather, fire color, décor and framing for supported scenes. Change the seed to vary procedural effects.
- **Spatial audio** combines stereo pan, distance filtering and room reflections. The footer displays stereo master peaks before monitor volume. Use the render queue for integrated loudness measurement and target normalization.
- **Subtitles and SRT** edits cues on the timeline and imports or exports UTF-8 SubRip files. SRT stores text and timing. The project retains styling.
- **Visual history** compares a saved state or undo step against the current cut. Drag across the picture and scrub time. Restoring adds an undo step.
- **Tools → Workspaces** saves a named layout, detaches the Library, Inspector or Timeline and controls gallery hover playback and import proxies. Close a floating panel to dock it. **Tools → Customize shortcuts** reassigns command shortcuts. F1 displays the active shortcuts.

## Review and deliver

**Studio → Loop Studio** measures picture change, the audio step and level differences across a join. Listen to the cut and blended versions and adjust the overlap. **Use in render queue** transfers the range and overlap. The resulting loop is shorter by the overlap duration.

Open **Render queue** with **Ctrl+Shift+E**. Choose the full timeline, a clip, markers or a custom range. Save profiles, render a short test, queue a batch of variations or repeat a finished cycle. Queued jobs use a snapshot of the project. Keep source files available and leave Embercut open during rendering. Unfinished jobs can be resumed after reopening. The queue caches unchanged picture sections and mixes the audio continuously. Hardware encoding and scaling depend on the installed drivers. The CPU path remains available.

## Protect the project

Embercut saves versioned drafts after edits, retaining the latest 24 per project and protecting pending recovery copies. **Project → Project recovery** opens a separate copy. Save it under the name you want. A sudden exit can lose edits made since the latest completed autosave.

**Collect project and media** makes a new folder containing a project and its referenced files. Move the entire folder together. Embercut checks nearby media when opening a project. Use **Relink missing media** to search another location and resolve ambiguous names. Built-in procedural effects require Embercut and its installed library. Eligible large imported videos get preview-only proxies. Final exports read the original files.
