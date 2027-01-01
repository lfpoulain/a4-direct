"""Small Qt controls and a zoomable view of the exact one-bit page."""

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from pages import A4

INK, MUTED, BLUE = "#172843", "#61718b", "#2859da"
ICONS = {
    "open": "M3 9V6a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2 M3 19l-1-8h20l-2 8a1 1 0 0 1-1 1H5a2 2 0 0 1-2-1",
    "bluetooth": "M6 6l12 12-6 4V2l6 4L6 18",
    "scan": "M3 8V5a2 2 0 0 1 2-2h3m8 0h3a2 2 0 0 1 2 2v3M3 16v3a2 2 0 0 0 2 2h3m8 0h3a2 2 0 0 0 2-2v-3 M7 12h10M12 7v10",
    "refresh": "M20 6v5h-5 M20 11a8 8 0 1 0-2 7",
    "windows": "M3 3h7.5v7.5H3z M13.5 3H21v7.5h-7.5z M3 13.5h7.5V21H3z M13.5 13.5H21V21h-7.5z",
    "print": "M6 8V3h12v5 M6 17H3a1 1 0 0 1-1-1v-6a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v6a1 1 0 0 1-1 1h-3 M6 14h12v7H6z M17 11h1",
    "save": "M12 3v12 M7 10l5 5 5-5 M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4",
    "left": "M14.5 6l-6 6 6 6",
    "right": "M9.5 6l6 6-6 6",
    "close": "M6 6l12 12M6 18L18 6",
    "minus": "M5 12h14",
    "plus": "M5 12h14M12 5v14",
    "rotate": "M3 12a9 9 0 1 0 3-6.7L3 8m0-6v6h6",
    "fit": "M3 8V3h5m8 0h5v5M3 16v5h5m8 0h5v-5 M9 7h6v10H9z",
    "file": "M6 2h8l5 5v15H5V2zM14 2v6h5 M9 12h6m-6 4h6",
    "inbox": "M3 12l3-8h12l3 8v7H3zM3 12h5l2 3h4l2-3h5",
}

LOGO = """<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">
<rect x="1" y="1" width="62" height="62" rx="16" fill="#2859da"/>
<path d="M22 10h17l10 10v27H22Z" fill="white"/>
<path d="M39 10v11h10" fill="#a5ceff"/>
<path d="M15 19v34h25" fill="none" stroke="#a5ceff" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>
<path d="M29 30h13m-13 7h8" stroke="#2859da" stroke-width="3.5" stroke-linecap="round"/></svg>"""

# The idle illustration is part of the drop target.
EMPTY = """<svg xmlns="http://www.w3.org/2000/svg" width="216" height="170" viewBox="0 0 216 170">
<ellipse cx="107" cy="145" rx="75" ry="9" fill="#d8e2f5" />
<g fill="none" stroke="#7097f7" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">
<path d="M29 45v12m-6-6h12m146-30v14m-7-7h14m-2 86v8m-4-4h8"/>
<circle cx="46" cy="19" r="3" /><circle cx="20" cy="103" r="2" /></g>
<g stroke="#203c72" stroke-linecap="round" stroke-linejoin="round" stroke-width="2.6">
<rect x="51" y="50" width="113" height="51" rx="6" fill="#91b4ff"/>
<path d="M65 70V11h64l21 21v38" fill="#fff"/><path d="M129 11v21h21" fill="#b9d1ff"/>
<path d="M79 29h32m-32 10h47M79 49h32" fill="none" stroke="#7398eb" stroke-width="3.2"/>
<rect x="33" y="63" width="149" height="61" rx="13" fill="#fff"/>
<path d="M34 88H181v24a12 12 0 0 1-12 12H46a12 12 0 0 1-12-12Z" fill="#4678ef"/>
<circle cx="50" cy="76" r="3" fill="#4dd8b5"/><path d="M147 76h18"/>
<rect x="53" y="100" width="109" height="13" rx="5" fill="#203c72"/>
<path d="M65 107h85l7 37H58z" fill="#fff"/>
<path d="M78 120h57m-58 10h34" stroke="#b1caff" stroke-width="3.5"/></g></svg>"""

STYLE = """
QWidget { color: #172843; font: 14px "Segoe UI"; outline-color: #2859da; }
QWidget#app, QFrame#bar, QFrame#sidebar, QFrame#tools, QDialog, QScrollArea, QWidget#fields {
    background: white; border: 0;
}
QFrame#bar { border-bottom: 1px solid #dfe5ef; }
QFrame#tools { border-top: 1px solid #dfe5ef; }
QFrame#sidebar { border-left: 1px solid #dfe5ef; }
QFrame#divider { background: #e4e9f1; }
QLabel { background: transparent; }
QLabel#brand { font: 700 22px "Segoe UI"; letter-spacing: -0.8px; }
QLabel#title { font: 650 23px "Segoe UI"; letter-spacing: -0.5px; }
QLabel#heading { font: 650 16px "Segoe UI"; }
QLabel#muted { color: #61718b; font-size: 13px; }
QLabel#field { font: 600 13px "Segoe UI"; color: #465974; }
QLabel#error { color: #ad4323; font-size: 13px; }
QLabel#status { color: #13745e; font-size: 13px; }
QLabel#badge { font: 600 12px "Segoe UI"; background: #ebf1ff; color: #2859da; padding: 3px 7px; border-radius: 5px; }
QPushButton, QLineEdit, QComboBox {
    background: #fff; border: 1px solid #d5ddea; border-radius: 7px; padding: 0px 10px; min-height: 34px;
    selection-background-color: #2859da; selection-color: white;
}
QLineEdit:focus, QComboBox:focus, QPushButton:focus { border-color: #6790f8; }
QLineEdit:disabled, QComboBox:disabled { background: #f5f7fb; color: #8593a9; }
QPushButton { font: 600 13px "Segoe UI"; padding: 0 13px; }
QPushButton:hover { background: #f2f6ff; border-color: #b6c8ef; }
QPushButton:pressed { background: #e8efff; }
QPushButton#primary { background: #2859da; border: 1px solid #2859da; color: white; }
QPushButton#primary:hover { background: #1b49c5; }
QPushButton#primary:pressed { background: #173da4; }
QPushButton#primary:focus { border-color: #112d74; }
QPushButton#flat { background: transparent; border: 1px solid transparent; padding: 0 6px; min-height: 30px; }
QPushButton#flat:hover { background: #edf2fb; }
QPushButton#flat:focus { border-color: #a7bffb; }
QPushButton:disabled { background-color: #f7f8fb; color: #a5afbf; border-color: #e6eaf2; }
QPushButton#primary:disabled { background: #e5ebf5; color: #8998b0; border-color: #e5ebf5; }
QFrame#segments { background-color: #eff3f9; border-radius: 8px; }
QPushButton#option { background: transparent; color: #566a87; border: 1px solid transparent; min-height: 29px; padding: 0 6px; border-radius: 6px; }
QPushButton#option:checked { background: white; border-color: #d7e1f4; color: #2859da; }
QPushButton#option:focus { border-color: #9cbafb; }
QPushButton#option:disabled { color: #8895a8; }
QComboBox { padding-right: 7px; }
QComboBox::drop-down { width: 25px; border: 0; }
QComboBox::down-arrow { image: none; }
QComboBox QAbstractItemView { background: white; selection-background-color: #e8efff; selection-color: #2859da; }
QSlider { min-height: 19px; }
QSlider::groove:horizontal { height: 5px; background: #e6ebf4; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #3669e8; border-radius: 2px; }
QSlider::handle:horizontal { background: white; border: 2px solid #2859da; width: 12px; margin: -5px 0; border-radius: 7px; }
QProgressBar { background: #e9effa; border: none; border-radius: 3px; max-height: 6px; }
QProgressBar::chunk { background: #2859da; border-radius: 3px; }
QToolTip { color: #fff; background: #172843; border: none; padding: 4px; }
"""


def svg(data, width, height):
    canvas = QPixmap(width * 2, height * 2)
    canvas.fill(Qt.GlobalColor.transparent)
    painter = QPainter(canvas)
    QSvgRenderer(data.encode()).render(painter)
    painter.end()
    canvas.setDevicePixelRatio(2)
    return canvas


def icon(key, color=INK):
    path = ICONS[key]
    data = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
        f'<path d="{path}" fill="none" stroke="{color}" stroke-width="1.85" '
        'stroke-linecap="round" stroke-linejoin="round"/></svg>'
    )
    return QIcon(svg(data, 20, 20))


def frame(name):
    result = QFrame()
    result.setObjectName(name)
    return result


def line():
    widget = frame("divider")
    widget.setFixedHeight(1)
    return widget


def box(parent=None, margins=(0, 0, 0, 0), gap=8, horizontal=False):
    layout = QHBoxLayout(parent) if horizontal else QVBoxLayout(parent)
    layout.setContentsMargins(*margins)
    layout.setSpacing(gap)
    return layout


def row(*items, gap=8):
    layout = box(horizontal=True, gap=gap)
    for item in items:
        if item is None:
            layout.addStretch()
        else:
            layout.addWidget(item)
    return layout


def label(text="", kind="", wrap=False):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setObjectName(kind)
    widget.setWordWrap(wrap)
    return widget


def button(text, callback, symbol=None, style="", tip=""):
    widget = QPushButton(" " + text if text and symbol else text)
    widget.setObjectName(style)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if symbol:
        widget.setIcon(icon(symbol, "white" if style == "primary" else INK))
        widget.setIconSize(QSize(17, 17))
    if not text:
        widget.setFixedWidth(32 if style == "flat" else 36)
        widget.setAccessibleName(tip)
    if tip:
        widget.setToolTip(tip)
    if callback:
        widget.clicked.connect(callback)
    return widget


class Choice(QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(MUTED if self.isEnabled() else "#b1bdcf"), 1.6))
        x, y = self.width() - 16, self.height() // 2
        p.drawPolyline([QPointF(x - 4, y - 2), QPointF(x, y + 2), QPointF(x + 4, y - 2)])
        p.end()


class Segments(QFrame):
    def __init__(self, names, index=0):
        super().__init__()
        self.setObjectName("segments")
        self.group = QButtonGroup(self)
        layout = box(self, (3, 3, 3, 3), 2, True)
        for i, name in enumerate(names):
            option = button(name, None, style="option")
            option.setCheckable(True)
            self.group.addButton(option, i)
            layout.addWidget(option, 1)
        self.group.button(index).setChecked(True)

    @property
    def index(self):
        return self.group.checkedId()


class Preview(QWidget):
    zoomChanged = Signal(int)

    def __init__(self, choose):
        super().__init__()
        self.image = QImage()
        self.tile = QPixmap(18, 18)
        self.tile.fill(QColor("#f1f5fb"))
        painter = QPainter(self.tile)
        painter.setPen(QColor("#d2deef"))
        painter.drawPoint(9, 9)
        painter.end()
        self.drag = None
        self.reset()
        self.placeholder = QWidget()
        empty = box(self.placeholder, gap=9)
        empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        art = label()
        art.setPixmap(svg(EMPTY, 204, 161))
        art.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty.addWidget(art)
        for text, kind in (("Déposez un document ici", "title"), ("PDF, PNG, JPEG, WebP, BMP ou TIFF", "muted")):
            title = label(text, kind)
            title.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.addWidget(title)
        empty.addSpacing(13)
        browse = button("Choisir un fichier", choose, "open", "primary", "Ctrl+O")
        browse.setMinimumHeight(40)
        empty.addWidget(browse, alignment=Qt.AlignmentFlag.AlignHCenter)
        box(self).addWidget(self.placeholder)

    def display(self, image, reset=True):
        if image is None:
            self.image = QImage()
        else:
            data = image.convert("L").tobytes()
            self.image = QImage(data, image.width, image.height, image.width, QImage.Format.Format_Grayscale8).copy()
        self.thumbnail = QImage()
        self.placeholder.setVisible(image is None)
        if reset:
            self.reset()
        self.update()

    def reset(self):
        self.zoom = 1.0
        self.offset = QPointF()
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.zoomChanged.emit(100)
        self.update()

    def magnify(self, factor):
        if self.image.isNull():
            return
        before = self.zoom
        self.zoom = min(10.0, max(1.0, before * factor))
        self.offset *= self.zoom / before
        self.setCursor(Qt.CursorShape.OpenHandCursor if self.zoom > 1 else Qt.CursorShape.ArrowCursor)
        self.zoomChanged.emit(round(self.zoom * 100))
        self.update()

    def wheelEvent(self, event):
        self.magnify(1.25 if event.angleDelta().y() > 0 else 0.8)

    def mousePressEvent(self, event):
        if self.zoom > 1:
            self.drag = event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self.drag is not None:
            self.offset += event.position() - self.drag
            self.drag = event.position()
            self.update()

    def mouseReleaseEvent(self, event):
        self.drag = None
        if self.zoom > 1:
            self.setCursor(Qt.CursorShape.OpenHandCursor)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.drawTiledPixmap(self.rect(), self.tile)
        if not self.image.isNull():
            scale = min((self.width() - 52) / A4[0], (self.height() - 46) / A4[1]) * self.zoom
            w, h = A4[0] * scale, A4[1] * scale
            dx, dy = max(0, (w - self.width()) / 2 + 20), max(0, (h - self.height()) / 2 + 20)
            self.offset = QPointF(max(-dx, min(dx, self.offset.x())), max(-dy, min(dy, self.offset.y())))
            cx, cy = self.width() / 2 + self.offset.x(), self.height() / 2 + self.offset.y()
            paper = QRectF(cx - w / 2, cy - h / 2, w, h)
            for i in range(10, 0, -1):
                painter.fillRect(paper.adjusted(-i, -i + 4, i, i + 4), QColor(32, 54, 91, 4))
            painter.setPen(QPen(QColor("#dbe3ee")))
            painter.setBrush(QColor("white"))
            painter.drawRect(paper)
            w, h = self.image.width() * scale, self.image.height() * scale
            image = self.image
            if scale * self.devicePixelRatioF() < 1:
                # Area resampling keeps thin text visible when a page fits the window.
                width = round(w * self.devicePixelRatioF())
                if self.thumbnail.width() != width:
                    self.thumbnail = image.scaledToWidth(width, Qt.TransformationMode.SmoothTransformation)
                image = self.thumbnail
            painter.drawImage(QRectF(cx - w / 2, cy - h / 2, w, h), image)
        painter.end()
