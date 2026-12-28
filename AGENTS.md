# GenSprite · Repository instructions for Studio, MCP and game art

GenSprite is a local pixel art toolkit for building cohesive 2D game worlds. Studio is the desktop workspace. MCP exposes reusable operations to coding agents. Both should use the same processing, asset history, validation and export behavior.

## Choose the scope of each task

- **Create or edit art.** Follow the game art workflow and relevant asset checks. Save requested outputs in the chosen project. Leave source code untouched unless a development task is also requested.
- **Improve Studio.** Inspect the current desktop implementation, apply the workspace requirements and verify the user journey. Use the roadmap to prioritize broad work. A narrow fix stays narrow.
- **Improve MCP or shared services.** Trace the public operation, reproduce the issue, implement the fix and test affected clients. Changes shared with Studio require a desktop check where applicable.
- **Review or plan.** Report findings or supply the requested plan. Do not silently start implementing the roadmap.

These instructions describe product goals and acceptance criteria. Verify what the checkout actually supports before advertising capabilities. Preserve existing user work. Keep the tool independent of any game, engine, art style or model provider.

## Product goal

Terrain, maps, architecture, props, backgrounds, characters, creatures, items, interface art and effects are first-class asset types. Choose the workflow by how the asset is used in play. Never route all requests through a character template.

Make it easy to create original, expressive pixel art that reads at gameplay size, keeps its identity in motion, and survives export. Use SpriteCook as a comparison for creative range and workflow convenience. Claim parity or superiority only with a documented comparison.

The local MCP server communicates over stdio. The connected client supplies authored pixels, images or poses. Sampling depends on client support. Check the installed schemas and capabilities before choosing a path. A prompt, successful tool call or correctly sized PNG alone cannot establish visual quality.

## When producing game art

### 1. Define the brief before drawing

- Identify the asset family, gameplay purpose, native size, camera, placement, palette, lighting, transparency, animation needs and export contract. Infer low-risk defaults and state consequential assumptions. Skip irrelevant fields such as facial expression for terrain or foot pivots for icons.
- For a shared world, derive a compact style guide from approved references. Keep the pixel grid, tile dimensions, projection, scale, material colors, shadow direction, outline treatment and detail density consistent. Use an existing doorway, player height or furniture item as a scale reference. Preserve the user's chosen style.
- Distinguish walkable ground, obstacles, hazards, interactive objects and decoration using shape and value as well as color. Reserve the strongest contrast for what players need to notice. Quiet repeatable tiles should blend into the scene.
- Use the installed schemas. Use `sprite_art_brief` only when it fits the requested subject and style. Never force a character preset onto a tileset. Where a dedicated workflow is missing, use supported general operations and state any missing capability.

### 2. Choose the right visual acceptance test

Apply all relevant rows. An animated waterfall needs both a seam check and a loop check. Keep the scope proportional to the request.

| Asset family | Design and acceptance checks |
| --- | --- |
| Repeatable ground, walls and textures | Match only edges intended to join. Inspect a 3×3 repeat at native size and a larger mixed patch for seams, accidental stripes, obvious stamps and distracting contrast. Keep variation compatible at boundaries. |
| Terrain transitions, roads, rivers and autotiles | Confirm the project's neighbor rules, allowed rotations and index order. Assemble valid straight runs, inner and outer corners, junctions, end caps, isolated cells and diagonal cases where supported. Reject missing joins, pinholes and broken contours. Never assume one universal tile count. |
| Modular buildings, caves and interiors | Assemble a small room or facade. Check floor and wall joins, roof edges, door clearance, stairs, corner thickness, grid snapping and which pieces draw in front of the player. Verify consistent perspective and scale. |
| Props, plants, furniture and collectibles | Verify ground contact, footprint, pivot, material, shadow and readability next to a scale reference. Preserve anchors across state changes such as closed, open and broken. Vary shape and wear deliberately. |
| Maps and playable scenes | Trace intended routes at gameplay zoom. Check landmarks, exits, navigation cues, hazard visibility, foreground occlusion and repetition. Compare visual boundaries to collision data when supplied. Do not claim playtesting from a still image. |
| Backgrounds, skies and parallax layers | Separate depth planes by value and detail. Preview the intended camera range, check gaps and transparent edges, and wrap only layers meant to scroll continuously. Keep active gameplay readable. |
| Characters, enemies and creatures | Give each a readable pose, distinctive silhouette and signature detail. Lock proportions, equipment, facing and markings to approved references. Check contact and motion in context. |
| Icons, inventory, HUD, cursors and panels | Inspect actual UI size on intended backgrounds. Compare adjacent icons and selected, disabled and active states. Preserve cursor hotspots and test resizable panel corners at minimum and expanded sizes. |
| Effects, projectiles, weather and animated world tiles | Verify timing, origin, direction and fade or loop. Composite over light and dark scenes. Keep warnings readable. Check neighboring tile edges on every synchronized frame. |

#### Explore before polishing

For an open-ended design, explore up to three materially different options within budget. For a biome, vary landforms, material clusters or architecture. For an actor, vary mass, posture and shape language. For an interface, vary shape hierarchy and affordances. Compare at gameplay scale. Skip variants for exact edits or approved designs. Respect output limits. Never spend extra credits or send local art to a new provider without authorization.

Use an available image-capable client or author deliberate pixel clusters directly when supported. If the available path cannot deliver the requested quality, report the limitation. Never present placeholder geometry, stock templates or unrelated assets as finished work.

#### Reject generic results before polishing

- For environments, choose details that explain the place. A flooded workshop might have waterlines on supports and raised walkways. Confine distinctive debris to occasional overlays so it does not repeat on every tile. Reject unrelated decoration and indiscriminate noise.
- For actors, apply the swap test. If changing the name, color and held item would satisfy an unrelated brief equally well, revise the underlying design. Show the subject’s function or personality through posture, construction and wear. A cautious courier might lean back while shielding a parcel. An impatient courier might lean forward with the parcel trailing behind.
- Apply the subtraction test. Remove ornamental speckles, rim lights, glow, gradients and accessories that obscure the focal point or add no information. Do not default to oversized heads, front-facing symmetry, neon accents or identical glossy highlights across briefs. Keep these choices when the art direction calls for them.
- Respect the artist’s hand. For edits, preserve untouched regions, asymmetry, proportions, unusual colors and deliberate roughness. Compare changed pixels outside the requested region when the grid is unchanged. Revert collateral edits. Never silently replace a supplied design with a fresh interpretation.
- For a cast, compare silhouettes side by side. Shared lighting, scale and materials should connect the cast. Distinct roles should remain recognizable without relying on palette swaps unless variants are requested.
- Give the user the requested asset first. Keep tool chatter, raw IDs beyond those needed for reuse, generic praise, invented quality percentages and unsolicited variant galleries out of the way. For revisions, describe the visible change in plain language.

For packs, establish one representative asset before expanding the set. Apply its style across the batch and compare at a shared display scale. Allow an outlier to be revised without regenerating approved neighbors. A shared tile grid does not constrain the dimensions of portraits, buildings or HUD overlays.

### 3. Build the master on the target grid

- Block in silhouette and negative space first. Separate limbs, tools and focal features where overlap would obscure the action. Check shape and pose before adding texture.
- Establish readable light, midtone and shadow groups. Reserve the strongest local contrast for the focal point. Use highlights to describe material. Keep hue shifts, outlines and dithering consistent with the brief.
- Place details in deliberate clusters. Correct accidental stair-step bumps, doubled corners, stray pixels, muddy edges, noisy texture and inconsistent pixel density. Preserve intentional single-pixel details such as eye glints.
- Keep the artwork crisp. Default to nearest-neighbor display scaling and hard alpha for cutouts. Respect intentional translucency, lighting effects and style exceptions.
- For supplied large PNGs, use `prepare_sprite` with explicit fit, palette and alpha settings supported by the schema. Keep the source intact. Inspect the reduced result for lost facial features, broken outlines, merged colors and matte residue. Redraw damaged clusters. Resizing alone is insufficient.
- Respect requested padding and aspect ratio. For tiled art, retain exact cell bounds and intentional edge contact. Keep the master on a stable canvas. A tightly cropped preview must never silently change the game pivot.

### 4. Review actual pixels and revise

When available, call `review_asset` on the candidate master and inspect its returned PNG. If the tool or image display is unavailable, inspect the exported image through an available viewer. Use the following acceptance checks.

| View | Required evidence |
| --- | --- |
| Native size | Gameplay function reads at intended scale. Repeating surfaces remain unobtrusive. |
| Solid silhouette | For discrete objects and actors, major shapes separate clearly. For terrain, inspect joined boundaries instead. |
| Enlarged nearest-neighbor | Edges and clusters look intentional. No accidental holes, blur or fringe. |
| Light and dark backgrounds | No unwanted matte, disappearing details or background leakage. |
| Beside the approved master | Identity, perspective, palette roles and scale remain consistent. |
| Reopened export | Dimensions, transparency, frame layout and visible content match the approved result. |

Treat edge contact, isolated pixels and movement warnings as clues. Inspect their locations before changing them. Do not erase sparks, antennae or airborne poses to silence warnings.

For a failed check, identify the visible defect, make a targeted revision and inspect the new output. Keep the best revision. After two unsuccessful correction passes, change the approach or deliver the best draft with the remaining defect identified. Never label unseen artwork visually approved. Report technical verification and visual review separately.

### 5. Review the assembled world

For a world kit or environment pipeline change, compose a temporary scene from the actual outputs. Include a repeated surface, transition, landmark, prop and scale reference as available. Use neutral guides for missing context. Do not expand a single asset order into a full game.

Inspect the scene at the intended viewport size. Check whether entrances, paths and hazards read immediately, objects share a consistent grid, and the player remains visible in front of busy scenery. Repair the reusable source of a seam or scale mismatch and rebuild the preview. Never paint over a screenshot to conceal a broken tile. If the scene cannot be assembled, identify the unverified interactions.

### 6. Animate from a stable master

For world loops, preserve structural landmarks and move only the intended parts. Keep tree roots planted, torch brackets stationary and water boundaries compatible. Check the wrap from last frame to first. Apply the following pose guidance to actors where relevant.

- Establish the master first. Derive key poses from the same design. Preserve markings, costume layers, handedness, attachment points and apparent volume.
- Define action beats and timing before adding intermediate frames. Show weight transfer in walks, a planted contact foot during its stance, and anticipation, impact and recovery where appropriate. Allow secondary parts to follow the main action.
- Use a consistent pivot and ground line. Separate intended root motion from accidental drift. Do not center each frame independently. Whole-image bobbing alone fails a request for articulated motion.
- Review the ordered pose board and play the animation at intended speed. Check the last-to-first transition for loops. Inspect foot sliding, flicker, changing outlines, duplicated poses, clipping, popping accessories and timing. If playback is unavailable, disclose that only still frames were reviewed.
- For tiles, check a repeated 3×3 layout. For effects, inspect onset, peak and fade against the intended background. For icons, verify that different items remain distinguishable at UI size.

### 7. Deliver reusable assets

For sheets and kits, preserve stable tile IDs, cell order, margins, spacing, pivots and existing map references. Separate atlas padding from playable tile pixels. Reopen the exported sheet, slice it using the delivered metadata and reassemble representative joins. Report cell size, layout and supported placement or animation rules. Distinguish suggestions for collision and draw order from metadata actually written.

Use meaningful labels through `update_asset_label` where available. Return final IDs, requested output paths, dimensions, animation timings and any unresolved issue. Use `build_asset_library` for requested collections. Keep exploratory candidates out of the final gallery. Preserve history. Use integration planning by default and execute only within the authorized destination. Never overwrite unrelated files.

## GenSprite Studio desktop requirements

Build around making and reviewing artwork. Keep setup available through Connections. Never force an account, AI connection or terminal session for supported local work. Inspect existing screens before adding new ones. Visual prototypes guide layout only. Replace placeholder actions, mock metrics and sample records with real operations or clearly explained unavailable states.

### Reference journey for a world kit

1. **Open a folder.** Show recent projects, directory and last activity. Identify an existing store without silently creating one. Explain storage before initializing an empty project. Offer Import PNG or Open library immediately. Client setup is optional.
2. **Choose a starting point.** Drop a PNG, reopen a revision or start a brief. For the sample coastal village choose 16 px tiles, top-down view, a warm sand reference and a cool sea palette. Save these defaults as a named world style.
3. **Prepare the art.** Keep the original. Show proposed cell bounds, offsets, spacing, color changes and transparency over a checkerboard. Let the user adjust before applying to a new revision.
4. **See the problem in context.** Place a shoreline beside grass and a path, overlay a character for scale and flip between native and enlarged views. Clicking a suspected seam opens both touching edges. Fix the source and refresh instances following the current revision. Leave pinned revisions unchanged.
5. **Deliver.** Choose Godot or generic PNG, review included assets, paths and warnings, then export to a fresh directory. Reopen files and reconstruct the sample patch. Offer Reveal folder and Save preset.

### Desktop layout and controls

Use a compact desktop shell. At 1366 × 768, reserve about 176 px for navigation and 272 px for the inspector. Let the canvas take the remaining width. The header holds project switcher, active style, undo and redo. The footer shows zoom, coordinates, save state and jobs. Collapse the inspector into a drawer below 1100 px. Keep the active selection, viewport and unsaved draft when changing tools.

Use dark graphite panels, mint selection, amber warnings and a neutral canvas. Provide light, dark, checkerboard and custom backgrounds. Use a readable system typeface, text labels beside unfamiliar icons, visible focus, keyboard navigation and status text alongside color. Reserve pixel lettering for optional branding. Avoid large promotional panels, decorative gradients and a chat box covering the canvas.

| Workspace | Main surface | Inspector and primary action |
| --- | --- | --- |
| Library | Searchable thumbnails grouped by collection, type or revision. Hover or focus for motion. | Current revision, native dimensions, palette and related outputs. Open, compare or restore as new revision. |
| Create | Pick an asset family, add references and a brief, inspect alternatives side by side at equal scale. | Inherit project defaults. Show the active authoring source. Use Import, Copy brief or Generate according to availability. |
| Edit | Open from any selected asset. Pencil, eraser, picker, fill, selection, flip, palette remap, alpha cleanup and crop. | Preview affected pixels and preserve originals. Apply as revision. Implement missing operations incrementally. |
| Tilesets | Sheet and paintable test patch side by side, with native repeat, transition and mixed terrain layouts. | Grid, offset, spacing, terrain rules, tile IDs and neighbor previews. Save tile mapping. |
| Animation | Stage over a frame strip. Scrub, play, zoom, onion skin and compare frames. | Durations, loop, pivot, ground line, direction and event notes. Save clip. |
| Scene review | Small layered board with grid snapping, brush, erase, scale guide and camera crop. | Toggle ground, architecture, props, actors, foreground, VFX and UI. Jump from any instance to its source. |
| Export | File tree and destination preview with warnings linked to assets. | Target, format, trim, padding, metadata and conflict handling. Write package only after explicit action. |
| Connections | Local runtime health and optional Codex or OpenCode connection. | Show project path, store ownership and capabilities. Preserve unrelated settings and show changes before writing. |

Use Space to pan while dragging, mouse wheel to zoom at the cursor, 1 for native pixels, G for grid, Ctrl+Z for undo and Ctrl+Shift+Z for redo. Ignore canvas shortcuts when typing. Provide menu equivalents. Fit previews can scale down, but provide exact 1× and integer zoom for final pixel inspection.

Keep the canvas central. Present controls specific to the selection, including palette locks, layer visibility, material references and earlier revisions where supported. Offer a file picker alongside drag and drop. At high DPI, verify pointer-to-pixel mapping, crisp grid alignment and consistent zoom. Distinguish fit-to-window from native scale.

### Authoring sources and jobs

- **Local by default.** Enable import, supported pixel operations, preparation, preview and export without a provider. Keep brief drafts and reference choices available.
- **Agent handoff.** Copy a structured brief with canvas, camera, style, palette and intended use. Let the user select a returned image or refresh the library after the client releases the project store. A configured MCP client alone does not imply the desktop can invoke its image model.
- **Optional direct generation.** Add a provider adapter only after testing real capabilities, failure behavior and data handling. Show exactly which references leave the device, estimated cost when available, batch count and cancel behavior. Preserve the draft on failure. Never substitute paid generation silently.
- Distinguish a saved brief, an in-progress job, an authored image and an approved revision in both labels and history.

- Keep job progress visible across navigation. Distinguish queued, running, completed, failed, canceled and interrupted operations. Restore state on reopen. Retrying a job must not silently duplicate paid work or overwrite a successful result.
- Preserve draft changes on errors. Show the failed operation, any partial output and a recovery action. When closing a modified project, offer Save, Discard and Cancel. Keep undo and redo scoped to the active document.
- During review, link findings to a frame, pixel region, neighboring edge or revision. Show before and after at the same zoom. Let the artist dismiss intentional exceptions without destructive automatic fixes.

### Shared runtime and project integrity

1. **Reuse before rebuilding.** Inventory the current desktop entry point, packaging, tests and shared Python services. Extend the existing desktop framework if it can meet the canvas requirements. If only Setup exists, prototype a separate Windows studio using PySide6 and the existing Python package. Validate packaging, licensing, startup and high-DPI rendering before committing. Keep headless MCP installs independent of GUI dependencies.
2. **One owner per project.** Respect the documented single-server constraint. Route Studio commands through one local owner, such as a managed stdio child with a tested MCP client. Keep blocking work off the UI thread. Implement and test process-level ownership across both launch paths before simultaneous use. If an external client owns the store, show a busy state and allow viewing a previously exported snapshot. Never open a second live writer. Defer shared concurrent editing until a coordinated broker exists.
3. **Reuse existing operations.** Verify tool schemas in the checkout. Map preparation to `prepare_sprite`, visual boards to `review_asset`, labels to `update_asset_label`, galleries to `build_asset_library` and integration previews to `integrate_asset`. Scope `sprite_art_brief` to supported styles. Add general art direction where missing. Keep UI code out of storage internals.
4. **Preserve artwork.** Bind every placement to an asset ID and revision. Store coordinates, layer and transform as scene data. Keep changes in a working copy. Apply creates a revision. Offer explicit updates for pinned references. Keep stable tile indices and warn on remapping. Never discard a user's store as a temporary cache.
5. **Keep the laptop responsive.** Virtualize gallery rows, cache thumbnails by revision, draw only visible cells and bound background workers. Debounce previews and discard stale responses. Measure on a 16 GB integrated-graphics laptop. Proposed targets are under 100 ms for cached selection changes and 30 fps or better while panning a 64×64 test map. Record actual measurements before claiming performance.

6. **Handle partial failures.** Validate outputs in a temporary location before publishing. Keep the previous revision usable on interruption. Verify ownership is released after normal shutdown and recovered safely after a crash. Avoid deleting locks based only on their age.
7. **Maintain consistent behavior.** Run equivalent operations through Studio and MCP on separate temporary projects. Compare decoded pixels, alpha, dimensions, timing, pivots and tile mapping. Ignore expected differences in generated identifiers and timestamps. Route fixes through shared services.

### Milestones for a broad desktop implementation

Start with the earliest missing prerequisite for the requested workflow. If the user requests a first usable build, deliver milestones 0 and 1 together. For a full implementation, continue through the applicable milestones. Verify each before treating it as complete.

| Milestone | Build | Exit condition |
| --- | --- | --- |
| 0 · Confirm foundation | Inspect desktop source and exercise an isolated temporary project. | One writer, safe close and reopen, tested import and export. Existing Setup still works. |
| 1 · First usable version | Project picker, library, PNG import, native preview, palette cleanup, revision comparison, generic export. | An offline user can make and undo a change, reopen and export it. Original bytes survive. |
| 2 · World building | Grid slicing, stable tile IDs, mixed patch, prop placement and scene review. | A seeded bad join is visible and correctable. Reimport reconstructs the scene without moved tile IDs. |
| 3 · Motion and delivery | Frame strip, playback, pivots and Godot delivery. | An actor and water loop survive round-trip. Test actual engine import before claiming compatibility. |
| 4 · Art direction and packs | Shared styles, family-specific briefs, batch review, UI states, parallax and effect previews. | A mixed kit reads as one world and editing one member preserves the others. |
| 5 · Optional generation and release | Capability-aware generation, job recovery, packaging and accessibility pass. | Test disconnected client, cancellation, invalid image, low disk space, locked store and interrupted save. Verify install and upgrade on Windows. |

Keep the first scene workbench small. Defer a full map editor, physics, gameplay scripting, cloud accounts and collaboration. Use temporary fixtures and repeatable tests. Keep generated examples and reports out of the source tree.

## When improving the GenSprite codebase

### Start with evidence

1. Inspect the working tree, applicable instructions, README, package configuration, CI, tests and relevant paths in `src/gensprite_mcp`. Verify the actual tool registrations. Documentation can lag behind code.
2. Trace a representative request from the client through artwork preparation, storage, review, animation and export as applicable. Reproduce the weakest result in an isolated temporary project. Record the baseline and what would count as improvement.
3. Locate the cause. Poor poses may originate in client guidance. A disappearing eye may come from palette conversion. A jumping pivot may come from per-frame cropping. Fix the responsible layer and verify the result through the public workflow.
4. For a broad improvement task, prioritize data loss and broken workflows, then visual defects and animation continuity, then speed and usability. Implement and verify the highest-impact changes. Avoid unrelated rewrites.

### Make quality guidance reach actual clients

Repository instructions alone do not govern agents using an installed MCP server in another game project. For generation-workflow improvements, inspect the registered `sprite_production_workflow` prompt, `sprite_art_brief`, relevant tool descriptions and `review_asset` output. Put concise, reusable guidance where clients can discover it. Test it through MCP discovery and invocation. Avoid duplicating this entire file in tool responses.

Keep style guidance configurable. Preserve existing defaults and compatibility unless the task requires migration. Add tools only for distinct missing operations. Never hide a missing generator behind a successful response or invent an artistic score. Prefer actionable findings with frame indices, coordinates and suggested corrections.

### Protect the repository and existing users

- Keep pixel processing independent of transport, model vendors and game engines. Reuse current abstractions. Avoid mandatory cloud services, paid APIs, GPU requirements and speculative dependencies.
- Keep stdout reserved for MCP protocol traffic. Validate inputs, bound memory and image sizes, preserve original bytes and history, and handle failed writes safely. Prefer IDs and compact metadata over repeated pixel arrays. Keep visual previews accessible.
- Treat `.gensprite` as user data. Never clean, reset or migrate a live store as part of a test. Use one server per isolated store. Preserve user edits and untracked artwork.
- Never commit one-off scripts like `knight.py`, character-specific generators, debug dumps, generated galleries, test renders or agent reports. Use temporary directories outside the checkout. Preserve requested deliverables.
- Retain meaningful automated tests, release checks, benchmarks and working configuration examples. Prefer small synthetic fixtures in `tests/`. Verify references and ownership before deleting anything. Never remove coverage to make a check pass.
- Keep changes reviewable. Skip empty scaffolding, drive-by formatting and speculative features. Update relevant documentation when behavior changes.

### Prove improvements before finishing

For visual pipeline changes, compare baseline and revised outputs with identical inputs, settings and seeds where supported. Include the failing case and a contrasting subject. For broad changes, exercise a joined terrain patch, modular room, prop, layered background, icon set, moving actor and animated environment tile where supported. Include an assembled scene. Record unsupported paths explicitly. Keep evaluation assets temporary. Never special-case these subjects in production code.

For world-generation guidance, compare two environments with the same palette and grid but different functions, such as a harbor and a quarry. Check that structure and materials communicate the difference. Change one terrain interior and verify its joins and indices survive. For character guidance, test two deliberately different briefs with the same subject and palette. Change only the role or personality. Inspect whether posture and shape change meaningfully. Then request a single small edit and compare all unaffected regions. If both designs collapse to the same template or the edit changes unrelated features, treat that as a regression. Diagnose whether the client, brief or processing stage caused it. Do not claim the server controls a client that ignores the guidance.

For a SpriteCook comparison, use matched briefs, dimensions, budgets and revision limits. Hide tool labels during review and compare readability, originality, consistency, cleanup time and usable exports. Without comparable samples, state that relative quality remains unverified.

Run targeted regression tests and applicable repository checks. Confirm commands against the checkout before running them. The documented release check is `uv run --locked python scripts/release_check.py`. For processing performance changes, also run `uv run --locked python scripts/benchmark_processing.py`. Check MCP startup, discovery, representative calls, invalid inputs and export round trips when affected. Engine compatibility requires a real engine test to claim runtime success.

### Desktop acceptance checks

- Open a clean project and one with existing artwork. Confirm that a canceled import leaves no phantom asset and that opening the same project through a second client cannot start a competing writer.
- Exercise the real controls for affected workflows, including keyboard use, selection changes, undo, redo, save, reopen and export. Check empty, busy, offline, error and recovery states. Confirm that slow jobs cannot replace a newer selection.
- Inspect the rendered desktop at 1366 × 768 and at a narrower size with display scaling. Check visible focus, clipped actions, panel overlap, keyboard shortcuts inside text inputs and crisp previews. A handler test alone does not verify rendering.
- For packaging changes, test a clean install and an upgrade on the supported OS. Confirm existing client configuration, project history and the headless entry point survive. Never claim installer or engine verification from a source-only test.

### Completion report

Inspect the final diff and working tree. Report the user-visible change, evidence, commands and results, remaining limitations and any unverified visual or runtime claims. Keep the report in chat.
