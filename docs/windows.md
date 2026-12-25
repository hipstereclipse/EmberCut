# Embercut for Windows

[Download the x64 installer](https://github.com/hipstereclipse/EmberCut/releases/download/rooms-v2/Embercut-Setup-x64.exe) · [Download the matching source ZIP](https://github.com/hipstereclipse/EmberCut/archive/refs/tags/rooms-v2.zip) · [Editing guide](guide.md)

## First installation

Use Windows 10 or 11 x64. The single-file installer includes the editor, artwork, examples, Python and compiled renderers. If you downloaded the repository, choose **Extract All**, then run **Install-Embercut.exe** from the extracted root. This smaller installer reads the editor and artwork from the files beside it. Both install the same application under `%LOCALAPPDATA%\Programs\Embercut` for the current Windows account. You can close and delete the download folder once setup finishes.

The installers are unsigned. Open PowerShell in the download folder or extracted source folder. Run the command for your installer and compare the hash with the matching filename in [SHA256SUMS.txt](https://github.com/hipstereclipse/EmberCut/releases/download/rooms-v2/SHA256SUMS.txt) from the [same release](https://github.com/hipstereclipse/EmberCut/releases/tag/rooms-v2).

| Download | PowerShell command |
| --- | --- |
| Standalone installer | `Get-FileHash .\Embercut-Setup-x64.exe -Algorithm SHA256` |
| Installer inside the extracted ZIP | `Get-FileHash .\Install-Embercut.exe -Algorithm SHA256` |

Setup checks the sizes and SHA-256 hashes of downloads before unpacking them. It uses about 365 MB of runtime downloads, including Qt, NumPy, Requests and FFmpeg, plus 5.77 GB for the [four standard packs](setup.md#media-packs). The extra music option adds another 3.57 GB. Allow 10 GB free during standard installation or 14 GB with the full library. Allow additional space for projects and exports.

Select **Finish** to launch the editor. You can also use the Start menu, desktop shortcut or `%LOCALAPPDATA%\Programs\Embercut\Embercut.exe`. Press **Ctrl+O** to open an example in the installation's **WinterHearth** folder. Press **Ctrl+Shift+S** to save a copy under Documents. Keep personal projects and source media outside the installation folder.

The [3D room builder](../ROOMS.md) includes the **Draft · placement** renderer. For Cycles previews and final renders, install Blender 4.2 or later and restart Embercut. If Blender is outside its standard installation folder, set `EMBERCUT_BLENDER` to the full path of `blender.exe`.

## Offline setup

On an internet-connected computer, extract the repository and run the following command from its root with Python 3.11 or newer.

```text
python windows/build.py --offline-files
```

This fills the **downloads** folder with the exact packages listed in [dependencies.json](../windows/dependencies.json). You can also download the listed URLs by hand, keeping each filename. The Python ZIP is already inside both installers.

From the [media release](https://github.com/hipstereclipse/EmberCut/releases/tag/media-v1), place **rooms.zip**, **motion.zip** and **acoustic.zip** in the same **downloads** folder. For the extra music option, add **journeys.zip**, **concert.zip**, **sets.zip** and **atmospheres.zip**. Leave the archives intact.

Copy the extracted repository with **downloads** to the offline PC. Alternatively copy the single-file installer and put **downloads** beside it. Run setup normally. Setup uses local packages first and tries the network only for missing ones.

## Maintenance

- **Update** — Choose **Project → Check for updates…**, or close Embercut and open **Start → Embercut → Update Embercut**. Only changed files are downloaded, and each is verified first. The updater tests the new version and restores the previous one if it does not start. Edited examples are preserved. [Update a copy without this command](../README.md#update-embercut).
- **Add music** — Close Embercut, run the latest installer again and select **Additional music and atmospheres**. Setup checks existing media and fills missing packs.
- **Interrupted download** — Run setup again. Completed media files are checked and reused. An interrupted archive starts over. If a media file fails verification, move the changed file to a safe location before retrying.
- **Startup failure** — Look for `%LOCALAPPDATA%\Embercut\startup.log`. For setup errors check **Show details** and `%LOCALAPPDATA%\Programs\Embercut\setup-error.log`. Keep the installed executable, runtime and library together.
- **Remove** — Close Embercut and use **Settings → Apps → Installed apps → Embercut → Uninstall** or run **Uninstall.exe** in the installation folder. Installed media is removed. Projects that reference that media will need it again. Drafts and generated files in `%LOCALAPPDATA%\Embercut` stay in place.
- **Move projects** — Personal projects reference local media paths. Use **Replace source** to relink clips after changing machines or drives.

## Rebuild the Windows packages

On Linux, install Python 3.11+, MinGW-w64 x86-64 GCC with C++17, OpenMP and windres, and NSIS 3.11+ with the amd64 Unicode stubs and plugins. In the repository root run the following command.

```bash
python3 windows/build.py --standalone
```

The build verifies its Python and FFmpeg archives, compiles the GUI launcher, three frei0r plugins, live mixer, window compositor and 3D placement renderer, then creates **Install-Embercut.exe** in the repository and **windows/build/Embercut-Setup-x64.exe** for Releases. Rebuild after native changes or changes to the installed file list, including any new Python module. The installer only copies files named in that list, so a new module that is missing from it stops setup with `ModuleNotFoundError`. Before pushing any change to shared files, run `python3 windows/build.py --manifest` and commit **windows/release.json**. The full build does this too, and copies the compiled renderers to **windows/native**. Installed copies update from that list, so an outdated one makes their updates stop. The repository installer reads the listed source files at install time. The release installer embeds a snapshot. Keep its release tag aligned with the source revision.

[Windows installation checks](../.github/workflows/windows.yml) compare a fresh installation with the checkout and exercise the editor on a clean Windows runner. For a quick local check, run `Embercut.exe --smoke-test` from the installed folder. This opens a temporary studio, renders a short H.264/AAC video, a still and a 3D room, checks the model catalog, mixer and native plugins, then exits. A zero exit code indicates success.

The private runtime includes the [Python embeddable distribution](https://www.python.org/downloads/windows/) and keeps its license in `runtime\LICENSE.txt`. The installer downloads the pinned wheels from PyPI and the [Gyan full shared FFmpeg build](https://github.com/GyanD/codexffmpeg/releases/tag/9.1) directly. Their license files stay in the installed runtime and `windows\licenses`. See the separate [audio terms](../library/LICENSE.txt) and [grate credit](../library/props/credits.md).
