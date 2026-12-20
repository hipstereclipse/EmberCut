# Embercut Python plugin API v1

Use a plugin to add an editor command, edit clips in one undo step or respond to a project event. A plugin is a single UTF-8 Python file. The editor supplies the API when it calls `register(api)`. No SDK installation is required.

## Try Scene markers

1. Open a project with video or stills, or use **Project → Open scene sampler**.
2. In the editor, open **Tools → Plugins → Manage plugins…** and choose **Add example**.
3. Select **Scene markers**, choose **View code** to read the installed file, then choose **Enable… → Enable plugin**.
4. Click **Mark picture cuts** in the manager. You can also run **Tools → Plugins → Scene markers · Mark picture cuts**.

Each visible V1 or V2 clip gets a marker at its start. Existing markers stay in place. The plugin skips starts within 0.05 seconds of a marker, so running it twice leaves the second run out of your undo history. Press **Ctrl+Z** to undo the edit.

**Enable only code you trust.** Plugins execute in Embercut’s Python process with your account’s access to files, the network and application memory. The editor checks metadata and edits, but provides no sandbox. An approved plugin can run at startup. Opening a project never installs a plugin or grants approval.

## Write your first command

Save the following as `title_card.py`. Choose **Install plugin…**, select that file and enable it. Start with a blank timeline to see a three-second title. On an existing timeline, the title begins at the playhead.

```python
PLUGIN = {
    "api": 1,
    "id": "example.title-card",
    "name": "Title card",
    "version": "1.0",
    "description": "Add the project title at the playhead.",
}


def add_title(ctx):
    duration = min(3, 43200 - ctx.playhead)
    if duration < 1 / ctx.project["fps"]:
        ctx.notify("Move the playhead earlier to make room for a title.")
        return
    clips = ctx.project["clips"]
    clips.append({
        "track": "T1", "name": "Project title", "text": ctx.project["title"],
        "start": ctx.playhead, "duration": duration, "position": "Center",
        "size": 7, "color": "#fff3d6", "fade": min(0.3, duration / 2),
    })
    ctx.selected_index = len(clips) - 1
    ctx.notify("Added a title. Edit its text in the Inspector.")


def register(api):
    api.command("add-title", "Add project title", add_title)
```

The title is an ordinary T1 clip. Save the project, disable the plugin and reopen the project to keep editing or exporting that clip.

## File and registration rules

- Place one literal `PLUGIN = {...}` assignment at module level. Discovery reads that dictionary without importing the file. Required fields are integer `api` equal to `1`, plus strings `id`, `name` and `version`. Optional `description` is a single line of up to 500 characters. Names and labels allow 80 printable characters and versions allow 32.
- Plugin IDs must be unique in the plugins folder. Command IDs must be unique within their plugin. Use 1–80 characters matching `[a-z][a-z0-9_.-]{0,79}`. Two files claiming the same plugin ID are both skipped.
- In `register(api)`, call `api.command(id, label, callback)` for each menu action and `api.on(event, callback)` once per event of interest. Register at least one action or listener. `api.version` is the supported API integer. A failed registration publishes no commands or listeners.
- Return `None` or a zero-argument cleanup function from `register`. Embercut calls cleanup on disable, on replacement or removal detected by Rescan, and when the window closes. Disabling drops the registrations. Clean up any timers, connections and other resources your code creates.
- Use ordinary synchronous functions. Callbacks run on the editor thread, so keep them quick. This API covers editor automation and workflow notifications. It has no per-frame video or audio processing callbacks.

## Callback context

Every command and listener receives one argument, `ctx`. No Embercut import is required. For optional type hints, use `from embercut_plugins import Context, PluginAPI`.

| Member | Meaning |
| --- | --- |
| `ctx.project` | Private copy of the current project dictionary. Edit it in a command. |
| `ctx.selected_index` | Zero-based index into `project["clips"]`, or `-1` for no selection. Assign it to change selection. |
| `ctx.selected_clip` | The selected clip dictionary inside this copy, or `None`. You can edit its fields. |
| `ctx.playhead` | Time in seconds. Assign a new time to seek. The editor clamps it to the timeline. |
| `ctx.duration` | End of the last clip in seconds, including hidden and muted clips. Recomputed from the copy. |
| `ctx.path` | Current project file as a `pathlib.Path`, or `None` for an unsaved project. |
| `ctx.event` | Event name, or `None` for a command. |
| `ctx.output` | Exported file as a `pathlib.Path` during `export_finished`, otherwise `None`. |
| `ctx.notify(message)` | Request a brief message in the editor status bar. The last message wins. |

**Commands** apply the copy on normal return. Return values are ignored. A project change passes through validation and the usual undo, redo and draft flow. A command that only seeks or selects adds no history. To cancel without an error, return before changing the copy. Raising an exception discards pending edits and reports the error. Undo covers project data only. File writes or other side effects from plugin code remain your responsibility.

**Event listeners** receive independent snapshots. Changes to project data, selection and playhead are discarded. A listener that raises an exception stops receiving that event until its plugin reloads. The manager shows the error. Other listeners continue.

| Event | When Embercut sends it |
| --- | --- |
| `project_opened` | After the editor switches to a project, including New and Restore. A command-line project is opened after plugin startup. |
| `project_changed` | After a committed edit, undo or redo. It can fire frequently. |
| `project_saved` | After Save or Save As succeeds. Automatic draft backups are excluded. |
| `export_finished` | After a successful video export from the editor. Canceled and failed exports are excluded. |

To report the file name after export, add a function to the plugin and register it in the same `register` function.

```python
def exported(ctx):
    ctx.notify(f"Finished {ctx.output.name}")


def register(api):
    api.command("add-title", "Add project title", add_title)
    api.on("export_finished", exported)
```

## Editing a project

Keep existing fields you do not use. The project uses the same JSON data as an `.ember` file. Time values are in seconds and the timeline limit is 43,200 seconds.

- `title`, `description` and `tags` are strings. `width`, `height` and `fps` are integers. Dimensions range from 32 to 8192 and fps from 1 to 60.
- `clips` is a list. Each clip needs `name`, `track`, `start` and positive `duration`. V1 and V2 hold video or stills, A1 through A5 hold audio and T1 holds titles and layers. Use absolute file path strings in `path` for media and rendered layers. A simple T1 title uses `text` and needs no file.
- `media` is the list of absolute paths in the media bin. `markers` is a list of numeric timeline times. `mix` maps track IDs to settings such as `off` and `level`. Use `clip.get("volume", 1)` for gain and `clip.get("speed", 1)` for speed. The editor supports speeds from 0.5 to 2.
- Specialized fields such as 3D room data and fire schedules can evolve. Preserve them when changing unrelated settings. Validate your plugin on a copy of a project before using it for important work.

## Install, update and recover

**Install plugin…** copies one regular `.py` file of up to 256 KiB into the per-user folder. **Open folder** shows its exact location. On Linux the default is `~/.local/share/Embercut/plugins`. Only files directly in that folder are scanned. Keep dependencies available in Embercut’s Python runtime. The editor neither installs packages nor adds the folder to the Python import path.

**Update** the installed copy in that folder and choose **Rescan**. Approvals in `enabled-plugins.json` beside the folder match the file name and SHA-256 digest. Review and enable changed code again. Editing the original file outside the folder leaves the installed copy unchanged. To reload an unchanged file, disable it and enable it again.

**Remove** a plugin by disabling it, moving its installed file out of the folder and choosing **Rescan**. If the approvals file is damaged, quit Embercut and move that JSON file aside. The next launch starts with no approvals.

**Recover** from a startup problem by setting `EMBERCUT_NO_PLUGINS=1` for one launch. On Linux run `EMBERCUT_NO_PLUGINS=1 ./Launch-Embercut.sh` from the app directory. Open the manager, disable the affected plugin and restart normally.
