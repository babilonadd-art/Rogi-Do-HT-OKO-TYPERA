"""Render FT doubles on the user's complete original green/black poster template."""
from io import BytesIO
from pathlib import Path
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from zoneinfo import ZoneInfo
from PIL import Image, ImageDraw, ImageFont

TZ = ZoneInfo("Europe/Warsaw")
W, H = 1080, 1127
SCALE = 1.5
SOURCE_TEMPLATE = Path(__file__).resolve().parent / "rogi_ft_template_new.png"


def font(size):
    for path in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                 "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            pass
    return ImageFont.load_default()


def fit(draw, value, max_width, high=34, low=12):
    for size in range(high, low - 1, -1):
        selected = font(size)
        if draw.textbbox((0, 0), str(value), font=selected)[2] <= max_width:
            return selected
    return font(low)


def center(draw, bounds, value, selected_font, color, **options):
    x1, y1, x2, y2 = bounds
    box = draw.textbbox((0, 0), str(value), font=selected_font)
    width, height = box[2] - box[0], box[3] - box[1]
    draw.text((x1 + (x2-x1-width)/2, y1 + (y2-y1-height)/2 - box[1]),
              str(value), font=selected_font, fill=color, **options)


def scaled(bounds):
    return tuple(round(v * SCALE) for v in bounds)


def calculate_coupon_totals(leg_odds, stake):
    if len(leg_odds) != 2:
        raise ValueError("Dubel musi zawierać dokładnie dwa kursy")
    combined = (Decimal(str(leg_odds[0])) * Decimal(str(leg_odds[1]))).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP)
    payout = (Decimal(str(stake)) * combined).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP)
    return combined, payout


def _bull_artwork():
    """Backward-compatible name; returns the FULL user poster, not a bull crop."""
    if not SOURCE_TEMPLATE.is_file():
        raise FileNotFoundError(f"Brak pełnego oryginalnego szablonu użytkownika: {SOURCE_TEMPLATE}")
    with Image.open(SOURCE_TEMPLATE) as source:
        return source.convert("RGB").copy()


def render_coupon_image(legs, total_odds, stake, coupon_no=1, tax_rate=.12,
                        watermark_id=None, settled=False, night=False):
    if len(legs) != 2:
        raise ValueError("Dubel musi zawierać dokładnie dwa mecze")
    rows = []
    for leg in legs:
        home, away = str(leg.get("home") or "").strip(), str(leg.get("away") or "").strip()
        league = str(leg.get("league") or "").strip()
        if not home or not away or not league or home.lower() in {"a","b","mecz a","mecz b","team a"} or away.lower() in {"a","b","mecz a","mecz b","team b"}:
            raise ValueError("Brak prawdziwej nazwy drużyny lub ligi")
        line, odds = float(leg.get("line", 0)), float(leg.get("odds", 0))
        if not settled and not 8.5 <= line <= 9.5:
            raise ValueError("Nieprawidłowa linia rożnych FT")
        if not settled and odds <= 1.0:
            raise ValueError("Nieprawidłowy kurs meczu")
        if leg.get("start_ts") is None:
            raise ValueError("Brak daty i godziny rozpoczęcia meczu")
        kickoff = datetime.fromtimestamp(int(leg["start_ts"]), timezone.utc).astimezone(TZ)
        rows.append((home, away, league, line, odds, kickoff))
    stake, total_odds = float(stake), float(total_odds)
    if stake <= 0 or total_odds <= 0:
        raise ValueError("Nieprawidłowa stawka lub kurs")
    if abs(rows[0][4] * rows[1][4] - total_odds) > .02:
        raise ValueError("Kurs łączny nie zgadza się z kursami obu meczów")

    # Preserve the complete original artwork: bull, crown, stadium, green frame,
    # football, bottom slogan and all decorative elements remain untouched.
    im = _bull_artwork().resize((W, H), Image.Resampling.LANCZOS)
    draw = ImageDraw.Draw(im)

    for index, (home, away, league, line, odds, kickoff) in enumerate(rows):
        y = 300 + index * 90
        # Give team names their own high-contrast panel and independent
        # widths. A single combined fixture string could shrink too far or
        # blend into the bright original artwork.
        panel = Image.new("RGBA", im.size, (0, 0, 0, 0))
        panel_draw = ImageDraw.Draw(panel)
        panel_draw.rounded_rectangle(
            scaled((12, y+1, 358, y+49)), radius=12,
            fill=(0, 0, 0, 205), outline=(190, 255, 0, 255), width=3
        )
        im = Image.alpha_composite(im.convert("RGBA"), panel).convert("RGB")
        draw = ImageDraw.Draw(im)
        center(draw, scaled((18, y+4, 164, y+47)), home,
               fit(draw, home, 210, 24, 13), (255, 255, 255),
               stroke_width=3, stroke_fill=(0, 0, 0))
        center(draw, scaled((164, y+4, 207, y+47)), "VS",
               fit(draw, "VS", 58, 18, 14), (190, 255, 0),
               stroke_width=2, stroke_fill=(0, 0, 0))
        center(draw, scaled((207, y+4, 352, y+47)), away,
               fit(draw, away, 210, 24, 13), (255, 255, 255),
               stroke_width=3, stroke_fill=(0, 0, 0))
        # League/date and kickoff are deliberately separated: long league names
        # must never shrink or push the match time out of view.
        details = f"{league}  •  {kickoff.strftime('%d.%m')}"
        center(draw, scaled((18, y+49, 225, y+80)), details,
               fit(draw, details, 310, 16, 10), (245, 245, 245),
               stroke_width=2, stroke_fill=(0, 0, 0))
        kickoff_text = kickoff.strftime('%H:%M')
        center(draw, scaled((225, y+45, 355, y+82)), kickoff_text,
               fit(draw, kickoff_text, 185, 31, 24), (255, 230, 0),
               stroke_width=3, stroke_fill=(0, 0, 0))
        line_text = f"OVER {line:.1f} ROGÓW"
        center(draw, scaled((365, y+8, 530, y+72)), line_text,
               fit(draw, line_text, 240, 20, 13), (255, 255, 255))
        center(draw, scaled((535, y+3, 700, y+76)), f"{odds:.2f}",
               fit(draw, f"{odds:.2f}", 235, 43, 26), (0, 0, 0))

    combined, payout = calculate_coupon_totals([rows[0][4], rows[1][4]], stake)
    center(draw, scaled((235, 505, 425, 558)), f"{combined:.2f}",
           fit(draw, f"{combined:.2f}", 270, 37, 22), (190, 255, 0))
    center(draw, scaled((430, 505, 700, 558)), f"{payout:.2f} PLN",
           fit(draw, f"{payout:.2f} PLN", 390, 32, 18), (255, 235, 0))

    output = BytesIO()
    im.save(output, format="PNG", optimize=True)
    output.seek(0)
    return output
