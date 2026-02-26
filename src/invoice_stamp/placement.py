from __future__ import annotations

from dataclasses import dataclass

import fitz


@dataclass
class StampPlacement:
    rect: fitz.Rect | None
    strategy: str
    reason: str


def overlap_area(a: fitz.Rect, b: fitz.Rect) -> float:
    inter = a & b
    if inter.is_empty:
        return 0.0
    return inter.get_area()


def _collides(candidate: fitz.Rect, obstacles: list[fitz.Rect]) -> bool:
    return any(overlap_area(candidate, obs) > 0 for obs in obstacles)


def find_blank_stamp_rect(
    page_rect: fitz.Rect,
    text_rects: list[tuple[float, float, float, float]],
    image_rects: list[tuple[float, float, float, float]] | None = None,
    stamp_size: tuple[float, float] = (190, 50),
    margin: float = 18,
    grid_step: float = 24,
) -> StampPlacement:
    obstacles = [fitz.Rect(*r) for r in text_rects]
    images = [fitz.Rect(*r) for r in (image_rects or [])]

    w, h = stamp_size
    preferred = [
        fitz.Rect(page_rect.x1 - margin - w, page_rect.y0 + margin, page_rect.x1 - margin, page_rect.y0 + margin + h),
        fitz.Rect(page_rect.x0 + margin, page_rect.y0 + margin, page_rect.x0 + margin + w, page_rect.y0 + margin + h),
        fitz.Rect(page_rect.x1 - margin - w, page_rect.y1 - margin - h, page_rect.x1 - margin, page_rect.y1 - margin),
        fitz.Rect(page_rect.x0 + margin, page_rect.y1 - margin - h, page_rect.x0 + margin + w, page_rect.y1 - margin),
    ]

    for cand in preferred:
        if page_rect.contains(cand) and not _collides(cand, obstacles) and not _collides(cand, images):
            return StampPlacement(cand, "preferred", "Found empty preferred corner")

    y = page_rect.y0 + margin
    while y + h <= page_rect.y1 - margin:
        x = page_rect.x0 + margin
        while x + w <= page_rect.x1 - margin:
            cand = fitz.Rect(x, y, x + w, y + h)
            text_overlap = sum(overlap_area(cand, obs) for obs in obstacles)
            image_overlap = sum(overlap_area(cand, obs) for obs in images)
            if text_overlap == 0 and image_overlap == 0:
                return StampPlacement(cand, "grid_search", "Found zero-overlap region via grid search")
            x += grid_step
        y += grid_step

    return StampPlacement(None, "none", "No blank area large enough for stamp")
