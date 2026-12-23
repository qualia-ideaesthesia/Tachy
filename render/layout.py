"""B50 image layout calculations.

The layout follows the official Arcaea best-record poster: a light background,
a header band (logo / player banner / generated date), and a grid of dark
purple cards. Each card is a left info panel plus a square album cover, with a
thin song-name strip beneath.
"""

from __future__ import annotations

from typing import Any

LAYOUT_CONFIG: dict[str, Any] = {
    "COLUMNS": 10,
    "IMAGE_WIDTH": 3200,
    "PADDING_RATIO": 0.02,
    "SPACING_RATIO": 0.006,
    # Left info panel width as a fraction of the cover width. Wider than before
    # so enlarged potential/clear/score text has room inside the column.
    "LEFT_RATIO": 0.46,
    # Song-name strip height as a fraction of the cover width; taller band lets
    # the title font grow without clipping.
    "STRIP_RATIO": 0.20,
    # Header band height as a fraction of the cover width; tall enough for the
    # enlarged banner ribbon, avatar and date line.
    "HEADER_RATIO": 0.58,
    # Extra breathing room between the header band and the card grid,
    # expressed as a multiple of the inter-card spacing.
    "HEADER_GAP_RATIO": 2.4,
}


def compute_layout(
    num_cards: int,
    config: dict[str, Any] = LAYOUT_CONFIG,
) -> dict[str, int]:
    """Calculate the B50 image layout for a number of cards."""

    columns = max(1, int(config["COLUMNS"]))
    image_width = int(config["IMAGE_WIDTH"])
    padding = int(image_width * config["PADDING_RATIO"])
    spacing = int(image_width * config["SPACING_RATIO"])

    card_width = int(
        (image_width - (padding * 2) - (spacing * (columns - 1))) / columns
    )
    cover = int(card_width / (1.0 + config["LEFT_RATIO"]))
    left_width = card_width - cover
    # The song-title band sits beneath the square cover so the album art keeps
    # its full area; the score is overlaid on the artwork instead.
    strip_h = int(cover * config["STRIP_RATIO"])
    box_height = cover + strip_h
    header_h = int(cover * config["HEADER_RATIO"])
    header_gap = int(spacing * config["HEADER_GAP_RATIO"])

    rows = max(1, (num_cards + columns - 1) // columns)

    image_height = (
        padding
        + header_h
        + header_gap
        + (rows * box_height)
        + (spacing * (rows - 1))
        + padding
    )

    return {
        "columns": columns,
        "padding": padding,
        "spacing": spacing,
        "card_width": card_width,
        "cover": cover,
        "left_width": left_width,
        "strip_h": strip_h,
        "box_height": box_height,
        "header_h": header_h,
        "header_gap": header_gap,
        "rows": rows,
        "image_width": image_width,
        "image_height": image_height,
        "font_rank": max(14, int(cover * 0.082)),
        "font_level": max(15, int(cover * 0.096)),
        "font_potential": max(12, int(cover * 0.066)),
        "font_cc": max(20, int(cover * 0.125)),
        "font_score": max(16, int(cover * 0.078)),
        "font_name": max(16, int(cover * 0.098)),
    }
