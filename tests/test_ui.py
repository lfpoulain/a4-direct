import os
import time
from unittest.mock import AsyncMock

import pytest
from PIL import Image

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import app
import fichero
import pages
import spool

FAKE_ADDRESS = ":".join(f"{n:02X}" for n in (2, 0, 0, 0, 0, 1))


@pytest.fixture(scope="module")
def application():
    return app.application()


def wait(window):
    start = time.monotonic()
    while window.action or window.render_timer.isActive():
        app.QApplication.processEvents()
        if time.monotonic() - start > 10:
            raise TimeoutError("Test UI timeout")
        time.sleep(0.005)
    app.QApplication.processEvents()


@pytest.fixture
def window(application, tmp_path, monkeypatch):
    screen = app.Window(tmp_path)
    screen.show()
    screen.poll_timer.stop()
    monkeypatch.setattr(fichero, "discover", AsyncMock(return_value=[(FAKE_ADDRESS, -70)]))
    monkeypatch.setattr(fichero, "inspect_printer", AsyncMock(return_value=fichero.Status(0, 98)))
    monkeypatch.setattr(fichero, "send", AsyncMock(return_value=1))
    screen.scan_btn.click()
    wait(screen)
    try:
        assert screen.address == FAKE_ADDRESS and "98 %" in screen.state.text()
        yield screen
    finally:
        wait(screen)
        screen.close()


def receive(window, tmp_path):
    images = [Image.new("1", (1632, 2323), value) for value in (255, 0)]
    src = tmp_path / spool.PORT_FILE
    src.write_bytes(pages.export_a4(images))
    window.poll()
    wait(window)
    assert window.print_btn.isEnabled() and window.document.count == 2
    assert not src.exists() and not window.inbox.pending()
    fichero.send.assert_not_awaited()


def test_no_auto_print_and_do_not_replace_open_page(window, tmp_path):
    receive(window, tmp_path)
    opened = window.document
    (tmp_path / spool.PORT_FILE).write_bytes(opened.data)
    window.poll()
    wait(window)
    assert len(window.waiting) == 1 and window.document is opened
    window.turn(1)
    wait(window)
    assert window.number == 2
    window.canvas.magnify(1.25)
    window.mode.group.button(1).click()
    window.margin.setCurrentIndex(1)
    wait(window)
    window.rotate()
    wait(window)
    assert window.layout_options() == pages.Layout(3, 150, True, 1)
    fichero.send.assert_not_awaited()


def test_manual_feed_stops_at_user_request(window, tmp_path, monkeypatch):
    receive(window, tmp_path)
    monkeypatch.setattr(app.QMessageBox, "question", lambda *args: app.QMessageBox.StandardButton.Cancel)
    window.print_btn.click()
    wait(window)
    fichero.send.assert_awaited_once()
    assert len(fichero.send.call_args.args[1]) == 1
    assert "arrêté" in window.note.text()


def test_roll_preserves_page_order_and_copies(window, tmp_path, monkeypatch):
    receive(window, tmp_path)
    monkeypatch.setattr(app.QMessageBox, "question", lambda *args: app.QMessageBox.StandardButton.Yes)
    fichero.send.return_value = 4
    window.feed.group.button(1).click()
    window.selection.setText("2,1")
    window.copies.setCurrentIndex(1)
    window.print_btn.click()
    wait(window)
    fichero.send.assert_awaited_once()
    assert [im.getpixel((800, 900)) for im in fichero.send.call_args.args[1]] == [0, 255, 0, 255]
    assert "terminé" in window.note.text()


def test_bad_range_and_invalid_new_file_are_safe(window, tmp_path):
    receive(window, tmp_path)
    window.selection.setText("1-5")
    window.print_btn.click()
    assert "plage" in window.note.text()
    original = window.document
    window.load(tmp_path / "absent.pdf")
    wait(window)
    assert window.document is original
    fichero.send.assert_not_awaited()


def test_save_selected_pdf_without_bluetooth(window, tmp_path, monkeypatch):
    receive(window, tmp_path)
    window.devices.setCurrentIndex(-1)
    window.selection.setText("2")
    path = tmp_path / "exporté.pdf"
    monkeypatch.setattr(app.QFileDialog, "getSaveFileName", lambda *args: (str(path), "PDF"))
    window.export_btn.click()
    wait(window)
    assert pages.Document.open(path).count == 1
    fichero.send.assert_not_awaited()


def test_direct_only_after_opt_in_and_only_new_jobs(window, tmp_path):
    window.queue_installed = True
    window.toggle_direct()
    assert window.direct_address == window.address
    file = tmp_path / spool.PORT_FILE
    file.write_bytes(pages.export_a4([pages.calibration_strip()]))
    window.poll()
    wait(window)
    fichero.send.assert_awaited_once()
    assert not window.document and not file.exists() and not window.waiting
    window.poll()
    wait(window)
    fichero.send.assert_awaited_once()
    fichero.send.side_effect = ValueError("Papier manquant")
    file.write_bytes(pages.export_a4([pages.calibration_strip()]))
    window.poll()
    wait(window)
    assert not window.direct_address and window.document and "Papier" in window.note.text()
    window.clear()
    window.poll()
    wait(window)
    assert fichero.send.await_count == 2


def test_existing_job_blocks_direct_mode(window, tmp_path):
    window.queue_installed = True
    (tmp_path / spool.PORT_FILE).write_bytes(pages.export_a4([pages.calibration_strip()]))
    window.toggle_direct()
    assert not window.direct_address
    window.poll()
    wait(window)
    fichero.send.assert_not_awaited()
