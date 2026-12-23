"""B50 image renderer.

Follows the official Arcaea best-record poster: a light background, a header
band (wordmark / player ribbon banner with diamond avatar and PTT / generated
date), and a grid of dark purple cards. Each card pairs a left info panel
(rank, potential, clear badge, score) with a square album cover topped by a
difficulty diamond, plus a song-name strip beneath.
"""

from __future__ import annotations

import logging
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from config import Config

from .assets import get_difficulty_color, get_font, get_name_font, resampling_filter
from .layout import compute_layout
from .visuals import resolve_visual_kit

logger = logging.getLogger(__name__)

ASSETS_DIR = Path(__file__).resolve().parent.parent / "files"

CARD_BODY = (64, 54, 102)
CARD_LEFT = (42, 34, 70)
CARD_EDGE = (98, 88, 140)
BADGE_FILL = (28, 23, 48)
TEXT_LIGHT = (245, 245, 250)
TEXT_DIM = (168, 162, 196)
POTENTIAL_GOLD = (232, 196, 106)
TITLE_BAND = (216, 210, 234)
NAME_TEXT = (44, 38, 66)
VEIL_COLOR = (238, 236, 245)
VEIL_FACTOR = 0.5

# Fraction of the banner asset kept when rendering the header ribbon; the
# right portion is cropped so long banners do not leave empty ribbon space.
BANNER_CROP_RATIO = 0.85

# Clear-label to grade icon filename under files/grade_mini/.
GRADE_ICON_MAP = {
    "PURE": "pure",
    "EX+": "explus",
    "EX": "ex",
    "AA": "aa",
    "A": "a",
    "B": "b",
    "C": "c",
    "D": "d",
}

# Quiet placeholder for an empty cover slot: a vertical tone shift inside the
# card purple plus a faint song-initial monogram, so the slot reads as designed
# rather than unfinished when no jacket is available.
PLACEHOLDER_TOP = (72, 62, 112)
PLACEHOLDER_BOTTOM = (50, 42, 80)
MONOGRAM_COLOR = (96, 86, 138)


def _as_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _as_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _level_text(entry: dict[str, Any]) -> str:
    chart_constant = entry.get("chart_constant")

    if isinstance(chart_constant, (int, float)) and not isinstance(
        chart_constant, bool
    ):
        return f"{float(chart_constant):.1f}"

    display_level = entry.get("display_level")

    return str(display_level) if display_level else "N/A"


def text_width(draw: ImageDraw.ImageDraw, text: str, font: Any) -> int:
    """Measure rendered text width."""

    try:
        return int(draw.textlength(text, font=font))
    except AttributeError:  # pragma: no cover - old Pillow
        bbox = draw.textbbox((0, 0), text, font=font)
        return int(bbox[2] - bbox[0])


def fit_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: Any,
    max_width: int,
) -> str:
    """Truncate text with an ellipsis so it fits a pixel width."""

    if max_width <= 0:
        return ""

    if text_width(draw, text, font) <= max_width:
        return text

    truncated = text

    while truncated and text_width(draw, truncated + "...", font) > max_width:
        truncated = truncated[:-1]

    return (truncated + "...") if truncated else "..."


def _draw_centered(
    draw: ImageDraw.ImageDraw,
    center_x: float,
    center_y: float,
    text: str,
    fill: Any,
    font: Any,
    **kwargs: Any,
) -> None:
    """Draw ``text`` centered on a point without relying on anchor support."""

    bbox = draw.textbbox((0, 0), text, font=font)
    width = bbox[2] - bbox[0]
    height = bbox[3] - bbox[1]
    draw.text(
        (center_x - width / 2 - bbox[0], center_y - height / 2 - bbox[1]),
        text,
        fill=fill,
        font=font,
        **kwargs,
    )


def _output_directory(output_dir: str | Path | None) -> Path:
    if output_dir is not None:
        return Path(output_dir)

    if Config.TMP_DIR is not None:
        return Path(Config.TMP_DIR)

    return Path(tempfile.gettempdir()) / "tachy"


def _load_background(
    width: int,
    height: int,
    bg_path: Path | None = None,
) -> Image.Image:
    candidates: list[Path] = []
    if bg_path is not None:
        candidates.append(Path(bg_path))

    for path in candidates:
        if not path or not Path(path).exists():
            continue

        try:
            with Image.open(path) as source:
                src = source.convert("RGB")

            # Cover-fit: scale to fill and crop the overflow so the aspect
            # ratio is preserved instead of stretched.
            scale = max(width / src.width, height / src.height)
            scaled_w = int(src.width * scale) + 1
            scaled_h = int(src.height * scale) + 1
            loaded = src.resize((scaled_w, scaled_h), resampling_filter())
            left = (scaled_w - width) // 2
            top = (scaled_h - height) // 2
            loaded = loaded.crop((left, top, left + width, top + height))

            veil = Image.new("RGB", (width, height), VEIL_COLOR)
            return Image.blend(loaded, veil, VEIL_FACTOR)
        except Exception:  # noqa: BLE001 - fall back to a plain background
            logger.warning("Failed to load background image: %s", path)

    return Image.new("RGB", (width, height), VEIL_COLOR)


def _placeholder_cover(
    width: int,
    height: int,
    monogram: str,
) -> Image.Image:
    """A designed empty cover slot: tone-shifted purple + faint initial."""

    image = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(image)

    for row in range(height):
        ratio = row / max(1, height - 1)
        color = tuple(
            int(PLACEHOLDER_TOP[c] + (PLACEHOLDER_BOTTOM[c] - PLACEHOLDER_TOP[c]) * ratio)
            for c in range(3)
        )
        draw.line([(0, row), (width, row)], fill=color)

    letter = monogram.strip()[:1].upper() or "?"
    font = get_font(int(height * 0.5))
    bbox = draw.textbbox((0, 0), letter, font=font)
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]
    draw.text(
        ((width - text_w) / 2 - bbox[0], (height - text_h) / 2 - bbox[1]),
        letter,
        fill=MONOGRAM_COLOR,
        font=font,
    )

    return image


def _load_asset(name: str) -> Image.Image | None:
    path = ASSETS_DIR / name

    if not path.exists():
        return None

    try:
        with Image.open(path) as source:
            return source.convert("RGBA")
    except Exception:  # noqa: BLE001 - asset is optional
        logger.warning("Failed to load render asset: %s", name)
        return None


def _load_image(path: Path | None, fallback_name: str) -> Image.Image | None:
    """Load an RGBA image from an explicit path, falling back to a named asset."""

    if path is not None and Path(path).exists():
        try:
            with Image.open(path) as source:
                return source.convert("RGBA")
        except Exception:  # noqa: BLE001 - asset is optional
            logger.warning("Failed to load render image: %s", path)

    return _load_asset(fallback_name)


def _diamond_mask(size: int) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask)
    half = size / 2
    draw.polygon(
        [(half, 0), (size, half), (half, size), (0, half)],
        fill=255,
    )
    return mask


def _diamond_avatar(source: Image.Image, size: int) -> Image.Image:
    """Crop a square from the character art and mask it into a diamond."""

    side = min(source.size)
    left = (source.width - side) // 2
    top = (source.height - side) // 2
    cropped = source.crop((left, top, left + side, top + side)).resize(
        (size, size),
        resampling_filter(),
    )
    avatar = cropped.copy()
    avatar.putalpha(_diamond_mask(size))
    return avatar


def _rating_tier(ptt: float) -> int:
    """Map a potential value to its rating plate index (files/rating_bg).

    Bands follow the in-game table: 0-2.999, 3-6.999, 7-9.999, 10-10.999,
    11-11.999, 12-12.499, 12.5-12.999 and 13+ for plates 0..7.
    """

    if ptt < 3:
        return 0
    if ptt < 7:
        return 1
    if ptt < 10:
        return 2
    if ptt < 11:
        return 3
    if ptt < 12:
        return 4
    if ptt < 12.5:
        return 5
    if ptt < 13:
        return 6
    return 7


def _clear_label(entry: dict[str, Any]) -> str:
    label = entry.get("clear_label")

    if isinstance(label, str) and label.strip():
        return label.strip().upper()

    score = _as_int(entry.get("score"), 0)

    # Bands follow the in-game grade table; PURE overrides at perfect scores.
    if score >= 10_000_000:
        return "PURE"
    if score >= 9_900_000:
        return "EX+"
    if score >= 9_800_000:
        return "EX"
    if score >= 9_500_000:
        return "AA"
    if score >= 9_200_000:
        return "A"
    if score >= 8_900_000:
        return "B"
    if score >= 8_600_000:
        return "C"

    return "D"


def _draw_header(
    draw: ImageDraw.ImageDraw,
    image: Image.Image,
    layout: dict[str, int],
    player_name: str | None,
    ptt: float | None,
    generated_on: str | None,
    banner_path: Path | None = None,
    avatar_path: Path | None = None,
) -> None:
    padding = layout["padding"]
    header_h = layout["header_h"]
    image_width = layout["image_width"]

    font_small = get_font(max(16, int(header_h * 0.40)))

    # Official Arcaea wordmark lockup replaces the typed title lines. Trim the
    # transparent padding first so the mark sits flush against the left edge.
    logo = _load_asset("arcaea_logo.png")
    if logo is not None:
        alpha_box = logo.getchannel("A").point(lambda v: 255 if v > 40 else 0).getbbox()
        if alpha_box:
            logo = logo.crop(alpha_box)
        logo_h = int(header_h * 1.12)
        logo_w = int(logo_h * (logo.width / logo.height))
        resized_logo = logo.resize((logo_w, logo_h), resampling_filter())
        image.paste(resized_logo, (padding, padding + (header_h - logo_h) // 2), resized_logo)

    if generated_on:
        gen = f"Generated on: {generated_on}"
        gen_w = text_width(draw, gen, font_small)
        gx = image_width - padding - gen_w
        gy = int(padding + header_h * 0.32)
        # Pick ink by the background luminance behind the date so it stays legible.
        bbox = draw.textbbox((0, 0), gen, font=font_small)
        region = image.crop((gx, gy, gx + gen_w, gy + (bbox[3] - bbox[1])))
        hist = region.convert("L").histogram()
        mean_lum = sum(i * c for i, c in enumerate(hist)) / max(1, sum(hist))
        draw.text(
            (gx, gy),
            gen,
            fill=(58, 52, 86) if mean_lum > 140 else (232, 229, 242),
            font=font_small,
        )

    banner = _load_image(banner_path, "banners/course_banner_1.png")
    ribbon_h = int(header_h * 0.62)
    # Render the banner with its right portion cropped so the ribbon stays
    # compact; cluster geometry below is unchanged.
    if banner is not None:
        crop_w = max(1, int(banner.width * BANNER_CROP_RATIO))
        banner = banner.crop((0, 0, crop_w, banner.height))
    ribbon_w = (
        int(ribbon_h * (banner.width / banner.height))
        if banner is not None
        else int(header_h * 3.8)
    )

    avatar_size = int(header_h * 1.12)
    overlap = max(int(avatar_size * 0.36), header_h // 8)

    cluster_width = ribbon_w + (avatar_size - overlap)
    start_x = (image_width - cluster_width) // 2

    avatar_y = padding + (header_h - avatar_size) // 2
    ribbon_y = padding + (header_h - ribbon_h) // 2

    resized_banner = None
    if banner is not None:
        resized_banner = banner.resize((ribbon_w, ribbon_h), resampling_filter())
        image.paste(resized_banner, (start_x, ribbon_y), resized_banner)

    name = player_name or "Player"
    name_size = max(16, int(header_h * 0.42))
    font_name = get_name_font(name_size)
    # The name hugs the right end of the visible ribbon, keeping a small margin.
    name_margin = max(12, int(ribbon_h * 0.22))

    # Light banner ribbons need dark ink so the player name stays readable.
    name_fill = TEXT_LIGHT
    if resized_banner is not None:
        region = resized_banner.crop((0, 0, max(1, ribbon_w - overlap), ribbon_h)).convert("L")
        hist = region.histogram()
        mean_lum = sum(i * c for i, c in enumerate(hist)) / max(1, sum(hist))
        if mean_lum > 150:
            name_fill = (32, 28, 52)

    # Glyph-by-glyph with a whisper of tracking (0.2%); same-colour hairline
    # stroke keeps the light face from looking too thin.
    tracking = name_size * 0.002
    name_stroke = max(1, name_size // 24)
    name_y = ribbon_y + ribbon_h / 2
    total_w = sum(text_width(draw, ch, font_name) for ch in name)
    total_w += tracking * (len(name) - 1)
    pen_x = start_x + ribbon_w - overlap - name_margin - total_w
    for ch in name:
        draw.text(
            (pen_x, name_y),
            ch,
            fill=name_fill,
            font=font_name,
            anchor="lm",
            stroke_width=name_stroke,
            stroke_fill=name_fill,
        )
        pen_x += text_width(draw, ch, font_name) + tracking

    char_image = _load_image(avatar_path, "char_icons/unknown_icon.png")
    avatar_x = start_x + ribbon_w - overlap

    if char_image is not None:
        avatar = _diamond_avatar(char_image, avatar_size)
        image.paste(avatar, (avatar_x, avatar_y), avatar)

    if ptt is not None and char_image is not None:
        # Potential value on its in-game tier plate at the avatar's corner;
        # integer part large and decimals smaller, like the in-game readout.
        ptt_size = max(14, int(header_h * 0.32))
        font_ptt = get_font(ptt_size)
        tier = _rating_tier(ptt)
        plate = _load_asset(f"rating_bg/rating_{tier}.png")
        int_part = str(int(ptt))
        dec_part = "." + f"{ptt - int(ptt):.3f}".split(".")[1]
        font_dec = get_font(max(10, int(ptt_size * 0.6)))
        w_int = text_width(draw, int_part, font_ptt)
        w_dec = text_width(draw, dec_part, font_dec)
        total_w = w_int + w_dec
        side = int(max(total_w * 1.15, header_h * 0.42))
        half = side // 2
        # Sit on the avatar's bottom-right edge with a slight overlap, as in-game.
        cx = min(avatar_x + avatar_size - int(half * 0.5) + 4, image_width - padding - half)
        cy = min(
            avatar_y + avatar_size - int(half * 0.75) + 4,
            padding + header_h + int(layout["header_gap"] * 0.7) - half,
        )
        if plate is not None:
            resized_plate = plate.resize((side, side), resampling_filter())
            image.paste(resized_plate, (cx - half, cy - half), resized_plate)
        start_x = cx - total_w / 2
        stroke = max(1, ptt_size // 10)
        # Shared baseline so the smaller decimals sit on the same bottom line.
        baseline_y = cy + int(ptt_size * 0.36)
        draw.text(
            (start_x, baseline_y),
            int_part,
            fill=TEXT_LIGHT,
            font=font_ptt,
            anchor="ls",
            stroke_width=stroke,
            stroke_fill=(66, 64, 76),
        )
        draw.text(
            (start_x + w_int, baseline_y),
            dec_part,
            fill=TEXT_LIGHT,
            font=font_dec,
            anchor="ls",
            stroke_width=max(2, stroke - 1),
            stroke_fill=(66, 64, 76),
        )


def create_image(
    data: Sequence[dict[str, Any]],
    filename_base: str,
    output_dir: str | Path | None = None,
    *,
    player_name: str | None = None,
    ptt: float | None = None,
    generated_on: str | None = None,
    user: dict[str, Any] | None = None,
) -> str:
    """Generate the B50 image and return its path."""

    records = list(data)

    if not records:
        raise ValueError("Cannot render a B50 image without records")

    base_name = Path(str(filename_base)).name

    if not base_name:
        raise ValueError("filename_base must not be empty")

    kit = resolve_visual_kit(user)

    layout = compute_layout(len(records))
    padding = layout["padding"]
    spacing = layout["spacing"]
    card_width = layout["card_width"]
    cover = layout["cover"]
    left_width = layout["left_width"]
    strip_h = layout["strip_h"]
    box_height = layout["box_height"]
    columns = layout["columns"]

    font_rank = get_font(layout["font_rank"])
    font_level = get_font(layout["font_level"])
    font_potential = get_font(layout["font_potential"])
    font_cc = get_font(layout["font_cc"])
    font_score = get_font(layout["font_score"])
    font_name = get_font(layout["font_name"])

    image = _load_background(
        layout["image_width"],
        layout["image_height"],
        kit["background"],
    )
    draw = ImageDraw.Draw(image)

    grid_top = padding + layout["header_h"] + layout["header_gap"]

    try:
        for index, entry in enumerate(records):
            column = index % columns
            row = index // columns
            x = padding + column * (card_width + spacing)
            y = grid_top + row * (box_height + spacing)

            draw.rounded_rectangle(
                [x, y, x + card_width, y + box_height],
                radius=int(cover * 0.04),
                fill=CARD_BODY,
                outline=CARD_EDGE,
                width=2,
            )
            draw.rectangle(
                [x, y, x + left_width, y + cover],
                fill=CARD_LEFT,
            )

            cover_path = entry.get("cover_path") or None
            cover_drawn = False

            if cover_path and Path(str(cover_path)).exists():
                try:
                    with Image.open(str(cover_path)) as source:
                        cover_image = source.convert("RGB").resize(
                            (card_width - left_width, cover),
                            resampling_filter(),
                        )
                        image.paste(cover_image, (x + left_width, y))

                    cover_drawn = True
                except Exception:  # noqa: BLE001 - fall back to placeholder
                    logger.debug("Failed to render album cover", exc_info=True)

            if not cover_drawn:
                image.paste(
                    _placeholder_cover(
                        card_width - left_width,
                        cover,
                        str(entry.get("song_name") or "?"),
                    ),
                    (x + left_width, y),
                )

            rank_text = f"#{index + 1}"
            rank_w = text_width(draw, rank_text, font_rank)
            rk_pad = max(8, int(layout["font_rank"] * 0.6))
            rk_h = layout["font_rank"] + rk_pad

            draw.rectangle([x, y, x + rank_w + rk_pad * 2, y + rk_h], fill=(14, 10, 30))
            _draw_centered(draw, x + (rank_w + rk_pad * 2) / 2, y + rk_h / 2, rank_text, TEXT_LIGHT, font_rank)

            level_label = str(entry.get("display_level") or _level_text(entry)).strip()
            lv_h = int(layout["font_level"] * 1.75)
            lv_pad = max(8, int(lv_h * 0.42))
            lv_w = text_width(draw, level_label, font_level) + lv_pad * 2

            draw.rectangle([x + card_width - lv_w, y, x + card_width, y + lv_h], fill=get_difficulty_color(_as_int(entry.get("difficulty"), 0)))
            _draw_centered(draw, x + card_width - lv_w / 2, y + lv_h / 2, level_label, "white", font_level)

            lp_cx = x + left_width / 2

            draw.text((lp_cx, y + int(cover * 0.26)), "POTENTIAL", fill=TEXT_DIM, font=font_potential, anchor="mm")
            cc_color = POTENTIAL_GOLD if index < 10 else TEXT_LIGHT
            # Score-based achieved potential, not the chart's base constant.
            achieved = float(entry.get("play_rating") or 0.0)
            _draw_centered(draw, lp_cx, y + int(cover * 0.40), f"{achieved:.3f}", cc_color, font_cc)

            clear_label = _clear_label(entry)
            badge_r = int(left_width * 0.42)
            badge_cy = y + int(cover * 0.70)
            draw.polygon([(lp_cx, badge_cy - badge_r), (lp_cx + badge_r, badge_cy), (lp_cx, badge_cy + badge_r), (lp_cx - badge_r, badge_cy)], fill=BADGE_FILL, outline=CARD_EDGE)
            grade_icon = GRADE_ICON_MAP.get(clear_label)
            icon_img = _load_asset(f"grade_mini/{grade_icon}.png") if grade_icon else None
            if icon_img is not None:
                # Oversized so the glyph reads clearly over the diamond.
                icon_h = int(left_width * 0.78)
                resized_icon = icon_img.resize(
                    (int(icon_img.width * icon_h / icon_img.height), icon_h),
                    resampling_filter(),
                )
                image.paste(
                    resized_icon,
                    (int(lp_cx - resized_icon.width / 2), int(badge_cy - icon_h / 2)),
                    resized_icon,
                )
            else:
                _draw_centered(draw, lp_cx, badge_cy, clear_label, TEXT_LIGHT, get_font(max(14, int(left_width * 0.36))))

            band_top = y + cover
            art_x = x + left_width
            art_w = card_width - left_width
            scrim_h = int(cover * 0.28)
            scrim = Image.new("L", (art_w, scrim_h))
            sdraw = ImageDraw.Draw(scrim)
            for row in range(scrim_h):
                v = int(((row / max(1, scrim_h - 1)) ** 1.4) * 235)
                sdraw.line([(0, row), (art_w, row)], fill=v)
            image.paste(Image.new("RGB", (art_w, scrim_h), (6, 4, 14)), (art_x, band_top - scrim_h), scrim)

            score_text = f"{_as_int(entry.get('score')):,}"
            draw.text(
                (art_x + int(art_w * 0.06), band_top - layout["font_score"] * 0.95),
                score_text,
                fill=TEXT_LIGHT,
                font=font_score,
                anchor="lm",
            )

            draw.rectangle(
                [x, band_top, x + card_width, y + box_height],
                fill=TITLE_BAND,
            )
            name_text = fit_text(
                draw,
                str(entry.get("song_name") or "Unknown"),
                font_name,
                int(card_width * 0.92),
            )
            nb = draw.textbbox((0, 0), name_text, font=font_name)
            draw.text(
                (x + int(card_width * 0.04), band_top + (strip_h - (nb[3] - nb[1])) / 2 - nb[1]),
                name_text,
                fill=NAME_TEXT,
                font=font_name,
            )

        _draw_header(
            draw,
            image,
            layout,
            player_name,
            ptt,
            generated_on,
            kit["banner"],
            kit["icon"],
        )

        output_dir_path = _output_directory(output_dir)
        output_dir_path.mkdir(parents=True, exist_ok=True)
        image_path = output_dir_path / f"{base_name}.png"
        image.save(image_path)
    finally:
        image.close()

    return str(image_path)
