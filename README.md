# GenSprite Studio and MCP

GenSprite is a local pixel-art toolkit with an optional Qt desktop workspace and a stdio MCP server. Author native pixel rows, import
PNGs, make immutable edits, assemble poses, and export engine-independent packages.
The server runs over stdio. Local processing works offline. Optional MCP sampling
uses the connected client's model and may send prompts and reference images to its
provider. GenSprite includes no image model or provider credentials.

## Studio for Windows

Run `dist\GenSprite-Studio-Setup.exe` on Windows x64 for the offline desktop app.
The installer includes Python and Qt. It verifies startup and a temporary project
before switching the Start menu shortcut. The separate `GenSprite-Setup.exe`
configures MCP clients. See [installation and rollback](docs/deployment.md#studio-on-windows).

For development with Python 3.11+ and uv, install the optional desktop dependencies from the checkout.
Run the second command once or open the generated launcher directly in Explorer.

```powershell
uv sync --locked --extra studio
.venv\Scripts\gensprite-studio.exe
```

For a wheel install, use the `studio` extra. The existing Windows Setup connects
Codex or OpenCode to MCP. Studio is a separate Python application. Headless installs
do not need Qt. Running a plain `uv sync` can remove optional packages, so include
`--extra studio` when maintaining this environment.

1. **Open folder** selects a project containing `.gensprite`. Confirm before creating
   a new store. **Connections** releases ownership. Only one updated Studio or MCP
   process can own a store. Stop older versions first. A persistent `.writer.lock`
   file is normal. The OS releases the lock when the process exits.
2. **Import PNG** or drop a file. Select the family and keep exact pixels or preview a prepared
   copy with padding, size, color count and alpha cutoff. The original is preserved.
   The library shows up to 200 recent validated revisions. Select one to edit.
3. **Create** saves a named style and a family-specific brief. Pin a reference to
   compare it with another selection. Copy the brief to an authoring client.
   Recall restores style defaults while keeping the current subject and family.
   Render pixel JSON accepts a single authored drawing matching the brief size,
   e.g. eight rows of eight characters and a palette mapping symbols to hex colors.
   A dot represents transparency. No provider is called or charged.
4. **Edit** supports pencil, eraser, picker, fill, horizontal flip, rectangular crop
   and palette remapping. Apply saves a new revision. Same-size edits update
   unpinned placements. Crops leave existing scene references unchanged.
5. **Tilesets** uses zero-based row-major IDs with a common X/Y offset and spacing.
   Inspect a 3x3 repeat before painting. Only compare edges intended to join.
   **Scene review** paints tiles or whole sprites in seven layers on a 12 by 8 patch.
   Save the project to persist placements. Export patch writes a fresh scene folder,
   reopens the mapping and reconstructs the patch. **View snapshot** works read-only,
   including while another process owns the live store. Visibility toggles affect
   preview only. Snapshots contain every layer.
6. **Animation** appends saved revisions in order. The first defines the master,
   canvas, default pivot and allowed palette. Reorder frames, set durations, loop,
   pivot X/Y, ground Y, direction and per-frame event notes. Coordinates start
   at the upper left. Ground and notes are metadata. Preview light/dark, onion
   skin or repeated tiles, then save the clip. Save project to preserve the draft
   strip of revision IDs. Template clips can be viewed but need saved poses to edit.
7. **Export** writes a new generic or Godot package for a saved revision or clip
   under `.gensprite/exports`. Publish selected master updates the local gallery.
   Check game-engine imports separately.

Drag with Space or the middle button to pan. Wheel zooms around the cursor.
Use 1 for native device pixels, F for fit, G for grid, Ctrl+Z and Ctrl+Shift+Z
for pixel undo and redo, Ctrl+S to save and Ctrl+I for the inspector.
**Pack review** holds up to 16 saved revisions. Choose a role and layer settings
before adding or replacing a member. UI states are sorted Normal, Selected,
Disabled. The first background defines the parallax viewport. Camera offset
moves layers by their percentage speed and only checked layers wrap horizontally.
Review all runs the shared pixel checks. Hover over entries for observations.
Approval is manual. Replacing an entry clears only that approval. Publish approved
adds those masters and related clips to the existing gallery.

Save project keeps the scene, up to 32 styles, the pack and one draft strip.
Connections shows recent jobs and errors. Cancel review stops between members.
After interruption, check the library and output folders before retrying.
Studio never automatically repeats a write.
Back up the store before moving projects, including `studio.json`.

## Install MCP

Use Python 3.11 or later. From a checkout with uv installed, run the following.

```sh
uv sync --locked
uv run --locked gensprite-mcp --output-dir .gensprite
```

The second command waits for protocol input. For normal use, let the MCP client
launch the process. Alternatively, install from the repository root with
`python -m pip install .` in a virtual environment. Both `gensprite-mcp`
and `python -m gensprite_mcp` start the server.

See [deployment](docs/deployment.md) for wheel installation, Windows Setup, Docker,
client configuration, updates, and backup procedures. Build artifacts are local and
are excluded from Git. Rebuild and reconnect installed clients after source changes.

## Connect a client

For clients that use `mcpServers`, put the installed executable on the client's PATH
or use its absolute path. Set the working directory to your project or supply an
absolute output directory.

```json
{
  "mcpServers": {
    "gensprite": {
      "command": "gensprite-mcp",
      "args": ["--output-dir", ".gensprite"]
    }
  }
}
```

The checkout includes an [OpenCode configuration](opencode.json) using uv and
[portable client examples](examples/). For Codex, merge the following entry into
the project's `.codex/config.toml` and reopen the project.

```toml
[mcp_servers.gensprite]
command = "gensprite-mcp"
args = ["--output-dir", ".gensprite"]
```

The store location follows `--output-dir`, then `GENSPRITE_OUTPUT_DIR`, then
`./assets` relative to the process working directory. Use a writable directory outside
the installed package. Run one server per store. Stop the server and back up the
whole store before migrating it. Existing IDs refer to immutable files and the
catalog holds organization data. Keep the same store path when updating.

## Create and export a sprite

Discover tools through MCP. Call `create_pixel_art` with these arguments.

```json
{
  "description": "Green marker",
  "rows": ["........", "........", "........", "...XX...", "...XX...", "........", "........", "........"],
  "palette": {"X": "#00FF00"}
}
```

A dot is transparent. Save the returned `asset_id`. Pass it to `validate_sprite`
and `review_asset`. Call `export_asset` with that ID and `target` set to `generic`
to get the package and ZIP paths. Request a review board only when you need the image.
Technical validation checks the files and their metadata. The author judges visual quality.

For motion, create another pose with the same canvas and palette. Call
`assemble_animation` with a `request` object containing the master `asset_id`,
a lowercase `name`, ordered `frame_asset_ids`, matching `durations_ms` such as
`[80, 120]`, and `loop`. Validate or export the resulting `animation_id`.
GIF previews repeat for inspection. The manifest records playback intent.

## Tools and limits

| Workflow | Entry points and behavior |
| --- | --- |
| Generation | `sprite_art_brief` accepts optional style, perspective and palette. Use `generate_game_art` with supplied artwork or client sampling. `create_sprite` retains the heart and knight presets. |
| Preparation | `import_asset` preserves native PNGs. `prepare_sprite` fits an image up to 4096 pixels per side with nearest-neighbor sampling, matte and alpha controls. PNG input is limited to 4 MiB. |
| Editing | `edit_sprite`, `refine_sprite`, `remove_background`, `auto_slice_asset` and `rollback_asset` create new assets. Alpha reprocessing uses the preserved import and can undo spatial edits. |
| Animation | `animate_game_art`, `assemble_animation` and `build_spritesheet` accept authored poses. `generate_animation` supports idle and attack for the unchanged knight preset. |
| Organization | Projects, collections, private presets, revision history, tilesets, UI kits and durable jobs. Poll `check_job_status` for asynchronous results. |
| Delivery | `build_asset_library` publishes selected masters and animations as named copies with a local gallery. Export supports generic, Canvas, Phaser, PixiJS, Flame, Godot, Unity and LibGDX targets. `integrate_asset` requires explicit execution and refuses overwrites. |

Native canvases are 8–256 pixels per side with 1–32 distinct RGB colors and binary
alpha. Animations contain 1–16 frames with durations of 10–10,000 ms in multiples
of 10. The [workflow reference](docs/compatibility.md) covers the 68 tools, local
file URLs, sampling, and engine-specific limitations.

## Development

```sh
uv sync --locked
uv run --locked python scripts/release_check.py
uv build
```

The release check runs pytest with warnings as errors, Ruff and a real stdio workflow
in a temporary store. It verifies tool discovery, preparation, animation, exported
pixels and timing, review boards, and library publication. See the
[processing benchmark](docs/performance.md) for isolated measurements.

The Python API under `src/gensprite_mcp` supports direct use of `PixelDrawing`,
`AssetStore` and pixel transforms without starting MCP. Preset geometry and motion
sequences live in `presets.json`. Client transport starts in `server.py`.

## License

GenSprite is open source under the [MIT License](LICENSE).
Third-party components retain their respective licenses. See the
[Qt license texts](licenses/) and the notices included with Studio.
