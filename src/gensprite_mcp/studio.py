"""Optional offline Qt workspace. One serialized worker owns the project."""

import json
import sys
from concurrent.futures import CancelledError, ThreadPoolExecutor
from pathlib import Path
from threading import Event

from PIL import Image, ImageDraw
from PySide6.QtCore import QSettings, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon, QKeySequence, QPixmap
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDockWidget,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .art_direction import GUIDES, sprite_art_brief
from .canvas import Canvas, qimage
from .exports import TARGETS
from .image_ops import rollback_asset
from .models import Canvas as CanvasSize
from .models import ClipSettings, FrameAnimationRequest, Pivot
from .packs import ROLES, Member, composite, contact_sheet, effect_compare
from .pixels import apply_palette, decode_png
from .preparation import prepare_sprite
from .project import Project, Style, preview_png, read_png
from .review import review_asset
from .world import LAYERS, Placement, Scene, edge_differences, export_scene, open_snapshot

PAGES = [
    "Library",
    "Create",
    "Edit",
    "Tilesets",
    "Animation",
    "Scene review",
    "Export",
    "Connections",
    "Pack review",
]
CSS = """
QWidget {background:#21262d;color:#dee6ea;font: 10pt 'Segoe UI'}
QLabel {background:transparent}
QLabel#title {color:#89e5c3;font-size:15px;font-weight:600}
QLabel#warning {color:#f5be73}
QPushButton,QComboBox,QLineEdit,QSpinBox {border:1px solid #414a54;border-radius:5px;
padding:6px;background:#2b333c;min-height:18px}
QLineEdit,QSpinBox,QListWidget {background:#171c22}
QPushButton:hover {background:#37444b}
QPushButton#primary {background:#88e3c1;color:#122b25;font-weight:600}
QPushButton:disabled {background:#252c32;color:#839098}
QListWidget,QScrollArea {border:0}
QListWidget::item {padding:9px;border-radius:4px}
QListWidget::item:selected {color:#a2ffdd;background:#234b43}
QListWidget::item:hover {background:#303e45}
*:focus {border:1px solid #86e9ca}
QMenuBar,QMenu {background:#1c2127}
QToolTip {color:white;background:#171c22}
"""


def button(text, fn, primary=False):
    w = QPushButton(text)
    w.clicked.connect(lambda: fn())
    if primary:
        w.setObjectName("primary")
    return w


def label(text, title=False):
    w = QLabel(text)
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setWordWrap(True)
    if title:
        w.setObjectName("title")
    return w


def combo(items):
    w = QComboBox()
    w.addItems(items)
    return w


def number(value, low=0, high=255):
    w = QSpinBox()
    w.setRange(low, high)
    w.setValue(value)
    return w


def row(*widgets):
    w = QWidget()
    layout = QHBoxLayout(w)
    layout.setContentsMargins(0, 0, 0, 0)
    for child in widgets:
        layout.addWidget(child)
    return w


def icon(image):
    return QIcon(QPixmap.fromImage(qimage(image)))


def guarded(fn):
    def call(self, *args):
        try:
            return fn(self, *args)
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.error(exc)

    return call


class Studio(QMainWindow):
    progress = Signal(str)
    finished = Signal(object, object)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("GenSprite Studio")
        self.resize(1366, 768)
        self.setAcceptDrops(True)
        self.settings = QSettings("GenSprite", "Studio")
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.finished.connect(self.complete)
        self.project = None
        self.busy = False
        self.closing = False
        self.save_after_load = False
        self.dirty = False
        self.key = None
        self.original = self.image = None
        self.history = []
        self.future = []
        self.scene = Scene()
        self.sources = {}
        self.frames = []
        self.notes = []
        self.styles = []
        self.members = []
        self.pack_images = {}
        self.pixel_draft = ""
        self.cancel = Event()
        self.clip = None
        self.playback = QTimer(self)
        self.playback.setSingleShot(True)
        self.playback.timeout.connect(self.advance)
        self.canvas = Canvas()
        self.canvas.mark.connect(self.mark)
        self.nav = QListWidget()
        self.nav.addItems(PAGES)
        self.nav.setFixedWidth(176)
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.recent = combo(["Recent projects"] + self.settings.value("recent", [], type=list))
        self.recent.setMaximumWidth(176)
        self.recent.activated.connect(self.open_recent)
        activity = self.settings.value("activity", {})
        for i in range(1, self.recent.count()):
            folder = self.recent.itemText(i)
            self.recent.setItemData(
                i,
                folder + "  /  Last opened " + activity.get(folder, ""),
                Qt.ItemDataRole.ToolTipRole,
            )
        self.project_name = label("No project")
        self.project_name.setMaximumWidth(176)
        self.path_label = label("Open an existing folder to begin.")
        self.status = label("Offline  /  No connection required")
        self.position = label("")
        self.zoom = label("Fit")
        self.canvas.hover.connect(self.position.setText)
        self.canvas.scaleChanged.connect(self.zoom.setText)
        self.bg = combo(["Checker", "Light", "Dark", "Custom"])
        self.bg.activated.connect(self.background)
        self.style_title = label("Local workspace", True)
        self.style_title.setMaximumWidth(180)
        self.drawer = button("Inspector", self.toggle)
        self.grid = QCheckBox("Grid")
        self.grid.toggled.connect(self.toggle_grid)
        self.open_btn = button("Open folder", self.pick, True)
        self.import_btn = button("Import PNG", self.pick_png, True)
        self.save_btn = button("Save project", self.save)
        self.tools = row(
            self.import_btn,
            button("Undo", lambda: self.undo(False)),
            button("Redo", lambda: self.undo(True)),
            self.save_btn,
        )
        self.tools.setEnabled(False)
        main = QWidget()
        layout = QVBoxLayout(main)
        layout.setContentsMargins(10, 6, 10, 6)
        layout.addWidget(
            row(label("GENSPRITE", True), self.open_btn, self.style_title, self.tools, self.drawer)
        )
        side = QVBoxLayout()
        side.addWidget(self.project_name)
        side.addWidget(self.recent)
        side.addWidget(self.nav, 1)
        side.addWidget(button("View snapshot", self.snapshot))
        body = QHBoxLayout()
        body.addLayout(side)
        area = QVBoxLayout()
        area.addWidget(
            row(
                self.zoom,
                button("Fit", lambda: self.canvas.set_zoom(0)),
                button("1x", lambda: self.canvas.set_zoom(1)),
                button("4x", lambda: self.canvas.set_zoom(4)),
                self.grid,
                self.bg,
            )
        )
        area.addWidget(self.canvas, 1)
        body.addLayout(area, 1)
        layout.addLayout(body, 1)
        self.position.setMaximumWidth(110)
        self.status.setMinimumWidth(0)
        self.status.setMaximumHeight(46)
        layout.addWidget(row(self.status, self.position))
        main.setMinimumWidth(600)
        self.setCentralWidget(main)
        self.stack = QStackedWidget()
        self.inspector = QDockWidget("Inspector", self)
        self.inspector.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self.inspector.setWidget(self.stack)
        self.inspector.setFixedWidth(272)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.inspector)
        self.setMinimumWidth(890)
        self.compact = False
        self.pages()
        self.progress.connect(self.status.setText)
        self.cancel_button = button("Cancel review", self.cancel.set)
        self.statusBar().addPermanentWidget(self.cancel_button)
        self.statusBar().hide()
        self.strip.setFlow(QListWidget.Flow.LeftToRight)
        self.strip.setMaximumHeight(78)
        self.strip.setMinimumHeight(62)
        self.strip.setHorizontalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        area.addWidget(self.strip)
        for name, widget in vars(self).items():
            if isinstance(widget, QWidget) and not widget.accessibleName():
                widget.setAccessibleName(name.replace("_", " ").title())
        for widget, description in [
            (self.w, "Canvas width"),
            (self.h, "Canvas height"),
            (self.ground, "Ground line Y"),
            (self.scroll, "Camera offset"),
            (self.strip, "Pose strip"),
            (self.note, "Frame event note"),
            (self.facing, "Motion direction"),
            (self.speed, "Layer scroll speed"),
            (self.members_list, "Pack revisions"),
        ]:
            widget.setAccessibleName(description)
        self.stack.setEnabled(False)
        self.nav.currentRowChanged.connect(self.navigate)
        self.nav.setCurrentRow(0)
        menu = self.menuBar().addMenu("&Workspace")
        for name, fn, shortcut in [
            ("Open folder", self.pick, "Ctrl+O"),
            ("Save project", self.save, "Ctrl+S"),
            ("Undo", lambda: self.undo(False), "Ctrl+Z"),
            ("Redo", lambda: self.undo(True), "Ctrl+Shift+Z"),
            ("Native pixels", lambda: self.canvas.set_zoom(1), "1"),
            ("Grid", self.grid.toggle, "G"),
            ("Fit", lambda: self.canvas.set_zoom(0), "F"),
            ("Inspector", self.toggle, "Ctrl+I"),
        ]:
            action = menu.addAction(name)
            action.setShortcut(QKeySequence(shortcut))
            action.triggered.connect(lambda checked=False, f=fn: self.shortcut(f))
        self.setStyleSheet(CSS)

    def shortcut(self, fn):
        if not self.busy and not isinstance(self.focusWidget(), (QLineEdit, QAbstractSpinBox)):
            fn()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "compact") and self.compact != (self.width() < 1100):
            self.compact = not self.compact
            self.inspector.setVisible(not self.compact)

    def toggle(self):
        self.inspector.setVisible(not self.inspector.isVisible())

    def toggle_grid(self, value):
        self.canvas.grid = value
        self.canvas.update()

    def background(self, index):
        if index == 3:
            color = QColorDialog.getColor(parent=self)
            if not color.isValid():
                return
            self.canvas.background = color.name()
        else:
            self.canvas.background = ["Checker", "#eeeeee", "#15161c"][index]
        self.canvas.update()

    def page(self, name, *widgets):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setSpacing(8)
        layout.addWidget(label(name, True))
        for w in widgets:
            layout.addWidget(w)
        layout.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(panel)
        self.stack.addWidget(scroll)

    def pages(self):
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search label, type or ID")
        self.search.textChanged.connect(self.filter)
        self.library = QListWidget()
        self.library.setIconSize(QSize(44, 44))
        self.library.setMinimumHeight(230)
        self.library.setUniformItemSizes(True)
        self.library.itemActivated.connect(self.select)
        self.library.itemClicked.connect(self.select)
        self.details = label("Select a revision")
        self.name = QLineEdit()
        self.name.setPlaceholderText("Asset label")
        self.page(
            "Library",
            self.search,
            self.library,
            self.details,
            row(self.name, button("Label", self.rename)),
            button("Review board", self.review),
            button("Compare with parent", self.compare_parent),
            button("Restore parent as revision", self.restore),
            button("Refresh", self.refresh),
        )
        self.style_list = combo([])
        self.style_name = QLineEdit("Untitled")
        self.family = combo(list(GUIDES))
        self.camera = combo(["topdown", "front", "platformer", "isometric"])
        self.subject = QLineEdit()
        self.direction = QLineEdit()
        self.palette = QLineEdit()
        self.palette.setPlaceholderText("#112233, #AABBCC")
        self.w = number(32, 8, 256)
        self.h = number(32, 8, 256)
        self.reference = QCheckBox("Pin selected reference")
        self.reference_id = None
        self.reference.clicked.connect(self.set_reference)
        self.page(
            "Create",
            row(self.style_list, button("Recall", self.recall_style)),
            label("Named world style"),
            self.style_name,
            self.family,
            label("Gameplay purpose and subject"),
            self.subject,
            self.camera,
            row(self.w, label("by"), self.h),
            label("Lighting, materials and scale"),
            self.direction,
            label("Palette"),
            self.palette,
            self.reference,
            button("Compare reference", self.compare_reference),
            button("Save style and brief", self.keep_style),
            button("Copy brief", self.brief, True),
            button("Render pixel JSON", self.render_pixels),
            label("Local only. Give the brief to your authoring client, then import its PNG."),
        )
        self.tool = combo(["Pencil", "Eraser", "Picker", "Fill"])
        self.color = QLineEdit("#ffffff")
        self.mapped = QLineEdit()
        self.mapped.setPlaceholderText("#112233, #AABBCC")
        self.crop = [number(0), number(0), number(8, 8, 256), number(8, 8, 256)]
        self.compare = QCheckBox("Show original")
        self.compare.toggled.connect(self.draw)
        self.page(
            "Edit",
            self.tool,
            row(self.color, button("Color", self.choose_color)),
            button("Flip horizontally", self.flip),
            label("Remap palette"),
            self.mapped,
            button("Preview remap", self.remap),
            label("Crop selection   x / y / width / height"),
            row(*self.crop[:2]),
            row(*self.crop[2:]),
            button("Crop", self.crop_image),
            self.compare,
            button("Apply as revision", self.apply, True),
            button("Discard edits", self.reset),
        )
        self.cell = number(16, 8, 64)
        self.offset = number(0)
        self.spacing = number(0, 0, 64)
        self.tile = number(0, 0, 1023)
        self.join = label("Select a tile to inspect opposite edges.")
        self.page(
            "Tilesets",
            label("Square cell / offset / spacing"),
            row(self.cell, self.offset, self.spacing),
            label("Tile ID   /   row-major"),
            self.tile,
            button("Inspect 3 x 3 repeat", self.repeat, True),
            self.join,
            button("Compare touching edges", self.edges),
            button("Paint in scene", lambda: self.nav.setCurrentRow(5)),
            label("Edge differences can be intentional. Existing placements retain their mapping."),
        )
        self.strip = QListWidget()
        self.strip.setIconSize(QSize(32, 32))
        self.strip.currentRowChanged.connect(self.scrub)
        self.duration = number(120, 10, 10000)
        self.duration.setSingleStep(10)
        self.duration.editingFinished.connect(self.snap_duration)
        self.duration.valueChanged.connect(self.retime)
        self.loop = QCheckBox("Loop")
        self.loop.setChecked(True)
        self.onion = QCheckBox("Onion skin")
        self.onion.toggled.connect(self.draw)
        self.repeat_motion = QCheckBox("Repeat tile 3 x 3")
        self.repeat_motion.toggled.connect(self.draw)
        self.motion = QLineEdit("motion")
        self.motion.setMaxLength(128)
        self.pivot_x, self.pivot_y, self.ground = [number(-1, -1, 255) for _ in range(3)]
        for spin in (self.pivot_x, self.pivot_y, self.ground):
            spin.setSpecialValueText("Auto")
            spin.valueChanged.connect(self.adjust_clip)
        self.facing = QLineEdit()
        self.facing.setMaxLength(40)
        self.note = QLineEdit()
        self.note.setMaxLength(160)
        self.note.textEdited.connect(self.annotate)
        self.facing.textEdited.connect(self.adjust_clip)
        self.motion.textEdited.connect(self.adjust_clip)
        self.loop.clicked.connect(self.adjust_clip)
        self.effects = QCheckBox("Light and dark preview")
        self.effects.toggled.connect(self.draw)
        self.guides = QCheckBox("Show pivot and ground")
        self.guides.toggled.connect(self.draw)
        self.page(
            "Animation",
            self.motion,
            button("Append selected revision", self.append_frame),
            row(
                button("Earlier", lambda: self.move_frame(-1)),
                button("Later", lambda: self.move_frame(1)),
            ),
            row(button("Play", self.play), button("Stop", self.playback.stop)),
            label("Frame duration (ms)"),
            self.duration,
            self.loop,
            self.onion,
            self.repeat_motion,
            self.effects,
            self.guides,
            label("Pivot X / Y and ground Y"),
            row(self.pivot_x, self.pivot_y, self.ground),
            label("Direction"),
            self.facing,
            label("Frame event"),
            self.note,
            button("Remove frame", self.remove_frame),
            button("Save clip", self.save_clip, True),
            button("Open saved clips", self.clips),
        )
        self.layer = combo(LAYERS)
        self.brush = combo(["Tile", "Whole sprite", "Erase", "Inspect source"])
        self.pin = QCheckBox("Pin new placements")
        self.mirror = QCheckBox("Mirror brush")
        self.visible = QCheckBox("Layer visible")
        self.visible.setChecked(True)
        self.hidden = set()
        self.layer.currentIndexChanged.connect(self.layer_changed)
        self.visible.toggled.connect(self.visibility)
        self.page(
            "Scene review",
            label("12 by 8 cells   /   grid snapped"),
            self.layer,
            self.visible,
            self.brush,
            self.pin,
            self.mirror,
            button("Save scene", self.save, True),
            button("Export patch", self.patch),
            label("Use Tilesets for grid and tile ID. Unpinned instances follow same-size edits."),
        )
        self.target = combo(TARGETS)
        self.delivery = combo(["Selected revision", "Saved clip"])
        self.plan = label("")
        self.delivery.currentIndexChanged.connect(self.update_plan)
        self.target.currentIndexChanged.connect(self.update_plan)
        self.page(
            "Export",
            self.target,
            self.delivery,
            self.plan,
            button("Export package", self.export, True),
            button("Publish selected master", self.publish),
            button("Reveal folder", self.reveal),
            button("Save target preference", self.save),
        )
        self.jobs = QListWidget()
        self.page(
            "Connections",
            label("Recent jobs / hover for details"),
            self.jobs,
            self.path_label,
            label(
                "Studio owns this store while open. "
                "Close Studio before opening the same store in an MCP client. "
                "Use Setup for Codex or OpenCode. No image provider is connected."
            ),
            button("Release project", self.release),
        )

        self.pack_controls()

    def pack_controls(self):
        self.role = combo(ROLES)
        self.wrap = QCheckBox("Wrap horizontally")
        self.speed = number(100, 0, 200)
        self.speed.setSuffix(" %")
        self.members_list = QListWidget()
        self.members_list.setMaximumHeight(144)
        self.preview_mode = combo(["Contact sheet", "UI states", "Parallax", "Effect"])
        self.scroll = QSlider(Qt.Orientation.Horizontal)
        self.scroll.setRange(0, 512)
        self.page(
            "Pack review",
            self.preview_mode,
            label("Camera offset"),
            self.scroll,
            self.members_list,
            self.role,
            label("Scroll speed"),
            self.speed,
            self.wrap,
            button("Add selected revision", self.add_member, True),
            button("Replace with selection", lambda: self.add_member(True)),
            row(button("Remove", self.remove_member), button("Approve / reset", self.approve)),
            button("Review all", self.check_pack),
            button("Publish approved", self.publish_pack),
            label("Save project to keep this set. Replacing a member resets its approval."),
        )
        self.preview_mode.currentIndexChanged.connect(self.draw)
        self.scroll.valueChanged.connect(self.draw)
        self.members_list.currentRowChanged.connect(self.select_member)

    def select_member(self, index):
        if 0 <= index < len(self.members):
            member = self.members[index]
            self.role.setCurrentText(member.role)
            self.wrap.setChecked(member.wrap)
            self.speed.setValue(member.speed)
        self.draw()

    def list_members(self, index=0):
        self.pack_images = {m.asset: self.pack_images[m.asset] for m in self.members}
        self.members_list.blockSignals(True)
        self.members_list.clear()
        for i, member in enumerate(self.members, 1):
            status = "Approved" if member.approved else "Draft"
            item = QListWidgetItem(
                icon(self.pack_images[member.asset]), f"{i}  {member.role} / {status}"
            )
            item.setToolTip(member.asset)
            self.members_list.addItem(item)
        self.members_list.blockSignals(False)
        self.members_list.setCurrentRow(min(index, len(self.members) - 1))
        self.draw()

    def add_member(self, replace=False):
        if not self.key or self.dirty:
            return self.error("Choose a saved revision from Library")
        index = self.members_list.currentRow() if replace else len(self.members)
        if not 0 <= index < 16:
            return self.error("Select a member to replace. Each pack holds up to 16 members.")
        member = Member(
            asset=self.key,
            role=self.role.currentText(),
            wrap=self.wrap.isChecked(),
            speed=self.speed.value(),
        )
        self.members[index : index + 1] = [member]
        self.pack_images[self.key] = self.original
        self.list_members(index)

    def remove_member(self):
        index = self.members_list.currentRow()
        if index >= 0:
            self.members.pop(index)
            self.list_members(index)

    def approve(self):
        index = self.members_list.currentRow()
        if index >= 0:
            member = self.members[index]
            member.approved = not member.approved
            self.list_members(index)

    def pack_preview(self):
        mode = self.preview_mode.currentIndex()
        members = self.members
        if mode == 1:
            members = [m for role in ROLES[1:4] for m in members if m.role == role]
        if mode == 2:
            planes = [m for role in ("Background", "Foreground") for m in members if m.role == role]
            return composite(planes, self.pack_images, self.scroll.value()) if planes else None
        if mode == 3:
            index = self.members_list.currentRow()
            return effect_compare(self.pack_images[members[index].asset]) if index >= 0 else None
        return contact_sheet([self.pack_images[m.asset] for m in members]) if members else None

    def check_pack(self):
        if not self.members:
            return self.error("Add revisions first")

        def work():
            boards = []
            for i, member in enumerate(self.members, 1):
                if self.cancel.is_set():
                    raise CancelledError()
                self.progress.emit(f"Reviewing {i} / {len(self.members)}")
                board = review_asset(self.project.store, member.asset)
                boards.append(board[0]["observations"])
            if self.cancel.is_set():
                raise CancelledError()
            return boards

        def done(boards):
            self.status.setText(f"Reviewed {len(boards)} revisions  /  Inspect before approving")
            for i, observations in enumerate(boards):
                self.members_list.item(i).setToolTip(
                    self.members[i].asset + "\n" + "\n".join(observations)
                )
            self.preview_mode.setCurrentIndex(0)
            self.draw()

        self.run("Reviewing pack", work, done)

    def publish_pack(self):
        from .library import build_asset_library

        keys = list(dict.fromkeys(m.asset for m in self.members if m.approved))
        if not keys:
            return self.error("Approve at least one member first")
        self.run(
            "Publishing pack",
            lambda: build_asset_library(self.project.store, keys),
            lambda result: self.delivered(Path(result["gallery_path"]).parent),
        )

    @guarded
    def keep_style(self):
        style = self.current_style()
        if not style.name.strip():
            return self.error("Name the style first")
        styles = [s for s in self.styles if s.name != style.name]
        if len(styles) >= 32:
            return self.error("Project already holds 32 styles")
        self.styles = styles + [style]
        self.style_list.clear()
        self.style_list.addItems([s.name for s in self.styles])
        self.style_list.setCurrentText(style.name)
        self.save()

    def recall_style(self):
        index = self.style_list.currentIndex()
        if index >= 0:
            style = self.styles[index]
            self.style_name.setText(style.name)
            self.direction.setText(style.direction)
            self.palette.setText(", ".join(style.palette or []))
            self.camera.setCurrentText(style.camera)
            self.w.setValue(style.width)
            self.h.setValue(style.height)
            self.reference_id = style.reference
            self.reference.setChecked(bool(style.reference))
            self.style_title.setText(style.name)

    @guarded
    def render_pixels(self):
        from PySide6.QtWidgets import QInputDialog

        style = self.current_style()
        raw, ok = QInputDialog.getMultiLineText(
            self,
            "Render local pixels",
            f"Paste {style.width} x {style.height} drawing JSON with rows and palette. "
            "Use . for transparency. One image, offline.",
            self.pixel_draft,
        )
        if ok:
            self.pixel_draft = raw
            self.run(
                "Rendering pixels", lambda: self.project.render_drawing(raw, style), self.refresh
            )

    def show_jobs(self):
        self.jobs.clear()
        for data in self.project.recent_jobs:
            detail = str(data.get("error") or data.get("output") or "")
            status = "interrupted" if "Processing was interrupted" in detail else data["status"]
            item = QListWidgetItem(f"{status} / {data.get('kind', 'Job')}")
            item.setToolTip(detail or str(data.get("created_at", "")))
            self.jobs.addItem(item)

    def restore_settings(self, settings):
        self.notes = list(settings.notes) or [""] * len(self.frames)
        self.facing.setText(settings.direction)
        self.note.setText(self.notes[0] if self.notes else "")
        for widget, value in (
            (self.pivot_x, settings.pivot.x if settings.pivot else -1),
            (self.pivot_y, settings.pivot.y if settings.pivot else -1),
            (self.ground, settings.ground_y if settings.ground_y is not None else -1),
        ):
            widget.setValue(value)

    def clip_settings(self):
        if not self.frames or any(not f[0] for f in self.frames):
            return ClipSettings()
        x, y, g = self.pivot_x.value(), self.pivot_y.value(), self.ground.value()
        pivot = None if (x, y) == (-1, -1) else Pivot(x=x, y=y)
        result = ClipSettings(
            pivot=pivot,
            ground_y=None if g == -1 else g,
            direction=self.facing.text(),
            notes=self.notes if any(self.notes) else [],
        )
        w, h = self.frames[0][1].size
        result.check(CanvasSize(width=w, height=h), len(self.frames))
        return result

    def annotate(self, text):
        i = self.strip.currentRow()
        if 0 <= i < len(self.notes):
            self.notes[i] = text
            self.clip = None

    def adjust_clip(self):
        self.clip = None
        self.draw()

    def move_frame(self, delta):
        i = self.strip.currentRow()
        j = i + delta
        if i >= 0 and 0 <= j < len(self.frames):
            self.playback.stop()
            for values in (self.frames, self.notes):
                values.insert(j, values.pop(i))
            self.strip.blockSignals(True)
            self.strip.insertItem(j, self.strip.takeItem(i))
            self.strip.blockSignals(False)
            self.strip.setCurrentRow(j)
            self.scrub(j)
            self.clip = None

    def error(self, exc):
        self.closing = False
        self.save_after_load = False
        self.status.setObjectName("warning")
        self.status.setText(str(exc)[:240])
        self.status.setToolTip(str(exc))
        self.status.setStyleSheet("color:#f5be73")

    def run(self, title, fn, callback):
        if self.busy:
            return
        self.busy = True
        self.status.setStyleSheet("")
        self.status.setText(title + " ...")
        self.centralWidget().setEnabled(False)
        self.stack.setEnabled(False)
        self.playback.stop()
        self.cancel.clear()
        self.statusBar().setVisible(title == "Reviewing pack")
        project = self.project

        def execute():
            if project and title.startswith(
                (
                    "Reviewing pack",
                    "Saving",
                    "Importing",
                    "Exporting",
                    "Rendering",
                    "Publishing",
                    "Restoring",
                    "Renaming",
                )
            ):
                try:
                    return project.jobs.local(title, fn, self.cancel)
                finally:
                    project.recent_jobs = project.jobs.recent()
            return fn()

        task = self.pool.submit(execute)
        task.add_done_callback(lambda future: self.finished.emit(future, callback))

    def complete(self, task, callback):
        self.busy = False
        self.centralWidget().setEnabled(True)
        self.stack.setEnabled(bool(self.project))
        self.statusBar().hide()
        if self.project:
            self.show_jobs()
        if isinstance(task.exception(), CancelledError):
            self.status.setText("Review cancelled")
            return
        if task.exception():
            self.error(task.exception())
            return
        self.status.setText("Completed")
        try:
            callback(task.result())
        except (OSError, ValueError, KeyError) as exc:
            self.error(exc)

    def navigate(self, index):
        self.playback.stop()
        self.stack.setCurrentIndex(index)
        self.strip.setVisible(index == 4)
        if self.compact:
            self.inspector.show()
        self.update_plan()
        self.draw()

    def pick(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose a project")
        if folder:
            self.open_folder(Path(folder))

    def open_recent(self, index):
        if index:
            self.open_folder(Path(self.recent.itemText(index)))

    def open_folder(self, folder):
        if self.busy or not folder.is_dir():
            return
        if self.project and self.project.folder == folder:
            return
        if not (folder / ".gensprite").exists():
            if (
                QMessageBox.question(
                    self,
                    "Initialize project",
                    f"Create {folder / '.gensprite'} for original PNGs, revisions and exports?",
                )
                != QMessageBox.StandardButton.Yes
            ):
                return
        if not self.release():
            return
        self.run("Opening project", lambda: Project(folder), self.opened)

    def opened(self, project):
        self.project = project
        self.show_jobs()
        self.styles = list(project.state.styles)
        self.style_list.clear()
        self.style_list.addItems([s.name for s in self.styles])
        self.members = [m.model_copy() for m in project.state.pack]
        self.pack_images = dict(project.pack_images)
        self.list_members()
        self.tools.setEnabled(True)
        self.stack.setEnabled(True)
        self.project_name.setText(project.folder.name)
        self.project_name.setToolTip(str(project.folder))
        self.path_label.setText(str(project.store.root))
        recent = [str(project.folder)] + [
            self.recent.itemText(i)
            for i in range(1, self.recent.count())
            if self.recent.itemText(i) != str(project.folder)
        ]
        from datetime import datetime

        self.settings.setValue("recent", recent[:8])
        activity = self.settings.value("activity", {})
        activity[str(project.folder)] = datetime.now().strftime("%Y-%m-%d %H:%M")
        self.settings.setValue("activity", {p: activity.get(p, "") for p in recent[:8]})
        self.recent.clear()
        self.recent.addItems(["Recent projects"] + recent[:8])
        for i, folder in enumerate(recent[:8], 1):
            self.recent.setItemData(
                i,
                folder + "  /  Last opened " + activity.get(folder, ""),
                Qt.ItemDataRole.ToolTipRole,
            )
        self.scene = project.state.scene.model_copy(deep=True)
        self.sources = project.sources
        self.cell.setValue(self.scene.cell)
        style = project.state.style
        self.style_title.setText(style.name)
        self.style_name.setText(style.name)
        self.family.setCurrentText(style.family)
        self.camera.setCurrentText(style.camera)
        self.subject.setText(style.description)
        self.direction.setText(style.direction)
        self.palette.setText(", ".join(style.palette or []))
        self.reference_id = style.reference
        self.reference.setChecked(bool(style.reference))
        self.w.setValue(style.width)
        self.h.setValue(style.height)
        self.target.setCurrentText(project.state.target)
        self.motion.setText(project.state.motion)
        self.loop.setChecked(project.state.loop)
        for key, image, duration in project.poses:
            self.frames.append([key, image, duration])
            self.strip.addItem(QListWidgetItem(icon(image), f"{len(self.frames)} / {duration} ms"))
        self.restore_settings(project.state.settings)
        if self.frames:
            self.strip.setCurrentRow(0)
        self.canvas.set_zoom(0)
        self.nav.setCurrentRow(0)
        self.refresh(project.state.last)

    def refresh(self, selected=None):
        def loaded(result):
            self.library.clear()
            for info in result["assets"]:
                title = info["label"] or info["description"]
                item = QListWidgetItem(icon(info["thumb"]), title[:24] + "\n" + info["type"])
                item.setToolTip(title + "\n" + info["asset_id"])
                item.setData(Qt.ItemDataRole.UserRole, info["asset_id"])
                self.library.addItem(item)
                if info["asset_id"] == selected:
                    self.library.setCurrentItem(item)
            self.filter()
            self.status.setText(
                f"{self.library.count()} revisions shown"
                + ("  /  Limited to recent assets" if result["truncated"] else "  /  Local")
            )
            if selected and selected != self.key:
                self.load(selected)

        self.run("Reading library", self.project.library, loaded)

    def filter(self):
        for i in range(self.library.count()):
            item = self.library.item(i)
            item.setHidden(self.search.text().lower() not in (item.toolTip() + item.text()).lower())

    def select(self, item):
        key = item.data(Qt.ItemDataRole.UserRole)
        if key != self.key and not self.busy and self.confirm():
            self.load(key)

    def load(self, key):
        def show(result):
            manifest, self.image = result
            self.key = key
            self.manifest = manifest
            self.original = self.image.copy()
            self.history.clear()
            self.future.clear()
            self.dirty = False
            self.compare.setChecked(False)
            self.name.clear()
            self.crop[2].setValue(self.image.width)
            self.crop[3].setValue(self.image.height)
            self.mapped.setText(", ".join(manifest.palette))
            self.mapped.setCursorPosition(0)
            self.color.setText(manifest.palette[0])
            self.details.setText(
                f"{self.image.width} x {self.image.height}  /  "
                f"{len(manifest.palette)} colors   Pivot {manifest.pivot.x}, {manifest.pivot.y}"
                f"\n{manifest.description[:60]}"
            )
            self.draw()
            if self.save_after_load:
                self.save_after_load = False
                self.save()
                return
            if self.closing:
                QTimer.singleShot(0, self.close)
            self.status.setText("Saved  /  " + key)
            self.update_plan()

        self.run("Opening revision", lambda: self.project.store.load_sprite(key), show)

    def confirm(self):
        if not self.dirty:
            return True
        buttons = QMessageBox.StandardButton
        choice = QMessageBox.question(
            self,
            "Unsaved pixels",
            "Save as a new revision?",
            buttons.Save | buttons.Discard | buttons.Cancel,
        )
        if choice == buttons.Save:
            self.apply()
            return False
        if choice == buttons.Discard:
            self.reset()
            return True
        return False

    def release(self):
        if self.busy or not self.confirm():
            return False
        if self.project:
            if self.changed():
                buttons = QMessageBox.StandardButton
                choice = QMessageBox.question(
                    self,
                    "Project changes",
                    "Save project changes, including styles, pack, scene and frame strip?",
                    buttons.Save | buttons.Discard | buttons.Cancel,
                )
                if choice == buttons.Cancel:
                    return False
                if choice == buttons.Save:
                    self.save()
                    return False
            self.project.close()
        self.project = None
        self.image = self.original = self.key = self.clip = None
        self.sources = {}
        self.scene = Scene()
        self.hidden.clear()
        self.history.clear()
        self.future.clear()
        self.details.setText("Select a revision")
        self.search.clear()
        self.name.clear()
        self.mapped.clear()
        self.join.setText("Select a tile to inspect opposite edges.")
        self.style_title.setText("Local workspace")
        if hasattr(self, "destination"):
            del self.destination
        self.frames.clear()
        self.notes.clear()
        self.members.clear()
        self.pack_images.clear()
        self.members_list.clear()
        self.jobs.clear()
        self.pixel_draft = ""
        self.playback.stop()
        self.strip.clear()
        self.library.clear()
        self.tools.setEnabled(False)
        self.stack.setEnabled(False)
        self.project_name.setText("No project")
        self.status.setText("Offline")
        self.canvas.show_image(None)
        return True

    def closeEvent(self, event):
        if self.busy:
            event.ignore()
            return
        if not self.release():
            self.closing = self.busy
            event.ignore()
            return
        self.pool.shutdown(wait=True)
        event.accept()

    def pick_png(self):
        file, _ = QFileDialog.getOpenFileName(self, "Import PNG", "", "PNG (*.png)")
        if file:
            self.start_import(Path(file))

    def dragEnterEvent(self, event):
        if self.project and not self.busy and event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        if self.project and not self.busy:
            self.start_import(Path(event.mimeData().urls()[0].toLocalFile()))

    def start_import(self, path):
        if not self.confirm():
            return

        def read():
            raw = read_png(path)
            return raw, decode_png(raw, 4096).size

        self.run("Reading PNG", read, lambda data: self.import_dialog(path, *data))

    def import_dialog(self, path, raw, size):
        dialog = QDialog(self)
        dialog.setWindowTitle("Import PNG  /  " + path.name)
        dialog.finished.connect(dialog.deleteLater)
        layout = QFormLayout(dialog)
        native = max(size) <= 256
        mode = combo(["Exact native", "Prepare copy"] if native else ["Prepare copy"])
        width = number(min(256, size[0]) if native else self.w.value(), 8, 256)
        height = number(min(256, size[1]) if native else self.h.value(), 8, 256)
        padding = number(0, 0, 32)
        cutoff = number(128, 1)
        count = number(16, 1, 32)
        preview = Canvas()
        preview.setMinimumSize(320, 240)
        note = label("Original bytes retained")
        layout.addRow(f"Source {size[0]} x {size[1]}", mode)
        family = combo(list(GUIDES))
        family.setCurrentText(self.family.currentText())
        layout.addRow("Asset family", family)
        layout.addRow("Width / height", row(width, height))
        layout.addRow("Padding", padding)
        layout.addRow("Alpha cutoff", cutoff)
        layout.addRow("Maximum colors", count)
        layout.addRow(preview)
        layout.addRow(note)
        choices = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        choices.accepted.connect(dialog.accept)
        choices.rejected.connect(dialog.reject)
        layout.addRow(choices)
        timer = QTimer(dialog)
        timer.setSingleShot(True)
        options = {}
        pending = None
        ok = choices.button(QDialogButtonBox.StandardButton.Ok)
        check = QTimer(dialog)
        check.setInterval(25)

        def poll_preview():
            if pending is None or not pending.done():
                return
            check.stop()
            if pending.exception():
                note.setText(str(pending.exception())[:200])
                return
            image = pending.result()
            preview.show_image(image)
            note.setText(
                f"{image.width} x {image.height}  /  "
                f"{len(image.getcolors(65536))} RGBA values  /  Original retained"
            )
            ok.setEnabled(True)

        check.timeout.connect(poll_preview)

        def update():
            nonlocal pending
            exact = mode.currentText() == "Exact native"
            for widget in (width, height, padding, cutoff, count):
                widget.setEnabled(not exact)
            options.update(
                width=width.value(),
                height=height.value(),
                padding=padding.value(),
                alpha_cutoff=cutoff.value(),
                max_colors=count.value(),
            )
            ok.setEnabled(False)
            note.setText("Preparing preview...")
            pending = (
                self.pool.submit(decode_png, raw)
                if exact
                else self.pool.submit(preview_png, raw, *options.values(), None)
            )
            check.start()

        timer.timeout.connect(update)

        def delay():
            check.stop()
            if pending is not None:
                pending.cancel()
            choices.button(QDialogButtonBox.StandardButton.Ok).setEnabled(False)
            timer.start(180)

        for widget in (width, height, padding, cutoff, count):
            widget.valueChanged.connect(delay)
        mode.currentIndexChanged.connect(delay)
        update()
        if not dialog.exec():
            pending.cancel()
            return
        exact = mode.currentText() == "Exact native"

        asset_type = family.currentText()

        def commit():
            if exact:
                return self.project.import_file(raw, path.stem, asset_type)
            import base64

            return prepare_sprite(
                self.project.store,
                image=base64.b64encode(raw).decode(),
                display_name=path.stem,
                asset_type=asset_type,
                **options,
            )["asset_id"]

        self.run("Importing", commit, self.refresh)

    def set_reference(self, checked):
        self.reference_id = self.key if checked else None
        if checked and not self.key:
            self.reference.setChecked(False)
            self.error("Select a library revision first")

    def current_style(self):
        return Style(
            name=self.style_name.text(),
            description=self.subject.text(),
            family=self.family.currentText(),
            camera=self.camera.currentText(),
            width=self.w.value(),
            height=self.h.value(),
            direction=self.direction.text(),
            palette=[c.strip() for c in self.palette.text().split(",")]
            if self.palette.text()
            else None,
            reference=self.reference_id,
        )

    @guarded
    def brief(self):
        style = self.current_style()
        result = sprite_art_brief(
            style.description,
            style.width,
            style.height,
            style.camera,
            style.palette,
            style.direction or None,
            style.family,
        )
        result["reference"] = style.reference
        QApplication.clipboard().setText(json.dumps(result, indent=2))
        self.status.setText("Brief copied  /  No artwork generated")

    def changed(self):
        state = self.project.state
        try:
            return (
                state.style != self.current_style()
                or state.styles != self.styles
                or state.pack != self.members
                or state.settings != self.clip_settings()
                or state.scene != self.scene
                or state.target != self.target.currentText()
                or state.motion != self.motion.text()
                or state.loop != self.loop.isChecked()
                or state.poses != [(key, d) for key, _, d in self.frames if key]
            )
        except ValueError:
            return True

    @guarded
    def save(self):
        if not self.project:
            return
        if self.dirty:
            self.save_after_load = True
            self.apply()
            return
        state = self.project.state.model_copy(
            update=dict(
                scene=self.scene.model_copy(deep=True),
                last=self.key,
                style=self.current_style(),
                styles=list(self.styles),
                pack=[m.model_copy() for m in self.members],
                settings=self.clip_settings(),
                target=self.target.currentText(),
                motion=self.motion.text(),
                loop=self.loop.isChecked(),
                poses=[(key, d) for key, _, d in self.frames if key],
            )
        )

        def done(_):
            self.project.state = state
            self.style_title.setText(state.style.name)
            self.status.setText("Project saved")
            if self.closing:
                QTimer.singleShot(0, self.close)

        self.run("Saving", lambda: self.project.save(state), done)

    def rename(self):
        if self.key:
            name = self.name.text()
            self.run(
                "Labeling",
                lambda: self.project.catalog.update_asset_label(self.key, name),
                lambda _: self.refresh(),
            )

    def compare_parent(self):
        if self.key:
            self.compare_source(self.manifest.parent_asset_id)

    def compare_reference(self):
        self.compare_source(self.reference_id)

    def compare_source(self, reference):
        if not reference or not self.key:
            return self.error("Choose a saved revision and a reference first")

        def show(result):
            left = result[1]
            right = self.image
            board = Image.new(
                "RGBA", (left.width + right.width + 4, max(left.height, right.height))
            )
            board.paste(left, (0, board.height - left.height))
            board.paste(right, (left.width + 4, board.height - right.height))
            self.canvas.show_image(board)
            self.status.setText("Reference on left   /   Current on right   /   Equal scale")

        self.run("Comparing", lambda: self.project.store.load_sprite(reference), show)

    def publish(self):
        if not self.key or self.dirty:
            return self.error("Select a saved master to publish")
        from .library import build_asset_library

        self.run(
            "Publishing master and related clips",
            lambda: build_asset_library(self.project.store, [self.key]),
            lambda result: self.delivered(Path(result["gallery_path"]).parent),
        )

    def review(self):
        if self.key:

            def show(result):
                report, png = result
                dialog = QDialog(self)
                dialog.finished.connect(dialog.deleteLater)
                layout = QVBoxLayout(dialog)
                pic = QPixmap()
                pic.loadFromData(png)
                view = QLabel()
                view.setPixmap(pic)
                scroll = QScrollArea()
                scroll.setWidget(view)
                layout.addWidget(scroll)
                layout.addWidget(
                    label(
                        " ".join(report["observations"][:3]) or "Inspect pixels at gameplay size."
                    )
                )
                dialog.resize(760, 580)
                dialog.exec()

            self.run(
                "Reviewing saved pixels", lambda: review_asset(self.project.store, self.key), show
            )

    def restore(self):
        if self.key and self.confirm():
            parent = self.manifest.parent_asset_id
            if not parent:
                return self.error("No parent revision")
            self.run(
                "Restoring",
                lambda: rollback_asset(self.project.store, self.key, parent),
                lambda result: self.refresh(result["asset_id"]),
            )

    def draw(self):
        page = self.nav.currentRow()
        self.canvas.step = self.scene.cell if page == 5 else 1
        image = self.original if self.compare.isChecked() and page == 2 else self.image
        self.canvas.anchor = None
        if page == 8:
            image = self.pack_preview()
        elif page == 5:
            image = self.scene.render(self.sources, self.hidden)
        elif page == 4 and self.frames:
            index = max(0, self.strip.currentRow())
            image = self.frames[index][1]
            if self.onion.isChecked() and index:
                image = Image.blend(image, self.frames[index - 1][1], 0.3)
            if self.repeat_motion.isChecked():
                image = self.repeated(image)
            elif self.effects.isChecked():
                image = effect_compare(image)
            elif self.guides.isChecked():
                self.canvas.anchor = (
                    self.pivot_x.value(),
                    self.pivot_y.value(),
                    self.ground.value(),
                )
        self.canvas.show_image(image)

    def choose_color(self):
        color = QColorDialog.getColor(parent=self)
        if color.isValid():
            self.color.setText(color.name())

    def remember(self):
        self.history = (self.history + [self.image.copy()])[-40:]
        self.future.clear()
        self.dirty = True
        self.compare.setChecked(False)
        self.status.setText("Unsaved pixels  /  Apply as revision")

    def undo(self, redo):
        if self.nav.currentRow() != 2:
            return
        source, destination = (self.future, self.history) if redo else (self.history, self.future)
        if source:
            destination.append(self.image)
            self.image = source.pop()
            self.dirty = self.image != self.original
            self.status.setText("Unsaved pixels" if self.dirty else "Original pixels")
            self.draw()

    def reset(self):
        if self.key:
            self.image = self.original.copy()
            self.history.clear()
            self.future.clear()
            self.dirty = False
            self.status.setText("Original pixels")
            self.draw()

    @guarded
    def mark(self, x, y, first):
        if not self.key:
            return
        if self.nav.currentRow() == 5:
            layer = self.layer.currentIndex()
            cell = self.scene.cell
            action = self.brush.currentText()
            if action == "Tile" and cell != self.cell.value():
                return self.error("Inspect the tile grid before painting")
            if self.dirty:
                return self.error("Apply or discard the current pixel edit before placing it")
            if action == "Inspect source":
                if first:
                    for item in self.scene.placements:
                        if (item.x, item.y, item.layer) == (
                            x // cell,
                            y // cell,
                            layer,
                        ) and self.confirm():
                            self.nav.setCurrentRow(2)
                            self.load(item.asset)
                            break
                return
            item = Placement(
                asset=self.key,
                x=x // cell,
                y=y // cell,
                layer=layer,
                tile=self.tile.value() if action == "Tile" else None,
                offset=self.offset.value(),
                spacing=self.spacing.value(),
                pinned=self.pin.isChecked(),
                flip=self.mirror.isChecked(),
            )
            item.bounds(self.original, cell)
            self.scene.place(item, action == "Erase")
            self.sources[self.key] = self.original
            self.sources = {p.asset: self.sources[p.asset] for p in self.scene.placements}
            self.status.setText("Scene changed  /  Save project")
            self.draw()
            return
        if self.nav.currentRow() != 2 or self.compare.isChecked():
            return
        tool = self.tool.currentText()
        if tool == "Picker":
            self.color.setText("#%02X%02X%02X" % self.image.getpixel((x, y))[:3])
            return
        if tool == "Fill" and not first:
            return
        from .pixels import parse_rgb

        color = (0, 0, 0, 0) if tool == "Eraser" else (*parse_rgb(self.color.text()), 255)
        if first:
            self.remember()
        if tool == "Fill":
            ImageDraw.floodfill(self.image, (x, y), color)
        else:
            self.image.putpixel((x, y), color)
        self.draw()

    def flip(self):
        if self.key:
            self.remember()
            self.image = self.image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            self.draw()

    @guarded
    def remap(self):
        if self.key:
            image = apply_palette(self.image, [c.strip() for c in self.mapped.text().split(",")])
            self.remember()
            self.image = image
            self.draw()

    def crop_image(self):
        if self.key:
            x, y, w, h = [spin.value() for spin in self.crop]
            if x + w > self.image.width or y + h > self.image.height:
                return self.error("Selection extends beyond image")
            self.remember()
            self.image = self.image.crop((x, y, x + w, y + h))
            self.draw()

    def apply(self):
        if not self.dirty:
            return
        key = self.key
        image = self.image.copy()

        def done(new):
            if image.size == self.original.size:
                self.scene.follow(key, new, image)
                if any(p.asset == new for p in self.scene.placements):
                    self.sources[new] = image
            self.dirty = False
            self.sources = {p.asset: self.sources[p.asset] for p in self.scene.placements}
            self.refresh(new)

        self.run("Saving revision", lambda: self.project.revise(key, image), done)

    @staticmethod
    def repeated(tile):
        image = Image.new("RGBA", (tile.width * 3, tile.height * 3))
        for i in range(9):
            image.paste(tile, (i % 3 * tile.width, i // 3 * tile.height))
        return image

    @guarded
    def repeat(self):
        if not self.key:
            return
        cell = self.cell.value()
        if self.scene.placements and self.scene.cell != cell:
            raise ValueError("Existing mappings use a different cell size")
        item = Placement(
            asset=self.key,
            x=0,
            y=0,
            layer=0,
            tile=self.tile.value(),
            offset=self.offset.value(),
            spacing=self.spacing.value(),
        )
        box = item.bounds(self.original, cell)
        tile = self.original.crop(box)
        self.scene.cell = cell
        image = self.repeated(tile)
        diff = edge_differences(tile)
        self.join.setText(
            f"Bounds {box}\nLeft/right at y {diff['left_right_y'][:10]}"
            f"\nTop/bottom at x {diff['top_bottom_x'][:10]}"
        )
        self.canvas.show_image(image)

    @guarded
    def edges(self):
        if not self.key:
            return
        cell = self.cell.value()
        item = Placement(
            asset=self.key,
            x=0,
            y=0,
            layer=0,
            tile=self.tile.value(),
            offset=self.offset.value(),
            spacing=self.spacing.value(),
        )
        tile = self.original.crop(item.bounds(self.original, cell))
        # Align the left/right join horizontally and top/bottom join vertically.
        top = Image.new("RGBA", (cell * 2, cell))
        top.paste(tile, (0, 0))
        top.paste(tile, (cell, 0))
        board = Image.new("RGBA", (cell * 2, cell * 3 + 2))
        board.paste(top, (0, 0))
        for y in (cell + 2, cell * 2 + 2):
            board.paste(tile, (cell // 2, y))
        self.canvas.show_image(board)
        self.status.setText("Upper pair: left/right join. Lower pair: top/bottom join.")

    def visibility(self, visible):
        index = self.layer.currentIndex()
        if visible:
            self.hidden.discard(index)
        else:
            self.hidden.add(index)
        self.draw()

    def layer_changed(self, index):
        self.visible.setChecked(index not in self.hidden)

    def patch(self):
        self.run(
            "Verifying patch", lambda: export_scene(self.project.store, self.scene), self.delivered
        )

    def snapshot(self):
        path = QFileDialog.getExistingDirectory(self, "Open exported scene folder")
        if not path:
            return

        def show(image):
            dialog = QDialog(self)
            dialog.finished.connect(dialog.deleteLater)
            dialog.setWindowTitle("Snapshot  /  Read only")
            view = Canvas()
            view.show_image(image)
            QVBoxLayout(dialog).addWidget(view)
            dialog.resize(780, 500)
            dialog.exec()

        def render():
            scene, sources = open_snapshot(Path(path))
            return scene.render(sources)

        self.run("Reading snapshot", render, show)

    def append_frame(self):
        if not self.key or self.dirty:
            return self.error("Select a saved revision first")
        if len(self.frames) >= 16:
            return self.error("16 frames maximum")
        if self.frames and self.original.size != self.frames[0][1].size:
            return self.error("Frame dimensions must match")
        self.snap_duration()
        if not self.frames:
            self.restore_settings(
                ClipSettings(pivot=self.manifest.pivot, ground_y=self.original.height - 1)
            )
        self.notes.append("")
        self.frames.append([self.key, self.original, self.duration.value()])
        self.clip = None
        self.strip.addItem(
            QListWidgetItem(icon(self.original), f"{len(self.frames)} / {self.duration.value()} ms")
        )
        self.strip.setCurrentRow(len(self.frames) - 1)

    def remove_frame(self):
        self.playback.stop()
        i = self.strip.currentRow()
        if i >= 0:
            self.strip.blockSignals(True)
            self.frames.pop(i)
            self.notes.pop(i)
            if not self.frames:
                self.restore_settings(ClipSettings())
            self.strip.takeItem(i)
            self.strip.blockSignals(False)
            self.clip = None
            self.scrub(self.strip.currentRow())

    def update_strip(self):
        for i, (key, _, duration) in enumerate(self.frames):
            item = self.strip.item(i)
            item.setText(f"{i + 1} / {duration} ms")
            item.setToolTip(key or "Template pose")

    def scrub(self, index):
        if self.strip.count() == len(self.frames):
            self.update_strip()
        if 0 <= index < len(self.frames):
            self.duration.blockSignals(True)
            self.duration.setValue(self.frames[index][2])
            self.note.setText(self.notes[index] if index < len(self.notes) else "")
            self.duration.blockSignals(False)
        self.draw()

    def snap_duration(self):
        self.duration.setValue(round(self.duration.value() / 10) * 10)

    def retime(self, value):
        if self.frames:
            self.frames[self.strip.currentRow()][2] = value
            self.update_strip()
            self.clip = None

    def play(self):
        if self.frames:
            self.strip.setCurrentRow(0)
            self.playback.start(self.frames[0][2])

    def advance(self):
        i = self.strip.currentRow() + 1
        if i >= len(self.frames):
            if not self.loop.isChecked():
                return
            i = 0
        if self.frames:
            self.strip.setCurrentRow(i)
            self.playback.start(self.frames[i][2])

    @guarded
    def save_clip(self):
        if not self.frames:
            return self.error("Append saved revisions first")
        if any(not f[0] for f in self.frames):
            return self.error("Template clips are read-only. Use saved sprite poses to edit.")
        request = FrameAnimationRequest(
            asset_id=self.frames[0][0],
            frame_asset_ids=[f[0] for f in self.frames],
            name=self.motion.text(),
            durations_ms=[f[2] for f in self.frames],
            loop=self.loop.isChecked(),
            settings=self.clip_settings(),
            allow_duplicate_frames=True,
        )

        def saved(result):
            self.clip = result["animation_id"]
            self.status.setText("Saved clip  /  " + self.clip)

        self.run("Saving clip", lambda: self.project.store.assemble_animation(request), saved)

    def clips(self):
        def choose(result):
            clips = result["animations"]
            if not clips:
                return self.error("No saved clips for this source")
            from PySide6.QtWidgets import QInputDialog

            names = [c["motion"] + "  " + c["animation_id"] for c in clips]
            choice, ok = QInputDialog.getItem(self, "Saved clips", "Motion", names, 0, False)
            if not ok:
                return
            clip = clips[names.index(choice)]
            if (
                self.frames
                and self.changed()
                and QMessageBox.question(
                    self, "Replace strip", "Replace your current frame strip with this clip?"
                )
                != QMessageBox.StandardButton.Yes
            ):
                return
            self.playback.stop()
            self.motion.setText(clip["motion"])
            self.loop.setChecked(clip["loop"])
            self.frames.clear()
            self.notes.clear()
            self.strip.clear()
            for path, record in zip(clip["frame_paths"], clip["frames"], strict=True):
                with Image.open(path) as image:
                    frame = image.copy()
                self.frames.append([record["source_asset_id"], frame, record["duration_ms"]])
                self.strip.addItem(QListWidgetItem(icon(frame), str(record["duration_ms"]) + " ms"))
            self.restore_settings(ClipSettings.model_validate(clip.get("settings", {})))
            self.strip.setCurrentRow(0)
            self.clip = clip["animation_id"]

        self.run(
            "Loading clips", lambda: self.project.catalog.list_animation_outputs(self.key), choose
        )

    def output_id(self):
        return self.clip if self.delivery.currentIndex() else self.key

    def update_plan(self):
        if self.project:
            target = self.target.currentText()
            if target == "generic":
                detail = "Use the PNGs in any compatible engine. Frame data is in import.json."
            elif target == "godot":
                detail = "Includes SpriteFrames and a loader."
            else:
                detail = f"Includes a {target} loader example. Adapt it to your project."
            destination = str(self.project.store.root / "exports")
            self.plan.setToolTip(destination)
            wrapped = destination.replace("\\", "\\\u200b").replace("/", "/\u200b")
            self.plan.setText(
                f"{self.output_id() or 'Select a saved asset'}\n"
                f"{wrapped}\nNew package directory\n"
                "PNG sources, import.json, export.json and package.zip. "
                f"{detail} Draft edits are excluded."
            )

    def export(self):
        key = self.output_id()
        if not key:
            return self.error("Select a saved revision or clip")
        target = self.target.currentText()
        self.run(
            "Exporting",
            lambda: self.project.exports.export_asset(key, target),
            lambda result: self.delivered(Path(result["directory"])),
        )

    def delivered(self, folder):
        self.destination = folder
        self.status.setText("Exported  /  " + str(folder))

    def reveal(self):
        QDesktopServices.openUrl(
            QUrl.fromLocalFile(str(getattr(self, "destination", self.project.store.root)))
        )


def main():
    app = QApplication(sys.argv)
    window = Studio()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
