"""Install from Tools → Plugins → Manage plugins → Add example."""
from bisect import bisect_left

PLUGIN = {
    "api": 1,
    "id": "embercut.scene-markers",
    "name": "Scene markers",
    "version": "1.0",
    "description": "Mark the start of each visible picture clip on V1 and V2. "
                   "Keep existing markers and skip cuts that already have one nearby.",
}


def mark_cuts(ctx):
    project = ctx.project
    starts = sorted({clip["start"] for clip in project["clips"]
                     if clip["track"] in ("V1", "V2") and not clip.get("hidden")
                     and not project["mix"].get(clip["track"], {}).get("off")})
    if not starts:
        ctx.notify("Add a visible video or still on V1 or V2 first.")
        return

    markers = project["markers"]
    existing = sorted(markers)
    added = []
    for start in starts:
        i = bisect_left(existing, start)
        if any(abs(start - t) < .05 for t in existing[max(0, i - 1):i + 1]):
            continue
        if not added or start - added[-1] >= .05:
            added.append(start)
    if added:
        markers.extend(added)
        markers.sort()
        ctx.notify(f"Added {len(added)} scene marker{'s' if len(added) != 1 else ''}.")
    else:
        ctx.notify("All visible picture clips already have markers.")


def register(api):
    api.command("mark-cuts", "Mark picture cuts", mark_cuts)
