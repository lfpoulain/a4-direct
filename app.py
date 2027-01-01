"""A4 Direct • standalone Windows utility for the Fichero 6181."""

import asyncio
import inspect
import queue
import sys
import threading
from pathlib import Path
from tempfile import TemporaryDirectory

from bleak.exc import BleakError
from PySide6.QtCore import (
    QIODevice,
    QLibraryInfo,
    QSaveFile,
    QSettings,
    Qt,
    QThread,
    QTimer,
    QTranslator,
    QUrl,
    Signal,
)
from PySide6.QtGui import (
    QDesktopServices,
    QFontDatabase,
    QIcon,
    QKeySequence,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QGridLayout,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QWidget,
)

import fichero
import pages
import spool
from widgets import (
    BLUE,
    LOGO,
    STYLE,
    Choice,
    Preview,
    Segments,
    box,
    button,
    frame,
    icon,
    label,
    line,
    row,
    svg,
)


class Worker(QThread):
    """Serial execution keeps PDFium single-threaded and WinRT off Qt's STA thread."""

    done = Signal(object, object)
    progress = Signal(int, int, str)

    def __init__(self):
        super().__init__()
        self.work = queue.Queue()

    def run(self):
        with asyncio.Runner() as runner:
            while task := self.work.get():
                try:
                    value = task()
                    if inspect.isawaitable(value):
                        value = runner.run(value)
                    self.done.emit(value, None)
                except Exception as exc:
                    self.done.emit(None, exc)


def message(exc):
    if isinstance(exc, BleakError):
        return "Bluetooth indisponible. Vérifiez le Bluetooth du PC et fermez les autres applications de la Fichero."
    if isinstance(exc, TimeoutError):
        return "Pas de réponse Bluetooth. Vérifiez que l’imprimante est allumée et à proximité."
    if isinstance(exc, PermissionError):
        return "Accès refusé. Vérifiez les autorisations et fermez le fichier s’il est déjà utilisé."
    if isinstance(exc, FileNotFoundError):
        return "Fichier introuvable."
    if isinstance(exc, ValueError):
        return str(exc)
    if isinstance(exc, OSError):
        return f"Erreur Windows. {exc.strerror or exc}"
    return f"Opération impossible ({type(exc).__name__}). Vérifiez le document et la connexion."


class Window(QMainWindow):
    def __init__(self, data_dir=spool.ROOT):
        super().__init__()
        self.setWindowTitle("A4 Direct")
        self.setWindowIcon(QIcon(svg(LOGO, 64, 64)))
        self.setMinimumSize(830, 565)
        screen = QApplication.primaryScreen().availableGeometry()
        self.resize(min(1024, screen.width() - 40), min(766, screen.height() - 55))
        self.setAcceptDrops(True)
        self.document = self.path = None
        self.number = 1
        self.rotation = 0
        self.action = ""
        self.callback = None
        self.stop = threading.Event()
        self.settings = QSettings(str(data_dir / "preferences.ini"), QSettings.Format.IniFormat)
        self.inbox = spool.Inbox(data_dir)
        self.waiting = []
        self.direct_address = ""
        self.inbox_checked = False
        self.queue_installed = spool.installed()
        self.worker = Worker()
        self.worker.done.connect(self.completed)
        self.worker.progress.connect(self.progress)
        self.render_timer = QTimer(self, singleShot=True, interval=135)
        self.render_timer.timeout.connect(self.preview)
        self.poll_timer = QTimer(self, interval=450)
        self.poll_timer.timeout.connect(self.poll)
        self.build()
        self.refresh()
        self.worker.start()
        self.poll_timer.start()
        for key, action in (
            ("Ctrl+O", self.choose), ("Ctrl+P", self.print_document), ("Ctrl+S", self.export),
            ("Ctrl+0", self.canvas.reset), ("Ctrl+W", self.clear),
            ("PgUp", lambda: self.turn(-1)), ("PgDown", lambda: self.turn(1)),
        ):
            QShortcut(QKeySequence(key), self, activated=action)

    def build(self):
        root = QWidget()
        root.setObjectName("app")
        self.setCentralWidget(root)
        main = box(root, gap=0)
        bar = frame("bar")
        header = box(bar, (24, 14, 22, 14), 10, True)
        mark = label()
        mark.setPixmap(svg(LOGO, 35, 35))
        header.addWidget(mark)
        header.addWidget(label("A4 Direct", "brand"))
        header.addStretch()
        self.open_btn = button("Ouvrir", self.choose, "open", "flat", "Ouvrir un autre fichier  ·  Ctrl+O")
        self.export_btn = button("Exporter en PDF", self.export, "save", "flat", "Exporter la sélection en A4  ·  Ctrl+S")
        self.windows_btn = button("Imprimante Windows", self.windows, "windows")
        for item in (self.open_btn, self.export_btn, self.windows_btn):
            header.addWidget(item)
        main.addWidget(bar)

        body = box(gap=0, horizontal=True)
        main.addLayout(body, 1)
        workspace = box(gap=0)
        body.addLayout(workspace, 1)
        self.filebar = frame("bar")
        file_row = box(self.filebar, (20, 7, 14, 7), 8, True)
        doc_icon = label()
        doc_icon.setPixmap(icon("file", BLUE).pixmap(18, 18))
        self.filename = label("", "field")
        self.filename.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.dismiss = button("", self.clear, "close", "flat", "Fermer le document  ·  Ctrl+W")
        file_row.addWidget(doc_icon)
        file_row.addWidget(self.filename, 1)
        file_row.addWidget(self.dismiss)
        workspace.addWidget(self.filebar)
        self.canvas = Preview(self.choose)
        workspace.addWidget(self.canvas, 1)
        self.tools = frame("tools")
        toolbar = box(self.tools, (16, 10, 16, 10), 5, True)
        self.back = button("", lambda: self.turn(-1), "left", "flat", "Page précédente")
        self.forward = button("", lambda: self.turn(1), "right", "flat", "Page suivante")
        self.counter = label("", "field")
        self.percent = label("100 %", "field")
        self.percent.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.percent.setMinimumWidth(54)
        self.canvas.zoomChanged.connect(lambda value: self.percent.setText(f"{value} %"))
        self.rotate_btn = button("", self.rotate, "rotate", "flat", "Pivoter toutes les pages de 90°")
        for item in (
            self.back, self.counter, self.forward, None,
            button("", lambda: self.canvas.magnify(0.8), "minus", "flat", "Zoom arrière"),
            self.percent, button("", lambda: self.canvas.magnify(1.25), "plus", "flat", "Zoom avant"),
            button("", self.canvas.reset, "fit", "flat", "Ajuster à la fenêtre  ·  Ctrl+0"),
            self.rotate_btn,
        ):
            if item is None:
                toolbar.addStretch()
            else:
                toolbar.addWidget(item)
        workspace.addWidget(self.tools)

        sidebar = frame("sidebar")
        sidebar.setFixedWidth(348)
        body.addWidget(sidebar)
        right = box(sidebar, (1, 0, 0, 0), 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        right.addWidget(scroll, 1)
        self.fields = QWidget()
        self.fields.setObjectName("fields")
        scroll.setWidget(self.fields)
        form = box(self.fields, (22, 20, 22, 14), 10)
        ble = label()
        ble.setPixmap(icon("bluetooth", BLUE).pixmap(21, 21))
        self.state = label("Aucune imprimante sélectionnée", "muted", True)
        self.scan_btn = button("Rechercher en Bluetooth", self.scan, "scan")
        self.rescan = button("", self.scan, "refresh", tip="Relancer la recherche Bluetooth")
        self.devices = Choice()
        self.devices.setAccessibleName("Adresse de la Fichero 6181")
        self.devices.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        saved = self.settings.value("address", "")
        if isinstance(saved, str) and fichero.ADDRESS.fullmatch(saved):
            self.devices.addItem(saved, saved)
            self.state.setText("Imprimante mémorisée")
        self.devices.currentIndexChanged.connect(self.selected_device)
        form.addLayout(row(ble, label("Fichero 6181", "heading"), None))
        form.addWidget(self.state)
        form.addWidget(self.scan_btn)
        form.addLayout(row(self.devices, self.rescan))
        self.info = button("Lire l’état", self.read_status)
        self.test = button("Bande de test", self.test_strip, tip="Imprimer une bande de 31 mm")
        actions = box(gap=8, horizontal=True)
        actions.addWidget(self.info, 1)
        actions.addWidget(self.test, 1)
        form.addLayout(actions)
        form.addSpacing(6)
        form.addWidget(line())
        form.addSpacing(3)
        form.addLayout(row(label("Papier", "heading"), None, label("A4    210 × 297 mm", "badge")))
        self.feed = Segments(["Feuilles", "Rouleau"])
        self.feed.group.button(0).setToolTip("Attendre la feuille suivante entre deux pages")
        self.feed.group.button(1).setToolTip("Enchaîner les pages sur un rouleau A4")
        form.addWidget(self.feed)
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(6)
        grid.setColumnStretch(0, 3)
        grid.setColumnStretch(1, 2)
        self.selection = QLineEdit()
        self.selection.setMaxLength(512)
        self.selection.setPlaceholderText("Toutes")
        self.selection.setToolTip("Exemple  1-3, 5")
        self.selection.textChanged.connect(self.refresh)
        self.copies = Choice()
        for count in range(1, 21):
            self.copies.addItem(str(count), count)
        self.copies.currentIndexChanged.connect(self.refresh)
        self.margin = Choice()
        for mm in (0, 3, 5, 10, 15, 20):
            self.margin.addItem(f"{mm} mm", mm)
        self.margin.currentIndexChanged.connect(self.changed)
        self.density = Choice()
        self.density.addItems(["0", "1", "2", "3", "4", "5"])
        self.density.setCurrentIndex(2)
        self.density.setToolTip("Chaleur d’impression de 0 à 5. La valeur standard est 2.")
        for i, (heading, field) in enumerate((
            ("Pages", self.selection), ("Copies", self.copies), ("Marge ajoutée", self.margin), ("Densité", self.density)
        )):
            field.setAccessibleName(heading)
            grid.addWidget(label(heading, "field"), i // 2 * 2, i % 2)
            grid.addWidget(field, i // 2 * 2 + 1, i % 2)
        form.addLayout(grid)
        form.addSpacing(6)
        form.addWidget(line())
        form.addSpacing(3)
        form.addLayout(row(label("Rendu", "heading"), None, label("Noir et blanc  ·  203 dpi", "muted")))
        self.mode = Segments(["Document", "Photo"])
        self.mode.group.idClicked.connect(self.changed)
        form.addWidget(self.mode)
        self.threshold = QSlider(Qt.Orientation.Horizontal)
        self.threshold.setRange(1, 254)
        self.threshold.setValue(150)
        self.threshold.setAccessibleName("Seuil de noir")
        self.threshold.valueChanged.connect(self.changed)
        self.tone = label("Seuil de noir", "field")
        self.level = label("150", "field")
        form.addLayout(row(self.tone, None, self.level))
        form.addWidget(self.threshold)
        form.addStretch()

        self.note = label("", "muted", True)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.hide()
        self.print_btn = button("Imprimer", self.print_document, "print", "primary", "Imprimer en Bluetooth  ·  Ctrl+P")
        self.print_btn.setMinimumHeight(44)
        self.cancel = button("Arrêter après cette feuille", self.request_stop)
        self.cancel.hide()
        right.addWidget(line())
        footer = box(margins=(22, 15, 22, 18), gap=10)
        right.addLayout(footer)
        for widget in (self.note, self.bar, self.print_btn, self.cancel):
            footer.addWidget(widget)

    @property
    def address(self):
        return self.devices.currentData() or ""

    def notice(self, text="", kind="muted"):
        self.note.setText(text)
        self.note.setObjectName(kind)
        self.note.style().polish(self.note)
        self.note.setVisible(bool(text))

    def refresh(self):
        has_doc = self.document is not None
        free = not self.action
        ready = free and has_doc and not self.render_timer.isActive() and not self.canvas.image.isNull()
        for widget in (self.filebar, self.tools, self.open_btn, self.export_btn):
            widget.setVisible(has_doc)
        self.open_btn.setEnabled(free)
        self.windows_btn.setEnabled(free)
        self.dismiss.setEnabled(free)
        self.fields.setEnabled(free or self.action == "preview")
        self.rotate_btn.setEnabled(free)
        self.back.setEnabled(free and self.number > 1)
        self.forward.setEnabled(free and has_doc and self.number < self.document.count)
        self.selection.setEnabled(has_doc)
        self.copies.setEnabled(has_doc)
        for widget in (self.info, self.test, self.devices, self.rescan):
            widget.setVisible(self.devices.count() > 0)
        self.scan_btn.setVisible(not self.devices.count())
        self.info.setEnabled(bool(self.address) and free)
        self.test.setEnabled(bool(self.address) and free)
        self.scan_btn.setEnabled(free)
        self.rescan.setEnabled(free)
        self.devices.setEnabled(free)
        self.print_btn.setEnabled(ready and bool(self.address))
        self.export_btn.setEnabled(ready)
        self.note.setVisible(bool(self.note.text()))
        if has_doc:
            self.counter.setText(f"{self.number}  /  {self.document.count}")
        count = 0
        if has_doc:
            try:
                count = len(self.numbers()) * self.copies.currentData()
            except ValueError:
                pass  # Give details on submission, not while typing.
        suffix = f"  ·  {count} feuille{'s' if count > 1 else ''}" if count else ""
        self.print_btn.setText(" Imprimer" + suffix)
        self.print_btn.setVisible(self.action != "send")
        self.cancel.setVisible(self.action == "send")
        self.cancel.setEnabled(not self.stop.is_set())

    def run(self, action, text, task, callback):
        if self.action:
            return
        self.action = action
        self.callback = callback
        if action != "preview":
            self.notice(text)
            self.bar.setRange(0, 0)
            self.bar.show()
        self.refresh()
        self.worker.work.put(task)

    def progress(self, value, total, text):
        self.bar.setRange(0, total)
        self.bar.setValue(value)
        self.notice(text)

    def completed(self, value, error):
        action, callback = self.action, self.callback
        self.action = self.callback = None
        self.bar.hide()
        if error is not None:
            self.direct_address = ""
            self.inbox_label()
            if action == "preview":
                self.canvas.display(None)
            if action in ("status", "send"):
                self.state.setText("État à vérifier")
            self.notice(message(error), "error")
        else:
            if action != "preview":
                self.notice()
            callback(value)
        self.refresh()

    def choose(self):
        if self.action:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Ouvrir un document", "", pages.FILE_FILTER)
        if path:
            self.load(Path(path))

    def load(self, path, received=False):
        if self.action:
            return
        if not received:
            self.direct_address = ""
            self.inbox_label()
        direct = bool(self.direct_address and self.direct_address == self.address)
        self.render_timer.stop()
        layout = self.layout_options(rotation=0)

        def prepare():
            document = pages.Document.open(path)
            return document, document.render([1], layout)[0]

        def loaded(result):
            self.document, image = result
            self.path = path
            self.number, self.rotation = 1, 0
            self.selection.clear()
            self.copies.setCurrentIndex(0)
            self.filename.setText(self.document.name)
            self.filename.setToolTip(str(path))
            self.canvas.display(image)
            if received:
                try:
                    path.unlink()
                except OSError:
                    self.direct_address = ""
                    self.notice("Le PDF est ouvert mais sa copie reste dans le dossier de réception.", "error")
                else:
                    if direct:
                        self.start_print(direct=True)
                    else:
                        self.notice("Document reçu de Windows. Vérifiez l’aperçu avant d’imprimer.")
                self.update_inbox()

        self.run("open", "Ouverture du document…", prepare, loaded)

    def clear(self):
        if self.action:
            return
        self.render_timer.stop()
        self.document = self.path = None
        self.number = 1
        self.rotation = 0
        self.selection.clear()
        self.copies.setCurrentIndex(0)
        self.canvas.display(None)
        self.notice()
        self.refresh()

    def layout_options(self, rotation=None):
        return pages.Layout(
            self.margin.currentData(), self.threshold.value(), bool(self.mode.index),
            self.rotation if rotation is None else rotation,
        )

    def changed(self):
        photo = bool(self.mode.index)
        self.tone.setText("Tramage des niveaux de gris" if photo else "Seuil de noir")
        self.level.setText("" if photo else str(self.threshold.value()))
        self.threshold.setVisible(not photo)
        if self.document:
            self.render_timer.start()
            self.refresh()

    def rotate(self):
        if self.document and not self.action:
            self.rotation = (self.rotation + 1) % 4
            self.preview()

    def turn(self, offset):
        if self.action or not self.document or not 1 <= self.number + offset <= self.document.count:
            return
        self.number += offset
        self.preview()

    def preview(self):
        if not self.document:
            return
        if self.action:
            self.render_timer.start()
            return
        self.render_timer.stop()
        doc, index, layout = self.document, self.number, self.layout_options()
        self.run("preview", "", lambda: doc.render([index], layout)[0], lambda image: self.canvas.display(image, False))

    def numbers(self):
        return pages.selected_pages(self.selection.text(), self.document.count, self.copies.currentData())

    def prepare(self, numbers, callback, pdf=False):
        self.stop.clear()
        doc, layout = self.document, self.layout_options()

        def progress(n, total):
            self.worker.progress.emit(n, total, f"Préparation de la page {n} sur {total}…")

        def render():
            images = doc.render(numbers, layout, progress)
            return pages.export_a4(images) if pdf else images

        self.run("prepare", "Préparation des pages…", render, callback)

    def export(self):
        if not self.export_btn.isEnabled() or not self.document:
            return
        try:
            numbers = self.numbers()
        except ValueError as exc:
            self.notice(str(exc), "error")
            return
        filename = "Impression A4.pdf" if self.path.parent == self.inbox.directory else self.path.stem + " - A4.pdf"
        path, _ = QFileDialog.getSaveFileName(self, "Exporter la sélection en A4", filename, "PDF (*.pdf)")
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        if Path(path).resolve() == self.path.resolve():
            self.notice("Choisissez un nom différent du document d’origine.", "error")
            return

        def save(data):
            target = QSaveFile(path)
            if (not target.open(QIODevice.OpenModeFlag.WriteOnly)
                    or target.write(data) != len(data) or not target.commit()):
                self.notice("Impossible d’enregistrer le PDF. " + target.errorString(), "error")
            else:
                self.notice("PDF A4 enregistré.", "status")

        self.prepare(numbers, save, pdf=True)

    def scan(self):
        def found(devices):
            if not devices:
                self.notice("Aucune Fichero 6181 détectée. Allumez-la puis fermez les autres clients Bluetooth.", "error")
                return
            address = self.address
            self.devices.blockSignals(True)
            self.devices.clear()
            for item, signal in devices:
                self.devices.addItem(f"{item}   ·   {signal} dBm", item)
            self.devices.setCurrentIndex(0 if len(devices) == 1 else self.devices.findData(address))
            self.devices.setPlaceholderText("Choisir une Fichero…")
            self.devices.blockSignals(False)
            self.selected_device()

        self.run("scan", "Recherche des Fichero 6181 à proximité…", fichero.discover, found)

    def selected_device(self):
        self.direct_address = ""
        self.inbox_label()
        self.state.setText("Sélectionnez une imprimante" if not self.address else "Imprimante sélectionnée")
        self.refresh()
        if self.address:
            self.read_status()

    def read_status(self):
        address = self.address
        self.state.setText("Vérification de la liaison…")

        def received(status):
            self.settings.setValue("address", address)
            self.state.setText(status.label)

        self.run("status", "Lecture de l’état sans impression…", lambda: fichero.inspect_printer(address), received)

    def test_strip(self):
        choice = QMessageBox.question(
            self, "Bande de test", "Imprimer une bande de 31 mm avec un carré de contrôle de 10 mm ?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
        )
        if choice == QMessageBox.StandardButton.Yes:
            self.stop.clear()
            self.dispatch([pages.calibration_strip()], 0, True)

    def print_document(self):
        if not self.print_btn.isEnabled() or not self.document:
            return
        self.start_print(direct=False)

    def start_print(self, direct):
        try:
            numbers = self.numbers()
        except ValueError as exc:
            self.direct_address = ""
            self.inbox_label()
            self.notice(str(exc), "error")
            return
        copies = self.copies.currentData()
        roll = bool(self.feed.index)
        total = len(numbers) * copies
        if roll and total > 1 and not direct:
            choice = QMessageBox.question(
                self, "Imprimer sur rouleau", f"Enchaîner {total} pages sur le rouleau A4 ?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
            )
            if choice != QMessageBox.StandardButton.Yes:
                return
        self.prepare(numbers, lambda images: self.dispatch(images * copies, 0, roll, direct))

    def dispatch(self, images, start, roll, direct=False):
        batch = images[start:] if roll else images[start:start + 1]
        address, density = self.address, self.density.currentIndex()
        total = len(images)

        def update(i, percent):
            n = start + i
            state = "Vérification de la fin…" if percent == 100 else f"Envoi  ·  {percent} %"
            self.worker.progress.emit(n * 100 + percent, total * 100, f"Feuille {n + 1} sur {total}   ·   {state}")

        def sent(count):
            done = start + count
            self.settings.setValue("address", address)
            self.state.setText("Dernier état reçu  ·  Prête")
            if done == total:
                if direct:
                    self.clear()
                self.notice(f"Envoi terminé. {total} feuille{'s' if total > 1 else ''} sur {total}.", "status")
                QApplication.alert(self)
            elif self.stop.is_set():
                self.notice(f"Envoi arrêté. {done} sur {total}.")
            else:
                choice = QMessageBox.question(
                    self, "Feuille suivante",
                    f"Insérez la feuille {done + 1} sur {total}, puis confirmez pour continuer.",
                    QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel,
                    QMessageBox.StandardButton.Ok,
                )
                if choice == QMessageBox.StandardButton.Ok:
                    self.dispatch(images, done, False, direct)
                else:
                    self.direct_address = ""
                    self.inbox_label()
                    self.notice(f"Envoi arrêté. {done} sur {total}.")

        self.run("send", "Connexion à la Fichero…", lambda: fichero.send(address, batch, density, update, self.stop), sent)

    def request_stop(self):
        self.direct_address = ""
        self.inbox_label()
        self.stop.set()
        self.cancel.setEnabled(False)

    def update_inbox(self):
        self.waiting = self.inbox.pending()
        self.inbox_label()

    def inbox_label(self):
        if self.direct_address:
            text = "Windows · Envoi direct actif"
        elif self.waiting:
            text = f"Réception Windows ({len(self.waiting)})"
        else:
            text = "Imprimante Windows"
        self.windows_btn.setText(" " + text)

    def poll(self):
        if not self.inbox.directory.is_dir():
            return
        try:
            received = self.inbox.capture()
            if received or not self.inbox_checked:
                self.inbox_checked = True
                self.update_inbox()
                if self.waiting:
                    QApplication.alert(self)
                    available = self.document is None and not self.action and not QApplication.activeModalWidget()
                    # A queued, old or overlapping job always requires a manual confirmation.
                    if not available or self.waiting != [received]:
                        self.direct_address = ""
                        self.inbox_label()
                    if available:
                        self.load(self.waiting[0], received=True)
        except OSError:
            self.direct_address = ""
            self.inbox_label()
            self.notice("Impossible de lire la réception Windows. Vérifiez le dossier local.", "error")

    def windows(self):
        self.queue_installed = spool.installed()
        self.update_inbox()
        dialog = QDialog(self)
        dialog.setWindowTitle("Imprimante Windows")
        dialog.setFixedWidth(460)
        layout = box(dialog, (26, 24, 26, 24), 14)
        layout.addWidget(label(spool.QUEUE, "heading"))
        layout.addWidget(label(
            "Depuis Word, un navigateur ou une autre application, utilisez Ctrl+P et choisissez cette imprimante. "
            "Par défaut, vérifiez l’aperçu dans A4 Direct, puis cliquez sur Imprimer.", wrap=True))
        layout.addWidget(label(
            "Gardez A4 Direct ouvert. Envoyez un seul document à la fois et attendez sa réception. "
            "Windows écrit le PDF dans votre dossier local. A4 Direct retire cette copie à l’ouverture du document.",
            "muted", True))
        layout.addWidget(line())
        if self.waiting:
            following = button(f"Ouvrir le prochain document ({len(self.waiting)})", lambda: dialog.done(2), "inbox", "primary")
            layout.addWidget(following)
        if self.inbox.directory.is_dir():
            layout.addWidget(button("Ouvrir le dossier de réception", lambda: QDesktopServices.openUrl(
                QUrl.fromLocalFile(str(self.inbox.directory))), "open"))
        if self.queue_installed:
            layout.addWidget(line())
            layout.addWidget(label("Envoi direct par Bluetooth", "heading"))
            layout.addWidget(label(
                "Les nouveaux documents Windows partent sans confirmation tant que l’aperçu est vide. "
                "Sur rouleau, toutes les pages s’enchaînent. Ce mode s’arrête à la fermeture ou en cas d’erreur.",
                "muted", True))
            if self.direct_address:
                layout.addWidget(button("Désactiver l’envoi direct", lambda: dialog.done(3)))
            elif self.address and not self.document and not self.waiting:
                layout.addWidget(button("Activer pour cette session", lambda: dialog.done(3), "bluetooth", "primary"))
            else:
                layout.addWidget(label("Sélectionnez la Fichero et fermez les documents en attente pour l’activer.",
                                       "muted", True))
            action = button("Retirer l’imprimante", dialog.accept)
        else:
            layout.addWidget(label(
                "L’ajout crée une file A4 avec Microsoft Print to PDF. Windows demandera une autorisation administrateur.",
                "muted", True))
            action = button("Ajouter l’imprimante", dialog.accept, "windows", "primary")
        layout.addLayout(row(None, button("Fermer", dialog.reject), action))
        result = dialog.exec()
        if result == 2:
            self.direct_address = ""
            self.load(self.waiting[0], received=True)
        elif result == 3:
            self.toggle_direct()
        elif result == QDialog.DialogCode.Accepted:
            self.direct_address = ""
            self.inbox_label()
            operation = "Remove" if self.queue_installed else "Install"

            def configured(_):
                self.queue_installed = spool.installed()
                self.notice("Imprimante ajoutée à Windows." if self.queue_installed else "Imprimante retirée.", "status")

            self.run("configure", "Autorisation Windows en attente…", lambda: spool.configure(operation), configured)

    def toggle_direct(self):
        self.update_inbox()
        if self.direct_address:
            self.direct_address = ""
            self.notice("Les documents Windows s’ouvriront dans l’aperçu.")
        elif (self.queue_installed and self.address and not self.document and not self.waiting
              and not (self.inbox.directory / spool.PORT_FILE).exists()):
            self.direct_address = self.address
            self.notice("Envoi direct actif. Le prochain document Windows partira sans confirmation.", "status")
        else:
            self.notice("Vérifiez la file et terminez les documents en attente avant l’activation.", "error")
        self.inbox_label()

    def dragEnterEvent(self, event):
        urls = event.mimeData().urls()
        if not self.action and len(urls) == 1 and urls[0].isLocalFile():
            event.acceptProposedAction()

    def dropEvent(self, event):
        if not self.action:
            self.load(Path(event.mimeData().urls()[0].toLocalFile()))
            event.acceptProposedAction()

    def closeEvent(self, event):
        if self.action:
            event.ignore()
            self.notice("Attendez la fin de l’opération avant de fermer.")
            return
        self.poll_timer.stop()
        self.render_timer.stop()
        self.worker.work.put(None)
        self.worker.wait()
        event.accept()


def application():
    app = QApplication(["A4 Direct"])
    app.setApplicationName("A4 Direct")
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    if app.platformName() == "offscreen" and sys.platform == "win32":
        for name in ("segoeui", "seguisb", "segoeuib"):
            QFontDatabase.addApplicationFont(f"C:/Windows/Fonts/{name}.ttf")
    app.translator = QTranslator(app)
    if app.translator.load("qtbase_fr", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(app.translator)
    app.setStyleSheet(STYLE)
    return app


def self_check(app, bluetooth=False):
    """Exercise the packaged Qt, Windows, PDFium and WinRT components without printing."""
    from bleak.backends.winrt.client import BleakClientWinRT

    if not BleakClientWinRT or "Add-Printer" not in spool.command("Check"):
        return 2
    with TemporaryDirectory() as folder:
        window = Window(Path(folder))
        target = Path(folder) / spool.PORT_FILE
        target.write_bytes(pages.export_a4([pages.calibration_strip()]))
        window.poll()

        def finish():
            if window.action:
                QTimer.singleShot(100, finish)
                return
            ready = window.document is not None and not window.canvas.image.isNull()
            if bluetooth:
                ready = ready and window.state.text().startswith("Prête")
            window.close()
            app.exit(0 if ready else 3)

        def check_document():
            if window.action:
                QTimer.singleShot(100, check_document)
            elif bluetooth:
                window.scan()
                QTimer.singleShot(100, finish)
            else:
                finish()

        QTimer.singleShot(100, check_document)
        return app.exec()


if __name__ == "__main__":
    app = application()
    if sys.argv[1:] in (["--check"], ["--check-bluetooth"]):
        sys.exit(self_check(app, sys.argv[1] == "--check-bluetooth"))
    window = Window()
    window.show()
    if len(sys.argv) > 1:
        window.load(Path(sys.argv[1]))
    sys.exit(app.exec())
