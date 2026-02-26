import pytest

fitz = pytest.importorskip("fitz")

from invoice_stamp.placement import find_blank_stamp_rect


def test_find_blank_stamp_rect_avoids_text_blocks():
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((40, 40), "Vendor ABC")
    page.insert_text((380, 40), "Invoice # 123")

    text_rects = []
    for block in page.get_text("blocks"):
        x0, y0, x1, y1, text = block[:5]
        if str(text).strip():
            text_rects.append((x0, y0, x1, y1))

    placement = find_blank_stamp_rect(page.rect, text_rects, stamp_size=(190, 50), margin=20, grid_step=20)
    assert placement.rect is not None
    for tr in text_rects:
        assert (placement.rect & fitz.Rect(*tr)).get_area() == 0
