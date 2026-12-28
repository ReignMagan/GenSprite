"""Immutable sprite storage and access to validated local asset snapshots."""

import hashlib
import io
import json
import re
from pathlib import Path
from typing import Any
from uuid import uuid4

from PIL import Image
from pydantic import ValidationError

from .models import (
    AnimationManifest,
    AnimationRequest,
    Canvas,
    FrameAnimationRequest,
    Manifest,
    Pivot,
    ProjectProfile,
    SpriteRequest,
    SpriteResult,
    ValidationReport,
)
from .pixels import validate_palette
from .presets import PRESETS, render_template
from .storage import new_directory
from .validation import MAX_PNG_BYTES, pixel_summary, scan_png, validation_report


class AssetStore:
    def __init__(self, root: Path):
        self.root = root.resolve()

    def _path(self, kind: str, identifier: str, filename: str) -> Path:
        prefix = {
            "profiles": "p",
            "generated": "a",
            "animations": "n",
            "runs": "r",
            "uploads": "t",
            "ui_kits": "u",
            "reports": "i",
        }[kind]
        if not isinstance(identifier, str) or not re.fullmatch(
            rf"{prefix}_[0-9a-f]{{32}}", identifier
        ):
            raise ValueError("Invalid ID; use the generated profile or asset ID, not a path")
        if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", filename):
            raise ValueError("Invalid store filename")
        path = self.root / kind / identifier / filename
        if not path.resolve().is_relative_to(self.root):
            raise ValueError("Asset path escapes the configured output directory")
        for part in [path, *path.parents]:
            if part == self.root:
                break
            if part.is_symlink() or getattr(part, "is_junction", lambda: False)():
                raise ValueError("Symlinks are not allowed inside the output directory")
        return path

    @staticmethod
    def _read(
        path: Path,
        model: type[ProjectProfile] | type[Manifest] | type[AnimationManifest],
    ) -> Any:
        try:
            if path.stat().st_size > 65536:
                raise ValueError("JSON file exceeds the 64 KiB limit")
            return model.model_validate_json(path.read_bytes())
        except FileNotFoundError as exc:
            raise ValueError(f"{path.name} not found") from exc
        except (OSError, ValidationError, ValueError) as exc:
            raise ValueError(f"Invalid {path.name}: {exc}") from exc

    @staticmethod
    def _write_new(path: Path, model: ProjectProfile | Manifest | AnimationManifest) -> None:
        with path.open("x", encoding="utf-8") as output:
            output.write(model.model_dump_json(indent=2))

    def create_project_profile(self, profile: ProjectProfile) -> dict[str, str]:
        profile_id = f"p_{uuid4().hex}"
        path = self._path("profiles", profile_id, "profile.json")
        with new_directory(path.parent):
            self._write_new(path, profile)
        return {"profile_id": profile_id}

    def get_project_profile(self, profile_id: str) -> ProjectProfile:
        return self._read(self._path("profiles", profile_id, "profile.json"), ProjectProfile)

    def save_image(
        self,
        image: Image.Image,
        description: str,
        palette: list[str] | None = None,
        template: str = "agent",
        asset_type: str = "character",
        parent_asset_id: str | None = None,
        metadata: dict | None = None,
        source_png: bytes | None = None,
        profile_id: str | None = None,
    ) -> dict[str, Any]:
        canvas = Canvas(width=image.width, height=image.height)
        if image.mode != "RGBA":
            image = image.convert("RGBA")
        alpha, colors = pixel_summary(image)
        if not alpha <= {0, 255}:
            raise ValueError("Nonbinary alpha; explicitly refine with an alpha cutoff")
        if not colors:
            raise ValueError("Image must contain visible pixels")
        if palette is not None:
            palette = validate_palette(palette)
        if palette is not None and set(colors) - set(palette):
            raise ValueError("Image uses colors outside the locked palette")
        if parent_asset_id and self.validate_sprite(parent_asset_id)["errors"]:
            raise ValueError("Parent source validation failed")
        details = dict(metadata or {})
        if source_png is not None:
            if not isinstance(source_png, bytes) or len(source_png) > MAX_PNG_BYTES:
                raise ValueError("Original PNG must be bytes no larger than 4 MiB")
            details["original_sha256"] = hashlib.sha256(source_png).hexdigest()
            details.pop("original_asset_id", None)
        if len(json.dumps(details, allow_nan=False).encode("utf-8")) > 16384:
            raise ValueError("Asset metadata exceeds 16 KiB")
        encoded = io.BytesIO()
        image.save(encoded, format="PNG")
        asset_id = f"a_{uuid4().hex}"
        manifest = Manifest(
            asset_id=asset_id,
            description=description,
            canvas=canvas,
            palette=colors if palette is None else palette,
            profile_id=profile_id,
            pivot=Pivot(x=image.width // 2, y=image.height - 1),
            template=template,
            type=asset_type,
            transparent=0 in alpha,
            parent_asset_id=parent_asset_id,
            metadata=details,
            source_sha256=hashlib.sha256(encoded.getvalue()).hexdigest(),
            history=[
                f"Immutable revision of {parent_asset_id}" if parent_asset_id
                else f"Created from native-grid {template} template" if template in PRESETS
                else "Created by agent-supplied artwork"
            ],
        )
        png_path = self._path("generated", asset_id, "sprite.png")
        manifest_path = self._path("generated", asset_id, "manifest.json")
        with new_directory(png_path.parent):
            with png_path.open("xb") as output:
                output.write(encoded.getvalue())
            if source_png is not None:
                source_path = self._path("generated", asset_id, "source.png")
                with source_path.open("xb") as output:
                    output.write(source_png)
            self._write_new(manifest_path, manifest)
            report = self.validate_sprite(asset_id)
            if report["errors"]:
                raise ValueError(f"Image validation failed: {report['errors']}")
        return SpriteResult(
            asset_id=asset_id,
            png_path=png_path,
            manifest_path=manifest_path,
            validation=ValidationReport(**report),
        ).model_dump()

    def create_sprite(self, request: SpriteRequest) -> dict[str, Any]:
        preset = PRESETS[request.template]
        palette = request.palette or preset["palette"]
        if request.profile_id:
            profile = self.get_project_profile(request.profile_id)
            if request.palette is not None and request.palette != profile.palette:
                raise ValueError("Requested palette does not match the locked project palette")
            if Canvas(width=request.width, height=request.height) not in profile.sizes:
                raise ValueError("Requested canvas is not in the project's allowed sizes")
            palette = profile.palette
        image = render_template(request.template, request.width, request.height, palette)
        return self.save_image(
            image, request.description, palette=palette, template=request.template,
            asset_type=preset["type"], profile_id=request.profile_id,
        )

    def _manifest(self, asset_id: str) -> Manifest:
        manifest = self._read(self._path("generated", asset_id, "manifest.json"), Manifest)
        if manifest.asset_id != asset_id:
            raise ValueError("Invalid manifest: asset ID does not match its directory")
        return manifest

    def load_sprite(self, asset_id: str) -> tuple[Manifest, Image.Image]:
        """Decode and validate the same bounded snapshot before editing or animation."""
        manifest = self._manifest(asset_id)
        _, errors, image = scan_png(self._path("generated", asset_id, "sprite.png"), manifest)
        if image is None:
            raise ValueError(f"Source asset failed technical validation: {errors}")
        return manifest, image

    def inspect_sprite(self, asset_id: str) -> dict[str, Any]:
        manifest = self._manifest(asset_id)
        info, errors, _ = scan_png(self._path("generated", asset_id, "sprite.png"), manifest)
        return {
            "asset_id": asset_id,
            **info,
            "manifest": manifest.model_dump(),
            "validation": validation_report(asset_id, errors),
        }

    def validate_sprite(self, asset_id: str) -> dict[str, Any]:
        manifest = self._manifest(asset_id)
        _, errors, _ = scan_png(self._path("generated", asset_id, "sprite.png"), manifest)
        return validation_report(asset_id, errors)

    def generate_animation(self, request: AnimationRequest) -> dict[str, Any]:
        from .animation import generate_animation

        return generate_animation(self, request)

    def validate_animation(self, animation_id: str) -> dict[str, Any]:
        from .animation import validate_animation

        return validate_animation(self, animation_id)

    def assemble_animation(self, request: FrameAnimationRequest) -> dict[str, Any]:
        from .animation import assemble_animation

        return assemble_animation(self, request)
