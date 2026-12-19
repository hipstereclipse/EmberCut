# Wind-driven props

Each MOV contains one six-second loop with 144 frames of straight-alpha animation at 24 fps. The codec is QuickTime Animation (qtrle, ARGB). Each corresponding PNG is the first frame of its MOV. The calm and gust variants share frame zero and the same canvas, so the editor can switch them at loop boundaries without repositioning the prop.

The two fabrics are pinned pleated meshes simulated with position-based dynamics. Structural, shear and bending constraints maintain the original weave while wind and gravity move the fabric. The vase and basket stay on their contact shadows. Stems, branches and decorations are driven by damped angular springs, with different masses and delays. Each solver settles for two full periods before rendering. A depth buffer, moving surface normals, linear-light shading and supersampled premultiplied edge filtering preserve soft boundaries in the transparent movies.

Run `./render.sh` to rebuild all pairs, or pass selected names such as `./render.sh curtain flowers`. The script requires a C++17 compiler, FFmpeg and the four original transparent cutouts in `../props/source/`. It checks identical first frames before replacing each pair.

Run `python3 verify.py` to check metadata, first-frame PNG equality, visible clipping and motion across each loop boundary.
