"""Device-pixel-aligned canvas with integer zoom and source coordinates."""

from PIL import Image
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import QWidget


def qimage(image: Image.Image) -> QImage:
    data = image.convert("RGBA").tobytes()
    return QImage(data, *image.size, QImage.Format.Format_RGBA8888).copy()


class Canvas(QWidget):
    mark = Signal(int, int, bool)
    hover = Signal(str)
    scaleChanged = Signal(str)

    def __init__(self):
        super().__init__()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.picture = QImage()
        self.zoom = 0
        self.offset = QPointF()
        self.background = "Checker"
        self.anchor = None
        self.grid = False
        self.step = 1
        self.space = False
        self.drag = None

    def show_image(self, image):
        self.picture = qimage(image) if image else QImage()
        self.update()

    def geometry_for_image(self):
        dpr = self.devicePixelRatioF()
        fit = (
            min(
                self.width() * dpr / max(1, self.picture.width()),
                self.height() * dpr / max(1, self.picture.height()),
            )
            * 0.88
        )
        z = self.zoom or (min(32, int(fit)) if fit >= 1 else fit)
        center = QPointF(self.width() / 2, self.height() / 2) + self.offset
        origin = QPointF(
            round(center.x() * dpr - self.picture.width() * z / 2) / dpr,
            round(center.y() * dpr - self.picture.height() * z / 2) / dpr,
        )
        return origin, z / dpr

    def set_zoom(self, value, anchor=None):
        if anchor is not None and not self.picture.isNull():
            origin, old = self.geometry_for_image()
            pos = (anchor - origin) / old
            self.zoom = value
            origin, new = self.geometry_for_image()
            self.offset += anchor - origin - pos * new
        else:
            self.zoom = value
            self.offset = QPointF()
        self.scaleChanged.emit(f"{value}x" if value else "Fit")
        self.update()

    def wheelEvent(self, event):
        step = 1 if event.angleDelta().y() > 0 else -1
        z = round(self.geometry_for_image()[1] * self.devicePixelRatioF())
        self.set_zoom(max(1, min(64, z + step)), event.position())

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Space:
            self.space = True
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        else:
            super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        if event.key() == Qt.Key.Key_Space:
            self.space = False
            self.unsetCursor()

    def focusOutEvent(self, event):
        self.space = False
        self.drag = None
        self.unsetCursor()
        super().focusOutEvent(event)

    def mousePressEvent(self, event):
        if self.space or event.button() == Qt.MouseButton.MiddleButton:
            self.drag = event.position()
        elif event.button() == Qt.MouseButton.LeftButton:
            self.locate(event.position(), True, True)

    def mouseReleaseEvent(self, event):
        self.drag = None

    def mouseMoveEvent(self, event):
        if self.drag is not None:
            self.offset += event.position() - self.drag
            self.drag = event.position()
            self.update()
        else:
            self.locate(event.position(), bool(event.buttons() & Qt.MouseButton.LeftButton), False)

    def locate(self, pos, draw, first):
        origin, z = self.geometry_for_image()
        point = (pos - origin) / z
        if 0 <= point.x() < self.picture.width() and 0 <= point.y() < self.picture.height():
            x, y = int(point.x()), int(point.y())
            self.hover.emit(f"x {x}   y {y}")
            if draw:
                self.mark.emit(x, y, first)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#171b20"))
        if self.picture.isNull():
            painter.setPen(QColor("#bfcacb"))
            painter.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter,
                "Open a project and import a PNG\nor select a revision in Library",
            )
            return
        origin, z = self.geometry_for_image()
        rect = QRectF(origin.x(), origin.y(), self.picture.width() * z, self.picture.height() * z)
        painter.setClipRect(rect)
        if self.background == "Checker":
            painter.fillRect(rect, QColor("#3a4148"))
            for y in range(0, self.height(), 12):
                for x in range(y % 24, self.width(), 24):
                    painter.fillRect(x, y, 12, 12, QColor("#454d55"))
        else:
            painter.fillRect(rect, QColor(self.background))
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        painter.drawImage(rect, self.picture)
        if self.anchor:
            x, y, ground = self.anchor
            painter.setPen(QPen(QColor("#efbc78"), 0))
            gy = origin.y() + (ground + 1) * z
            painter.drawLine(QPointF(rect.left(), gy), QPointF(rect.right(), gy))
            point = origin + QPointF((x + 0.5) * z, (y + 0.5) * z)
            painter.setPen(QPen(QColor("#88e3c1"), 2))
            painter.drawLine(point - QPointF(6, 0), point + QPointF(6, 0))
            painter.drawLine(point - QPointF(0, 6), point + QPointF(0, 6))
        gap = z * self.step
        if self.grid and gap >= 4:
            painter.setPen(QPen(QColor(186, 241, 225, 90), 0))
            x = origin.x() % gap
            while x < self.width():
                painter.drawLine(QPointF(x, 0), QPointF(x, self.height()))
                x += gap
            y = origin.y() % gap
            while y < self.height():
                painter.drawLine(QPointF(0, y), QPointF(self.width(), y))
                y += gap
