# Embercut sound library

The [default installation](../README.md#install-on-linux) includes 126 sounds, including all ten fire recordings and six songs. Run `python3 fetch_media.py --all` from the repository root and restart Embercut to add the four music collections.

With all packs installed, **Sounds** contains **182 items** with **16 hours, 23 minutes and 15 seconds** of audio. The [release catalog](index.json) includes ten fireplace loops, 62 music selections, 49 synthesized wind and ambience loops, and 61 short effects. Playback works offline.

| Collection | Items | Playing time | Source |
| --- | ---: | ---: | --- |
| Fire · Close to the Fire | 1 | 4m 00s | [La Sonothèque recordings](recordings/close-up.json) |
| Fire · Remasters | 3 | 18m 24s | [Alternate mixes](recordings/remasters.json) |
| Fire · Original mixes | 6 | 35m 12s | [Freesound recordings](recordings/index.json) |
| Music · Fireside Ballads | 6 | 42m 35s | [Embercut Originals](ballads/index.json) |
| Music · Journeys | 20 | 4h 42m 05s | [Free Music Archive tracks](journeys/index.json) |
| Music · Concert | 14 | 2h 05m 25s | [Musopen performances](concert/index.json) |
| Music · Themed sets | 6 | 1h 01m 23s | [Free Music Archive sets](sets/index.json) |
| Music · Atmospheres | 16 | 5h 59m 27s | [HoliznaCC0 ambient tracks](atmospheres/index.json) |
| Wind | 8 | 8m 32s | [Embercut Originals](originals.json) |
| Ambience | 41 | 43m 44s | [Originals](originals.json) and [Soundscapes](soundscapes/index.json) |
| Effects | 61 | 2m 28s | [Originals](originals.json) and [Soundscapes](soundscapes/index.json) |

Music alone runs **14h 30m 55s**. Times are rounded to the nearest second, before any playlist overlaps or repeats. Each themed set counts as one item.

The catalog audio occupies about **5.10 GB** (4.75 GiB). All files are stereo. There are 140 24-bit FLACs, six 16-bit fire FLACs and 36 original MP3s. The editor mixes 44.1 and 48 kHz sources at 48 kHz. The six Freesound loops and themed sets were edited from MP3s and saved as FLAC to avoid another lossy encode. Three alternate mixes use those fire loops as their source. **Close to the Fire** comes from 24-bit WAVs. These figures exclude the archive, visual assets and any playlists you create.

## Choose a fireplace

In **Sounds → Fire**, click the flame icon to audition any of the ten loops. The four options at the top add 22m 24s to the original six for a total of **57m 36s**. Select a built-in fire on an audio lane, then use **Inspector → Fire sound** to switch recordings. Your clip keeps its position, length, fades, volume and EQ. New winter chambers use Quiet Hearth and new alpine cabins use Cabin Embers. Saved scenes keep their existing sound.

| Loop | Length | What to listen for |
| --- | ---: | --- |
| Quiet Hearth | 8:00 | Aachen Fireside with reduced room hum and softer sparks |
| Close to the Fire | 4:00 | Two close stereo recordings of burning logs, with the loudest snaps softened |
| Cabin Embers | 4:48 | The binaural crackle of Log Cabin Fire with less low rumble |
| Rolling Flame | 5:36 | Brick Hearth with two high whistles removed and a gentler bass resonance |

## Choose a full song

In **Sounds → Music**, search for `ballads` or `journeys` to browse the two new collections. All 26 tracks can be placed individually. Together they add 5 hours, 24 minutes and 40 seconds of music.

| For a scene with | Try | Length |
| --- | --- | ---: |
| A quiet tavern | The Last Ferry · Celtic flute and lute | 6:06 |
| An empty café | After Closing Time · Lo-fi jazz | 6:40 |
| Snow outside the window | Snow Under the Eaves · Solo piano | 7:16 |
| A winter market | The Solstice Fair · Celesta waltz | 6:28 |
| A seaside evening | Harbor Lights · Bossa nova guitar | 6:59 |
| Distant stars | Northern Signal · Downtempo synth | 9:06 |
| A long landscape shot | Swan ride · TRG Banks | 17:04 |
| A slow journey | Inversions - Part 2 · TRG Banks | 20:34 |
| An experimental rock backdrop | Unraveling Chords · Monplaisir | 30:43 |

For individual sounds, search `soundscapes` to find the purring **Ginger Cat**, the **Night Watch** owls, **Castle Kitchen**, hoofbeats, a thunderclap and more.

## Mix a winter castle scene

1. Add the picture first. Choose **Sounds → Fire** and add **Quiet Hearth** on A1. Its eight-minute loop fills the remaining picture. If the scene already has a fireplace sound, replace or mute it before adding another.
2. Add **Through the Shutters** on A2 for wind outside the windows. Start the wind lane around 30% of the fire lane's gain, then listen for a gentle draft beneath the crackle. Try **Snowdrift** for a softer sound.
3. For music on A3, try **Hearthside Carols** for Christmas piano and beats, **Across the Glen** for medieval folk, or **Borodin — Nocturne** for a slower string quartet. For a quiet overnight mix, try **DreamScape** or leave just the fire and wind. Start the music lane around 25% and check the loudest passage before exporting.

Select any sound on the timeline to set **Inspector → Clip volume** (0–200%) or mute it. **Mixer → Clips** shows a separate slider and percentage field for every placement, including copies of one file and clips sharing a lane. The clip number and start time identify each one. Right-click overlapping clips to select a covered clip. Use **Mixer → Lanes** to balance whole lanes. Adding a Fire, Wind or Ambience clip over an existing picture fits it to the remaining picture length. Effects play once by default. Adding a single Music item with **+** places the complete selection and can extend the picture.

## Shape one clip’s sound

Open **EQ** next to the volume in **Inspector** or **Mixer → Clips**. Press play under **Solo preview** to listen to this clip alone. Try **Soft crackle** for fewer sharp snaps, **Reduce rumble** for less bass, or **Clear sparks** for extra definition. Adjust any of the seven bands between −12 and +12 dB. Double-click a fader to return that band to zero. Check **Bypass EQ** to compare the untreated sound while keeping the curve, or use **Reset all** to return to flat. Choose **Apply EQ** to save the change or **Cancel** to discard it.

The preview uses the clip’s volume and the monitor volume. The full timeline also includes lane settings, any linked fire schedule and the other clips. EQ applies independently to each copy, including the audio in a video clip.

## Find and arrange music

Search **Sounds** by collection, title, album, artist, composer, mood or genre. Try `Christmas`, `classical` or `meditation`. Choose **Music** to filter by style and mood. Use **Sort by → Longest** to find long recordings first. Click the colored icon to audition a sound, then click or drag the preview slider to sample another section. Star a sound to keep it in **Favorites**. Right-click a row for **Recording details** and **Copy details**.

Open **Arrange music** or press **Ctrl+Shift+M** to build or reopen the music queue.

- **Suggested scores** lists complete arrangements that you can play with the installed recordings. A standard installation has three scores. Installing all four extra music collections brings the total to 21. If you already have additional local recordings listed in [score_tracks.json](score_tracks.json), the editor also recognizes those files without downloading them.
- Select a score to preview its tracks. Choose **Use score** to put an editable copy in the queue. **Append** keeps your current mix and crossfade. **Replace queue** uses the new score’s settings. **Restore queue** recovers the draft from before the last score change or clear.
- Choose **Individual songs** to search the library and imported audio. Click **+** to enqueue, drag to reorder, double-click a queued title to hear it, or use **Shuffle** and the trash button.
- Select a queued song to set **Song volume** (0–200%) and **EQ**. Each song’s EQ is applied before the crossfade. The finished queue clip can have its own EQ as well. Use the play button beside the slider to check it. Two copies of a song can have different levels. The levels follow the songs when reordered. Choose **Apply to timeline** after editing.
- Choose a lane and a **Crossfade** from 0 to 12 seconds. The default is 2 seconds. The overlap also joins the last song to the first and is capped at 40% of the shortest item. Check **One cycle** for the actual playing time after overlaps.
- Leave **Extend picture to include every song** on to fit at least one full pass. Enable **End on a complete music cycle** to round up to a whole number of passes. For a fixed picture length, turn extension off. The queue repeats or stops partway through a cycle as needed. Check **On timeline** before applying, especially near the 12-hour limit.
- Use **Mix** to set the volume of the whole queue. Choose **Credits…** to review and copy a timestamped list of songs for your video description. Check the names, sources and permissions for imported music before publishing.
- **Apply to timeline** writes one cycle as a local 24-bit FLAC and places the queue as a clip. Keep the source files available for later changes. A long queue needs extra disk space.

## How levels work

The [catalog builder](catalogue.py) calculates a linear gain called `level` for each unmodified MP3 in Atmospheres and Journeys. It aims for −20 LUFS while keeping measured sample peaks at or below −2 dBFS. Other catalog entries use a multiplier of 1. This preserves the MP3s and leaves the dynamics of the performances intact.

| Action | Gain applied |
| --- | --- |
| Audition | Monitor volume × `level` × song volume (when auditioning a queue entry), capped at 100% output. |
| Place a library item directly | Initial clip volume is 60% × `level`. |
| Build a music queue | Each source gets its own `level` × song volume before crossfading and peak limiting. Saved queues without per-song settings use 100% for each song. A new manual queue starts at 60% clip volume. Each suggested score has its own starting level. Reopening a queue keeps the saved mix. |

Preview and export multiply the clip volume by its lane level, up to 200% combined. The monitor volume below the viewer only changes playback. Adjusting a clip during playback restarts the mix from the current frame when you release the slider. The [concert notes](concert/README.md) list the loudness and peaks of each performance.

## Sources, credits and reuse

Keep the manifest entries for the recordings you publish. They identify the artists, source pages and processing. The [audio license](LICENSE.txt) distinguishes the project’s own material from outside recordings. Automated platform claims remain possible.

- **Journeys.** The [individual credits](journeys/index.json) link to the Free Music Archive track pages for [TRG Banks](https://freemusicarchive.org/music/TRG_Banks/), [G. H. Everetts](https://freemusicarchive.org/music/g-h-everetts/in-kroea/) and [Monplaisir](https://freemusicarchive.org/music/Monplaisir/). Each page lists [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). The MP3s match the SHA-256 checksums from [SoundSafari](https://huggingface.co/datasets/SoundSafari/Public-Domain-Music). The manifest includes source links, checksums, decoded durations, loudness and sample peaks.
- **Recorded fires.** The six [recording credits](recordings/index.json) link to [visionear](https://freesound.org/people/visionear/sounds/501417/), [yfjesse](https://freesound.org/people/yfjesse/sounds/734248/), [uniuniversal](https://freesound.org/people/uniuniversal/sounds/620007/), [kkswinso](https://freesound.org/people/kkswinso/sounds/187300/), [petebuchwald](https://freesound.org/people/petebuchwald/sounds/496130/) and [courter](https://freesound.org/people/courter/sounds/447818/) on Freesound. These [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) recordings were trimmed, filtered, balanced and crossfaded into loops. The [three remasters](recordings/remasters.json) retain the same recording credits and describe the adjustments to each loop.
- **Close to the Fire.** Joseph Sardin recorded [Feu de cheminée #4](https://lasonotheque.org/feu-de-cheminee-4-s2856.html) and [Feu de cheminée #3](https://lasonotheque.org/feu-de-cheminee-3-s2855.html) for La Sonothèque under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). The [source manifest](recordings/close-up.json) includes both WAV checksums and the loudness and true peak of the finished loop.
- **Themed sets.** The [track lists](sets/index.json) credit all 19 source pieces and document gain adjustments. The [assembly script](sets/assemble.py) joins them with two-second overlaps. The [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) albums are HoliznaCC0’s [A Lo-Fi Christmas Special](https://freemusicarchive.org/music/holiznacc0/a-lo-fi-christmas-special/), [Lo-fi And Chill](https://freemusicarchive.org/music/holiznacc0/lo-fi-and-chill/) and [A Synth Wave Christmas Special](https://freemusicarchive.org/music/holiznacc0/a-synth-wave-christmas-special/), plus Maarten Schellekens’ [PUBLIC DOMAIN](https://freemusicarchive.org/music/maarten-schellekens/public-domain-1/).
- **Atmospheres.** HoliznaCC0’s [Space – Sleep – Meditation](https://freemusicarchive.org/music/holiznacc0/space-sleep-meditation/) comes from the Free Music Archive under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). The [manifest](atmospheres/index.json) includes individual credits, checksums and file links for the 256 or 320 kbps MP3s distributed by [SoundSafari](https://huggingface.co/datasets/SoundSafari/Public-Domain-Music).
- **Concert.** [Musopen’s project announcement](https://musopen.org/blog/musopen-kickstarter-project-1-complete/) describes the live recordings by the Czech National Symphony Orchestra, Musopen String Quartet, Shelley Katz and Paul Pitman. The [lossless release](https://archive.org/details/musopen-lossless-dvd) carries the [Public Domain Mark 1.0](https://creativecommons.org/publicdomain/mark/1.0/). The mark identifies public-domain status, which can vary by jurisdiction. See the [performer and work credits](concert/README.md) and [file sources](concert/index.json).
- **Embercut Originals.** The [original catalog](originals.json), [Fireside Ballads](ballads/index.json) and [Soundscapes](soundscapes/index.json) identify the synthesized sounds covered by the [royalty-free grant](LICENSE.txt), including commercial use and monetized video. Credit is optional under that grant.

## Original archive and maintenance

The original catalog contains 140 synthesized files totaling 1h 31m 12s. Its 98 wind, ambience and effects files remain in **Sounds**. The ten earlier fire loops in `fire/` and 32 earlier music loops in `music/` stay on disk for older projects. These 42 archived files add 42m 16s and about 427 MB. Use **Import media** to bring one into a new project. Counting shared files just once, the release and archive together contain 224 audio files using about 5.53 GB.

The [source directory](source/) contains the synthesis code and scores for the originals. From this directory, `python3 source/render.py` recreates missing originals and writes `originals.json`. Run `python3 source/verify.py` to check those files. These tools require Python 3, NumPy, FFmpeg and FFprobe. Rendering also uses a C++17 compiler named `c++`.

Run `python3 ballads/render.py` to render missing songs from the [original scores](ballads/scores.py). Run `python3 soundscapes/render_sounds.py` to render and verify the five new loops and seven effects. Both tools use the original synthesis toolkit.

From the library directory, run `python3 recordings/remaster.py` to rebuild the [three remasters](recordings/remaster.py) from the original installed FLACs. Each filter processes the last three seconds of the loop before the first sample so the tone stays consistent across the join. The renderer applies a fixed gain and checks the sample count, loudness, true peak and loop boundary.

To rebuild **Close to the Fire**, save the two 24-bit WAVs linked above as `fireplace-4.wav` and `fireplace-3.wav` in one folder. Run `python3 recordings/near_fire.py /path/to/folder`. The [renderer](recordings/near_fire.py) verifies both source checksums, removes overloaded pops, controls short peaks across both channels and joins the two takes with six-second crossfades.

To rebuild the searchable [release catalog](index.json) from the installed manifests, run `python3 catalogue.py`. Keep the collection folders and their manifests in place. The catalog builder checks local file paths and does not download missing media.
