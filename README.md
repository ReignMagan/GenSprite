# GenSprite

GenSprite is an open-source pixel art and sprite generator for any game engine that imports PNGs. Create characters, terrain, props, and effects, then export individual sprites or animated sprite sheets. **GenSprite Studio** is the Windows desktop editor. **GenSprite MCP** lets coding assistants work with the same local assets through the Model Context Protocol.

[Download Studio for Windows x64](https://github.com/ReignMagan/GenSprite/releases/download/v1.3.0/GenSprite-Studio-Setup.exe) · [Release notes and checksum](https://github.com/ReignMagan/GenSprite/releases/tag/v1.3.0) · [MIT license](LICENSE)

| I want to… | Start here |
| --- | --- |
| Browse animated characters, terrain and props | [Sample gallery](#sample-gallery) |
| Try the editor without installing Python | [Make your first sprite](#make-your-first-sprite) |
| Turn two poses into a loop | [Animate the lantern](#animate-the-lantern) |
| Import the artwork into a game | [Use the sprites in your engine](#use-the-sprites-in-your-engine) |
| Build a map or compare a set of assets | [Review a world kit](#review-a-world-kit) |
| Use GenSprite from Codex or OpenCode | [Connect an MCP client](#connect-an-mcp-client) |
| Build, test, or contribute | [Run from source](#run-from-source) |

## Sample gallery

**Millbrook** is a small riverside village assembled in GenSprite from original pixel grids. The courier crosses the orchard road while a goose guards the bridge. The previews below are enlarged for readability. Follow the links for native files.

[![Two cottages, apple trees and a market path beside a river crossed by a timber bridge](docs/gallery/millbrook-preview.png)](docs/gallery/millbrook.png)

[Village scene · 256 × 160 PNG](docs/gallery/millbrook.png) · 16 columns by 10 rows on a 16 px grid

### Animated characters

| Orchard courier | Riverside goose |
| :---: | :---: |
| ![Red-hooded courier walking with a brown satchel](docs/gallery/courier-preview.gif) | ![White goose lifting and folding its wing](docs/gallery/goose-preview.gif) |
| 8 frames · 110 ms each | 6 frames · 1.16 s per loop |
| [24 × 24 GIF](docs/gallery/courier.gif) · [PNG strip](docs/gallery/courier.png) | [24 × 24 GIF](docs/gallery/goose.gif) · [PNG strip](docs/gallery/goose.png) |

Both strips run left to right in 24 × 24 cells. The goose holds its resting pose for 620 ms before the wing rises.

### Terrain and props

[![Sixteen tiles showing grass, wildflowers, paths, paving, river water, banks and village details](docs/gallery/terrain-preview.png)](docs/gallery/terrain.png)

**Try a tile.** Import the [terrain sheet](docs/gallery/terrain.png) at its original size. In **Tilesets**, set the cell size to **16**, offset and spacing to **0**, and tile ID to **9**. Choose **Inspect 3 x 3 repeat** to see the water. IDs run from 0 to 15 across two rows of eight. Use tiles 11 and 12 for the upper and lower riverbanks.

[![Cider barrel, wooden waypost, apple crate and brass lamp](docs/gallery/props-preview.png)](docs/gallery/props.png)

[Prop sheet](docs/gallery/props.png) · Four 16 × 16 sprites with 2 px outer margins and 4 px between sprites. Look for the apple crate by the blue-roofed cottage and the pair of lamps at the bridge.

## Make your first sprite

This walkthrough creates an 8 × 8 lantern from a small pixel grid. You can follow it offline without an account, an AI model, or a sample project.

### 1. Install Studio and open a folder

1. Download **GenSprite-Studio-Setup.exe** above and run it. The installer includes Python and Qt. It is unsigned, so Windows may show a publisher warning. To verify the download, run `Get-FileHash .\GenSprite-Studio-Setup.exe` in PowerShell and compare the hash with the release checksum.
2. Launch **GenSprite Studio** from the Start menu. Choose **Open folder** and select an empty folder such as `LanternDemo`.
3. Confirm that Studio can create `.gensprite`. This folder holds your artwork, history, project settings, and exports. Keep it with the project.

### 2. Draw the lantern

Open **Create**, select the **prop** family, enter `Brass lantern` as the subject, and set both canvas dimensions to **8**. Leave the optional palette field empty. To match the screenshot, name the style `LanternDemo` and click **Save style and brief**. Choose **Render pixel JSON**, paste the following drawing, and confirm.

```json
{
  "rows": [
    "...BB...",
    "..B..B..",
    ".BBBBBB.",
    "..BYYB..",
    "..BYWB..",
    "..BWWB..",
    ".BBBBBB.",
    "..B..B.."
  ],
  "palette": {
    "B": "#86502D",
    "Y": "#FFAF38",
    "W": "#FFF2AD"
  }
}
```

Each character is one pixel. A dot leaves the pixel transparent. You should see a brown frame with a yellow flame and a pale center. Scroll over the canvas to zoom in, or choose **1x** to judge its size in a game.

![Studio Create view with the prop family, 8 by 8 dimensions, and rendered brass lantern on a checkerboard](docs/tutorial/create.png)

**Already have artwork?** Choose **Import PNG** or drop a PNG into Studio. Keep the original grid for native pixel art. For larger images, preview the size, padding, palette, and transparency before applying. Studio preserves the source.

### 3. Make a second version

1. Select the lantern in **Library**, then open **Edit** and choose the pencil. Set the color to `#FFF2AD`.
2. Turn on **Grid** and zoom in. Paint the yellow pixel immediately left of the pale center. The footer should read `x 3  y 4` when you hover there. Try **Undo** and **Redo**.

   ![Edit view after painting pixel 3, 4 with the pencil. The pale center now fills a two-by-two square.](docs/tutorial/edit.png)

3. Choose **Apply as revision**. In **Library**, choose **Compare with parent** to see the change beside the original.
4. Choose **Save project**. Both versions remain available. **Restore parent as revision** creates another revision if you want to go back.

![Studio Library comparing the original lantern on the left with its brighter revision on the right](docs/tutorial/compare.png)

### 4. Export and check the result

Open **Export**, choose **Selected revision** and **generic**, then click **Export package**. Click **Reveal folder** and look inside `sources/<asset-id>/` for `sprite.png`. Open it and check that the image is 8 × 8 with transparent corners.

Compare your export with the samples below. Both previews are enlarged 16 times. Click either one to open the original 8 x 8 PNG.

| Original | Brighter revision |
| :---: | :---: |
| [![Lantern with an L-shaped pale flame](docs/tutorial/lantern-16x.png)](docs/tutorial/lantern.png) | [![Lantern with a square pale flame](docs/tutorial/lantern-bright-16x.png)](docs/tutorial/lantern-bright.png) |

Each export gets its own directory under `.gensprite/exports/`. Keep `import.json` with the artwork for layout information. Use `package.zip` to move the complete package.

## Animate the lantern

1. Select the original lantern in **Library**. Open **Animation** and click **Append selected revision**.
2. Select the brighter revision in **Library**, return to **Animation**, and append it too. Use **Earlier** and **Later** to reorder frames.
3. Select each frame in the strip and set its duration. Try **300 ms** for the original and **120 ms** for the brighter version.
4. Enable **Loop** and click **Play**. The flame should flicker while the frame stays still. Use **Onion skin** to compare positions.
5. Name the clip `flicker`, choose **Save clip**, then **Save project** to retain the working strip.

   ![Studio Animation view with Loop enabled and the 120 ms second frame selected beside the 300 ms first frame](docs/tutorial/animation.png)

6. In **Export**, choose **Saved clip** and **generic**, then click **Export package**. Use **Reveal folder** to find the sprite sheet, numbered PNGs, and `import.json`.

[Open the exported 8 x 8 flicker GIF](docs/tutorial/flicker.gif) to compare the timing. Each loop takes 420 ms. Only the flame should change.

Use equal-sized poses and colors from the first frame’s palette. A clip supports 1–16 frames. Durations range from 10 to 10,000 ms in steps of 10. Set the pivot relative to the top-left corner. Ground line, direction, and frame notes help document the motion.

## Use the sprites in your engine

For a still sprite, import the PNG as a texture and choose nearest-neighbor filtering to keep the pixels sharp. For the lantern animation, use these settings in your engine's animation editor.

| Setting | Lantern example |
| --- | --- |
| Frame size | 8 × 8 pixels |
| Layout | Two frames, left to right, no spacing |
| Timing | 300 ms for the original, 120 ms for the brighter revision |
| Playback | Loop every 420 ms |

If your editor accepts individual images, import the numbered PNGs in order. If you write your own loader, find the entry in `import.json` whose `asset_id` matches `primary_asset_id`. Its `image` points to the sheet. Each frame provides a `rect`, a `file`, and a `duration_ms`. Frame rectangles and pivots use the top-left corner as the origin.

The generic export works without an engine plugin. See [export options](docs/compatibility.md) for optional loaders and integration details.

## Review a world kit

| Task | Try this in Studio |
| --- | --- |
| Reuse a visual style | In **Create**, name the style, set the camera, dimensions, lighting, and palette, then **Save style and brief**. Use **Recall** with a new subject. |
| Check a repeating tile | In **Tilesets**, set the cell size, offset, spacing, and zero-based tile ID. Choose **Inspect 3 x 3 repeat** and **Compare touching edges**. Compare only edges intended to join. |
| Test a room layout | Choose **Paint in scene**, select a layer, and place tiles or props. **Save scene** keeps the layout. **Export patch** writes a portable snapshot you can reopen with **View snapshot**. |
| Compare UI or effects | In **Pack review**, choose a role and **Add selected revision**. Compare Normal, Selected, and Disabled states or preview an effect on light and dark backgrounds. |
| Preview parallax | Add Background and Foreground members with different scroll speeds. Enable wrapping only on seamless layers. Select **Parallax** and move the camera slider. |
| Publish a collection | **Review all** checks up to 16 members. Inspect the results, then use **Approve / reset** and **Publish approved**. Replacing a member resets its approval. Save the project to keep the set. |

**Canvas shortcuts** — Drag with Space or the middle mouse button to pan. Scroll to zoom. Press `1` for native pixels, `F` to fit, `G` for the grid, and `Ctrl+I` for the inspector. Use `Ctrl+Z` and `Ctrl+Shift+Z` for undo and redo, and `Ctrl+S` to save.

## Connect an MCP client

Studio works independently. For agent access, install the MCP server from a checkout with Git, Python 3.11 or later, and [uv](https://docs.astral.sh/uv/).

```sh
git clone https://github.com/ReignMagan/GenSprite.git
cd GenSprite
uv sync --locked
```

The client launches the server over stdio. Use the executable in the checkout’s virtual environment. On Windows this is `.venv\Scripts\gensprite-mcp.exe`. Replace the example paths below with your own.

> **One writer per project.** Before connecting to the same folder, use **Connections → Release project** in Studio. Stop the MCP server before reopening that project in Studio. Back up the whole `.gensprite` folder with the writer closed.

### Codex

Merge this block into your game project’s `.codex/config.toml` and reopen the project.

```toml
[mcp_servers.gensprite]
command = 'C:\GenSprite\.venv\Scripts\gensprite-mcp.exe'
args = ["--output-dir", "C:/Games/LanternDemo/.gensprite"]
```

### OpenCode

Merge the `gensprite` entry into your project’s `opencode.json`. Keep any other servers you already use.

```json
{
  "mcp": {
    "gensprite": {
      "type": "local",
      "command": ["C:/GenSprite/.venv/Scripts/gensprite-mcp.exe", "--output-dir", "C:/Games/LanternDemo/.gensprite"],
      "enabled": true
    }
  }
}
```

For clients using `mcpServers`, see the [JSON example](examples/mcp-config.json). A relative store path resolves from the server’s working directory. The server checks `--output-dir`, then `GENSPRITE_OUTPUT_DIR`, then defaults to `./assets`.

### Try a first request

Copy the lantern JSON above into your assistant along with this request.

> Use GenSprite to create the lantern with `create_pixel_art`. Pass the rows and palette above with the description “Brass lantern” and `asset_type` set to `prop`. Save the returned asset ID, run `validate_sprite` and `review_asset`, show me the review board, and export a generic package. Return the ID and folder path.

The assistant can also supply PNGs or authored poses. GenSprite includes no image model. Check `list_generation_models` for client sampling support. Sampling can send prompts and reference images to the client’s provider. Use local drawing or PNG import to keep the artwork on your device.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| The project is busy | Close the other writer. The OS releases ownership on exit. Leave `.writer.lock` in place. Use **View snapshot** for read-only inspection. |
| Studio and the assistant show different assets | Compare the store path in **Connections** with the client’s absolute `--output-dir`. Reopen the same project after the other writer exits. |
| An import fails | Use a PNG up to 4 MiB and 4096 pixels per side for preparation. Native sprites use 8–256 pixels per side, 1–32 RGB colors, and binary alpha. |
| An export looks unchanged | Apply your edit as a revision or save the clip first. Confirm the selection in **Export**. |
| A job was interrupted | Check recent jobs in **Connections**, then inspect the library and output folders before retrying. Studio does not automatically replay writes. |

## Run from source

From the repository root, run these commands in PowerShell to start the desktop app.

```powershell
uv sync --locked --extra studio
.\.venv\Scripts\gensprite-studio.exe
```

Keep `--extra studio` when syncing this environment. A plain sync can remove optional Qt packages. For a headless server, run `uv run --locked gensprite-mcp --output-dir .gensprite` and let an MCP client handle stdio.

### Contribute a change

1. Fork the repository, clone your fork, and create a branch with `git switch -c my-change`.
2. Shared operations live in [src/gensprite_mcp](src/gensprite_mcp/). Add a regression test in [tests](tests/) using a temporary project.
3. Run the checks below. See the [deployment guide](docs/deployment.md) for optional runtime checks.
4. Open a pull request with reproduction steps, the expected behavior, and your test results. Keep generated artwork, installers, and project stores out of the commit.

```sh
uv run --locked --extra studio python scripts/release_check.py
uv build
```

The release check runs pytest, Ruff, and an isolated MCP session. For a headless checkout, omit `--extra studio`. See [deployment and Windows builds](docs/deployment.md), [tool and engine compatibility](docs/compatibility.md), and [processing benchmarks](docs/performance.md).

## License

GenSprite is open source under the [MIT License](LICENSE). Third-party components retain their respective licenses. See the [Qt license texts](licenses/) and the notices included with Studio.
