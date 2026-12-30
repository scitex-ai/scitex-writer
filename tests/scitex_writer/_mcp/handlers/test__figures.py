"""PDF rasterization through the public Writer handlers."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest
from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, FloatObject, NameObject, RectangleObject

from scitex_writer import figures


def _set_page_content(page, drawing):
    stream = DecodedStreamObject()
    stream.set_data(drawing)
    page.replace_contents(stream)


@pytest.fixture
def pdf_path(tmp_path):
    path = tmp_path / "sample.pdf"
    with PdfWriter() as writer:
        for color in ("1 0 0", "0 1 0", "0 0 1"):
            page = writer.add_blank_page(width=72, height=72)
            _set_page_content(page, f"{color} rg 0 0 72 72 re f".encode())
        writer.write(path)
    yield path


@pytest.fixture
def make_cropped_pdf(tmp_path):
    def make(*, rotation=0, inherited=False):
        path = tmp_path / "cropped.pdf"
        with PdfWriter() as writer:
            page = writer.add_blank_page(width=144, height=72)
            page.mediabox = RectangleObject((10, 20, 154, 92))
            page.cropbox = RectangleObject((10, 20, 82, 92))
            _set_page_content(
                page, b"1 0 0 rg 10 20 144 72 re f 0 0 1 rg 18 28 12 12 re f"
            )
            if rotation:
                page.rotate(rotation)
            if inherited:
                parent = page["/Parent"]
                for name in ("/MediaBox", "/CropBox"):
                    parent[NameObject(name)] = page.pop(name)
            writer.write(path)
        return path

    return make


@pytest.fixture
def cropped_pdf(make_cropped_pdf):
    return make_cropped_pdf()


def test_pdf_page_render_keeps_sparse_selection_and_filenames(pdf_path):
    # Arrange
    output = pdf_path.parent / "pages"

    # Act
    result = figures.pdf_to_images(str(pdf_path), str(output), [2, 0], dpi=72)
    images = []
    for path in result.get("images", []):
        with Image.open(path) as image:
            images.append((path, image.getpixel((36, 36))))

    # Assert
    assert (result["success"], images) == (
        True,
        [
            (str(output / "sample_page_002.png"), (0, 0, 255)),
            (str(output / "sample_page_000.png"), (255, 0, 0)),
        ],
    )


def test_pdf_conversion_writes_the_first_page_as_jpeg(pdf_path):
    # Arrange
    output = pdf_path.parent / "sample.jpg"

    # Act
    result = figures.convert(str(pdf_path), str(output), dpi=72, quality=93)
    rendered = None
    if output.exists():
        with Image.open(output) as image:
            rendered = (
                output.read_bytes()[:2],
                image.width,
                image.height,
                image.getpixel((36, 36))[0] > 245,
            )

    # Assert
    assert (result["success"], rendered) == (True, (b"\xff\xd8", 72, 72, True))


def test_public_pdf_conversion_renders_the_full_media_box(cropped_pdf):
    # Arrange
    folder = cropped_pdf.parent

    # Act
    batch = figures.pdf_to_images(str(cropped_pdf), str(folder), dpi=72)
    single = figures.convert(str(cropped_pdf), str(folder / "first.png"), dpi=72)
    sizes = []
    for path in [*batch["images"], single["output_path"]]:
        with Image.open(path) as image:
            sizes.append((image.size, image.getpixel((120, 36))))

    # Assert
    assert sizes == [((144, 72), (255, 0, 0))] * 2


def test_explicit_tiff_batch_contains_tiff_bytes(pdf_path):
    # Arrange
    folder = pdf_path.parent / "tiff"

    # Act
    result = figures.pdf_to_images(
        str(pdf_path), str(folder), pages=0, dpi=72, format="tiff"
    )
    path = Path(result["images"][0])
    rendered = (path.suffix, path.read_bytes()[:4])

    # Assert
    assert rendered in {(".tiff", b"II*\x00"), (".tiff", b"MM\x00*")}


def test_python_jpeg_alias_retains_its_extension(pdf_path):
    # Arrange
    folder = pdf_path.parent / "jpeg"

    # Act
    result = figures.pdf_to_images(
        str(pdf_path), str(folder), pages=0, dpi=72, format="jpeg"
    )
    path = Path(result["images"][0])

    # Assert
    assert (path.name, path.read_bytes()[:2]) == ("sample_page_000.jpeg", b"\xff\xd8")


def test_page_filename_callback_reports_the_written_format(pdf_path):
    # Arrange
    from scitex_writer._utils._pdf_images import pdf_to_images

    # Act
    result = pdf_to_images(
        pdf_path,
        pdf_path.parent,
        pages=0,
        dpi=72,
        page_filename=lambda page: f"page-{page}.tiff",
    )

    # Assert
    assert result[0]["format"] == "tiff"


@pytest.mark.parametrize(
    "rotation,size,blue_pixel",
    [
        (90, (72, 144), (14, 14)),
        (180, (144, 72), (130, 14)),
        (270, (72, 144), (58, 130)),
    ],
)
def test_public_pdf_conversion_keeps_rotation(
    make_cropped_pdf, rotation, size, blue_pixel
):
    # Arrange
    source = make_cropped_pdf(rotation=rotation)
    output = source.parent / "rotated.png"

    # Act
    figures.convert(str(source), str(output), dpi=72)
    with Image.open(output) as image:
        observed = image.size, image.getpixel(blue_pixel)

    # Assert
    assert observed == (size, (0, 0, 255))


@pytest.mark.parametrize("full,expected_size", [(False, (72, 72)), (True, (144, 72))])
def test_pdf_conversion_resolves_inherited_boxes(make_cropped_pdf, full, expected_size):
    # Arrange
    from scitex_writer._utils._pdf_images import pdf_to_images

    source = make_cropped_pdf(inherited=True)

    # Act
    result = pdf_to_images(source, source.parent, pages=0, dpi=72, use_media_box=full)
    with Image.open(result[0]["path"]) as image:
        observed = image.size, image.getpixel((14, 58))

    # Assert
    assert observed == (expected_size, (0, 0, 255))


def test_pdf_figure_requests_can_arrive_together(pdf_path, cropped_pdf):
    # Arrange
    barrier = Barrier(2, timeout=5)

    def render(source, output):
        barrier.wait()
        figures.convert(str(source), str(output), dpi=72)
        with Image.open(output) as image:
            return image.size, image.getpixel((36, 36))

    # Act
    with ThreadPoolExecutor(max_workers=2) as executor:
        sample = executor.submit(render, pdf_path, pdf_path.parent / "sample.png")
        cropped = executor.submit(
            render, cropped_pdf, cropped_pdf.parent / "cropped.png"
        )
        observed = sample.result(timeout=10), cropped.result(timeout=10)

    # Assert
    assert observed == (((72, 72), (255, 0, 0)), ((144, 72), (255, 0, 0)))


@pytest.fixture
def user_unit_pdf(tmp_path):
    path = tmp_path / "user-unit.pdf"
    with PdfWriter() as writer:
        page = writer.add_blank_page(width=144, height=72)
        page[NameObject("/UserUnit")] = FloatObject(2)
        writer.write(path)
    yield path


def test_pdf_image_utility_respects_user_unit(user_unit_pdf):
    # Arrange
    from scitex_writer._utils._pdf_images import pdf_to_images

    # Act
    rendered = pdf_to_images(user_unit_pdf, user_unit_pdf.parent, pages=0, dpi=72)
    with Image.open(rendered[0]["path"]) as image:
        size = image.size

    # Assert
    assert size == (288, 144)


def test_public_pdf_figure_conversion_keeps_poppler_user_unit_behavior(user_unit_pdf):
    # Arrange
    source = str(user_unit_pdf)
    output = user_unit_pdf.parent / "single.png"

    # Act
    batch = figures.pdf_to_images(source, str(user_unit_pdf.parent), dpi=72)
    single = figures.convert(source, str(output), dpi=72)
    sizes = []
    for path in [*batch["images"], single["output_path"]]:
        with Image.open(path) as image:
            sizes.append(image.size)

    # Assert
    assert sizes == [(144, 72), (144, 72)]


def test_convert_figure_utility_respects_user_unit(user_unit_pdf):
    # Arrange
    from scitex_writer._utils import convert_figure

    output = user_unit_pdf.parent / "converted.png"

    # Act
    convert_figure(user_unit_pdf, output, dpi=72)
    with Image.open(output) as image:
        size = image.size

    # Assert
    assert size == (288, 144)
