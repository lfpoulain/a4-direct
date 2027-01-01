"""A snapshot of the source and a single pixel grid for preview, PDF and Bluetooth."""

import math
import re
from contextlib import closing
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image, ImageDraw, ImageFont, ImageOps

from fichero import HEIGHT, WIDTH

DPI = 203
MAX_BYTES = 100 * 1024 * 1024
MAX_SHEETS = 100
IMAGE_FORMATS = ("PNG", "JPEG", "WEBP", "BMP", "TIFF")
FILE_FILTER = "Documents (*.pdf *.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff)"
A4 = tuple(round(mm * DPI / 25.4) for mm in (210, 297))


def selected_pages(text: str, count: int, copies: int = 1) -> list[int]:
    """One-based page numbers, in input order. Copies are collated separately."""
    if not 1 <= copies <= 20 or count < 1:
        raise ValueError("Nombre de pages ou de copies incorrect.")
    seen = set()
    numbers = []
    for part in (text.strip() or f"1-{count}").split(","):
        match = re.fullmatch(r"\s*(\d{1,8})\s*(?:[-–]\s*(\d{1,8}))?\s*", part)
        if not match:
            raise ValueError("Indiquez les pages à imprimer, par exemple 1-3, 5.")
        first, last = int(match[1]), int(match[2] or match[1])
        if not 1 <= first <= last <= count:
            raise ValueError(f"Vérifiez la plage de pages (1 à {count}).")
        if (len(numbers) + last - first + 1) * copies > MAX_SHEETS:
            raise ValueError(f"Sélectionnez au maximum {MAX_SHEETS} feuilles par envoi, copies comprises.")
        for number in range(first, last + 1):
            if number in seen:
                raise ValueError(f"La page {number} est indiquée deux fois.")
            seen.add(number)
            numbers.append(number)
    return numbers


@dataclass(frozen=True)
class Layout:
    margin: int = 0  # additional millimetres inside the thermal print area
    threshold: int = 150
    photo: bool = False
    rotation: int = 0  # clockwise quarter turns after automatic landscape rotation

    @property
    def box(self):
        edges = 2 * round(self.margin * DPI / 25.4)
        return WIDTH - edges, HEIGHT - edges

    def angle(self, width, height):
        return 90 * ((self.rotation + (width > height)) % 4)

    def convert(self, image):
        sheet = Image.new("L", (WIDTH, HEIGHT), 255)
        x, y = (WIDTH - image.width) // 2, (HEIGHT - image.height) // 2
        sheet.paste(image, (x, y))
        if self.photo:
            return sheet.convert("1", dither=Image.Dither.FLOYDSTEINBERG)
        return sheet.point([0 if n < self.threshold else 255 for n in range(256)], "1")


def fit_pdf(page, layout):
    w, h = page.get_size()
    if not all(math.isfinite(v) and v > 0 for v in (w, h)):
        raise ValueError("Dimensions PDF non valides.")
    angle = layout.angle(w, h)
    if angle % 180:
        w, h = h, w
    scale = min(layout.box[0] / w, layout.box[1] / h)
    with closing(page.render(
        scale=math.nextafter(scale, 0), rotation=angle, grayscale=True,
        optimize_mode="print", draw_annots=True, limit_image_cache=True,
    )) as bitmap:
        return bitmap.to_pil().copy()


def fit_image(image, layout):
    if image.width * image.height > 50_000_000:
        raise ValueError("Image trop grande. Réduisez-la à 50 mégapixels maximum.")
    image = ImageOps.exif_transpose(image)
    if image.has_transparency_data:
        rgba = image.convert("RGBA")
        image = Image.new("L", rgba.size, 255)
        image.paste(rgba.convert("L"), mask=rgba.getchannel("A"))
    else:
        image = image.convert("L")
    angle = layout.angle(*image.size)
    if angle:
        image = image.rotate(-angle, expand=True)
    return ImageOps.contain(image, layout.box, Image.Resampling.LANCZOS)


@dataclass(frozen=True)
class Document:
    name: str
    data: bytes
    count: int
    pdf: bool

    @classmethod
    def open(cls, path: Path):
        with path.open("rb") as stream:
            data = stream.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError("Le fichier dépasse 100 Mo.")
        pdf = path.suffix.lower() == ".pdf" or data.startswith(b"%PDF-")
        if pdf:
            try:
                with pdfium.PdfDocument(data) as doc:
                    count = len(doc)
            except pdfium.PdfiumError as exc:
                raise ValueError("PDF illisible ou protégé. Ouvrez une copie sans mot de passe.") from exc
        else:
            try:
                with Image.open(BytesIO(data), formats=IMAGE_FORMATS) as image:
                    count = image.n_frames if image.format == "TIFF" else 1
            except (OSError, Image.DecompressionBombError) as exc:
                raise ValueError("Image illisible ou format non pris en charge.") from exc
        if not count:
            raise ValueError("Ce fichier ne contient aucune page.")
        return cls(path.name, data, count, pdf)

    def render(self, numbers, layout, progress=None):
        """PDFium calls run serially on one worker. Decode the whole selection before printing."""
        pages = []
        source = pdfium.PdfDocument(self.data) if self.pdf else Image.open(BytesIO(self.data), formats=IMAGE_FORMATS)
        with source:
            if self.pdf:
                source.init_forms()
            for number in numbers:
                if not 1 <= number <= self.count:
                    raise ValueError("Numéro de page hors limites.")
                if self.pdf:
                    with closing(source[number - 1]) as page:
                        image = fit_pdf(page, layout)
                else:
                    source.seek(number - 1)
                    image = fit_image(source, layout)
                pages.append(layout.convert(image))
                if progress:
                    progress(len(pages), len(numbers))
        return pages


def export_a4(pages):
    """Keep the original 203 dpi dot pitch inside a physical 210 × 297 mm PDF."""
    def padded(page):
        paper = Image.new("1", A4, 1)
        paper.paste(page, ((A4[0] - WIDTH) // 2, (A4[1] - HEIGHT) // 2))
        return paper

    sheets = [padded(page) for page in pages]
    output = BytesIO()
    sheets[0].save(
        output, "PDF", save_all=True, append_images=sheets[1:],
        dpi=(A4[0] * 25.4 / 210, A4[1] * 25.4 / 297),
    )
    return output.getvalue()


def calibration_strip():
    """31 mm of paper, five different line weights and a 10 mm reference square."""
    strip = Image.new("1", (WIDTH, 248), 255)
    draw = ImageDraw.Draw(strip)
    draw.rectangle((40, 30, WIDTH - 40, 218), outline=0, width=4)
    for i, width in enumerate((2, 4, 8, 12, 16)):
        draw.line((102 + 27 * i, 75, 102 + 27 * i, 173), 0, width=width)
    draw.text((294, 52), "A4 Direct   /   Fichero 6181", 0, ImageFont.load_default(62))
    draw.text((297, 141), "A4    203 dpi    /    0123456789    /    10 mm", 0, ImageFont.load_default(34))
    draw.rectangle((1450, 84, 1529, 163), outline=0, width=5)
    return strip
