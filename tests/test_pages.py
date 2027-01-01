import pypdfium2 as pdfium
import pytest
from PIL import Image, ImageChops, ImageDraw

from fichero import HEIGHT, WIDTH
from pages import Document, Layout, export_a4, selected_pages


def test_order_and_copies():
    assert selected_pages("", 3) == [1, 2, 3]
    assert selected_pages("3, 1 – 2", 3, 2) == [3, 1, 2]
    assert selected_pages("75", 400, 20) == [75]


@pytest.mark.parametrize("text", ["0", "3-1", "3-5", "1, 2, 2", "1,", "-1", "ab", "2–", "1-9999999999"])
def test_invalid_range(text):
    with pytest.raises(ValueError):
        selected_pages(text, 3)


def test_overlong_and_corrupt(tmp_path):
    with pytest.raises(ValueError):
        selected_pages("", 6, 20)
    for name in ("broken.pdf", "broken.png"):
        path = tmp_path / name
        path.write_bytes(b"bad")
        with pytest.raises(ValueError):
            Document.open(path)


def test_alpha_bounds_and_snapshot(tmp_path):
    path = tmp_path / "épreuve.png"
    img = Image.new("RGBA", (100, 200), (0, 0, 0, 0))
    ImageDraw.Draw(img).rectangle((10, 10, 89, 189), fill="black")
    img.save(path)
    doc = Document.open(path)
    path.write_bytes(b"changed")
    vertical = doc.render([1], Layout(margin=10))[0]
    assert vertical.mode == "1" and vertical.size == (WIDTH, HEIGHT)
    assert vertical.getpixel((0, 0)) and vertical.getpixel((WIDTH // 2, HEIGHT // 2)) == 0
    bounds = ImageChops.invert(vertical.convert("L")).getbbox()
    left, top, right, bottom = bounds
    assert abs(left + right - WIDTH) <= 1 and abs(top + bottom - HEIGHT) <= 1
    assert min(top, left) >= 80
    assert left > top
    rotated = doc.render([1], Layout(rotation=1))[0]
    left, top, right, bottom = ImageChops.invert(rotated.convert("L")).getbbox()
    assert right - left > bottom - top


def test_multi_tiff_and_dither(tmp_path):
    source = tmp_path / "frames.tiff"
    first = Image.new("L", (40, 20), 125)
    first.save(source, save_all=True, append_images=[Image.new("L", first.size, 255)])
    doc = Document.open(source)
    assert doc.count == 2
    normal = doc.render([2, 1], Layout(threshold=150))
    assert normal[0].getextrema() == (255, 255)
    assert normal[1].getpixel((WIDTH // 2, HEIGHT // 2)) == 0
    photo = doc.render([1], Layout(photo=True))[0]
    assert photo.crop((600, 900, 800, 1100)).getextrema() == (0, 255)


def test_pdf_page_order_and_a4_dimensions(tmp_path):
    black = Image.new("1", (WIDTH, HEIGHT), 0)
    white = Image.new("1", (WIDTH, HEIGHT), 255)
    data = export_a4([black, white])
    with pdfium.PdfDocument(data) as document:
        assert len(document) == 2
        w, h = document.get_page_size(0)
        assert (w * 25.4 / 72, h * 25.4 / 72) == pytest.approx((210, 297), abs=0.01)
    path = tmp_path / "essai.pdf"
    path.write_bytes(data)
    doc = Document.open(path)
    assert [im.getpixel((800, 1000)) for im in doc.render([2, 1], Layout())] == [255, 0]
