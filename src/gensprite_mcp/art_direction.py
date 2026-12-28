"""A reusable art contract for client-generated sprites and animation poses."""

from typing import Any, Literal

from .models import Canvas, Size
from .pixels import validate_palette

Family = Literal[
    "general", "terrain", "transition", "architecture", "map", "prop", "background",
    "character", "creature", "item", "icon", "ui", "effect",
]

GUIDES = {
    "general": "Define gameplay function, placement and a scale reference before detailing.",
    "terrain": "Keep playable cell bounds, quiet interiors and compatible joining edges. "
               "Inspect a 3x3 repeat and a mixed patch for stripes or visible stamps.",
    "transition": "Specify neighbor rules and index order. Assemble straights, corners, "
                  "junctions and end caps. Inspect touching edges for gaps.",
    "architecture": "Assemble a room or facade. Check doorway clearance, wall thickness, "
                    "occlusion and consistent materials at player scale.",
    "map": "Trace routes at gameplay zoom. Distinguish exits, obstacles and hazards by value.",
    "prop": "Show purpose through construction and wear. Preserve footprint across states.",
    "background": "Separate depth planes by value. Sweep the viewport and test intended wraps.",
    "character": "Express role through posture, mass and asymmetry. Compare silhouettes before "
                 "adding equipment. Keep contact feet planted during stance.",
    "creature": "Show locomotion through anatomy and stance. Preserve markings and facing.",
    "item": "Show use through shape and material. Check readability beside adjacent pickups.",
    "icon": "Compare adjacent icons at actual UI size on both light and dark backgrounds.",
    "ui": "Compare active, selected and disabled states. Check small and large corners.",
    "effect": "Inspect onset, peak and fade on light and dark scenes. Preserve the origin.",
}

ART_DIRECTION = (
    "Follow the requested style, proportions, outline treatment and lighting. "
    "Establish a readable silhouette, connected pixel clusters, a coherent palette "
    "and intentional shading at native resolution. "
    "Avoid soft gradients, antialiasing, noisy texture, "
    "pillow shading, stray pixels and muddy near-identical colors. "
    "Preserve reference proportions, colors and orientation across revisions. "
    "Inspect actual pixels at native size "
    "and nearest-neighbor enlargement before delivery. Technical validity is not an art score."
)


def sprite_art_brief(
    description: str, width: Size = 32, height: Size = 32,
    perspective: str = "topdown", palette: list[str] | None = None,
    style: str | None = None, family: Family = "general",
) -> dict[str, Any]:
    """Build a concrete image prompt and pose contract for the connected AI client."""
    canvas = Canvas(width=width, height=height)
    if not isinstance(description, str) or not 1 <= len(description.strip()) <= 4000:
        raise ValueError("description must contain 1..4000 characters")
    if perspective not in ("topdown", "platformer", "isometric", "front"):
        raise ValueError("perspective must be topdown, platformer, isometric or front")
    palette = None if palette is None else validate_palette(palette)
    if style is not None and (not isinstance(style, str) or not 1 <= len(style.strip()) <= 500):
        raise ValueError("style must contain 1..500 characters")
    direction = f"Art direction: {style.strip()}. " if style else ""
    if family not in GUIDES:
        raise ValueError("Unsupported asset family")
    surface = family in {"terrain", "transition", "map", "background", "architecture"}
    bounds = (
        "Keep intentional edge contact and exact grid bounds. Separate atlas padding."
        if surface else "Keep the entire subject in frame. Use transparency for cutouts."
    )
    motion = (
        "Keep structural landmarks fixed. Inspect neighboring cells on every synchronized "
        "frame and the loop wrap."
        if surface else "Keep a stable pivot and preserve identity. Check contacts and timing."
    )
    return {
        "family": family,
        "canvas": canvas.model_dump(), "perspective": perspective, "palette": palette,
        "image_prompt": (
            f"Create {description.strip()}. Native canvas {width}x{height} pixels, "
            f"{perspective} view. {direction}{ART_DIRECTION} "
            f"Palette: {', '.join(palette) if palette else 'choose up to 32 coherent colors'}. "
            f"{GUIDES[family]} {bounds} If a larger canvas is needed, use a "
            "uniform integer enlargement of this native pixel grid, with no interpolation."
        ),
        "negative_prompt": (
            "blur, antialiasing, smooth vector edges, gradients, photorealism, 3D render, "
            "uneven pixel sizes, watermark, unintended clipping, stray pixels"
        ),
        "animation_guidance": (
            f"Animation checks: {motion} Express holds with durations in multiples of 10 ms. "
            "Inspect ordered frames and play the result at intended speed."
        ),
        "workflow": [
            "Generate the master with the AI client's image tool using image_prompt.",
            "prepare_sprite for a large AI PNG; import_asset for exact native pixels.",
            "review_asset, inspect actual pixels and refine the master before creating poses.",
            "For motion keep framing, settings and palette consistent.",
            "For motion use animate_game_art with frame_asset_ids and durations_ms.",
            "export_asset and build_asset_library for finished masters and animations.",
        ],
    }
