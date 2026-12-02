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


def draw_league_flag(draw, league, x, y):
    name = str(league).casefold()
    flags = {
        "spain": ("la liga", "segunda", "primera division"),
        "argentina": ("liga profesional", "primera nacional", "primera b"),
        "england": ("premier league", "championship", "league one", "league two"),
        "italy": ("serie a", "serie b", "coppa italia"),
        "germany": ("bundesliga", "2. bundesliga"),
        "france": ("ligue 1", "ligue 2"),
        "netherlands": ("eredivisie", "eerste divisie"),
        "brazil": ("brasileirao", "serie a brazil", "serie b brazil"),
        "colombia": ("primera a", "primera b", "liga betplay"),
    }
    palettes = {
        "spain": [(190, 25, 35), (255, 205, 0), (190, 25, 35)],
        "argentina": [(120, 205, 240), (255, 255, 255), (120, 205, 240)],
        "england": [(245, 245, 245), (195, 25, 35), (245, 245, 245)],
        "italy": [(0, 145, 75), (255, 255, 255), (205, 35, 45)],
        "germany": [(0, 0, 0), (210, 25, 35), (255, 205, 0)],
        "france": [(20, 65, 160), (255, 255, 255), (220, 35, 45)],
        "netherlands": [(190, 25, 35), (255, 255, 255), (25, 55, 145)],
        "brazil": [(0, 145, 70), (255, 215, 0), (0, 145, 70)],
        "colombia": [(255, 210, 0), (20, 65, 160), (195, 25, 35)],
    }
    country = next((key for key, aliases in flags.items() if any(alias in name for alias in aliases)), None)
    if country is None:
        return
    x1, y1, x2, y2 = scaled((x, y, x + 27, y + 17))
    colors = palettes[country]
    if country in ("italy", "france"):
        for i, color in enumerate(colors):
            draw.rectangle((x1 + i * (x2-x1)//3, y1, x1 + (i+1) * (x2-x1)//3, y2), fill=color)
    else:
        for i, color in enumerate(colors):
            draw.rectangle((x1, y1 + i * (y2-y1)//3, x2, y1 + (i+1) * (y2-y1)//3), fill=color)
    draw.rectangle((x1, y1, x2, y2), outline=(0, 0, 0), width=scaled((1,))[0])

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

    # Layout matched to the user's reference poster (2 Dec 2026):
    # league banner above each match; home | kickoff | away on one line;
    # over-corners line below, odds in the existing right-hand field.
    # All text stays inside the template's original reserved fields.
    match_rows = (315, 437)
    for (home, away, league, line, odds, kickoff), y in zip(rows, match_rows):
        team_style = {"stroke_width": 2, "stroke_fill": (0, 0, 0)}

        # League name in the pill-shaped strip from the user's reference poster.
        league_text = league.upper()
        pill = scaled((170, y-58, 535, y-20))
        draw.rounded_rectangle(pill, radius=scaled((18,))[0],
                               fill=(3, 12, 4), outline=(125, 255, 0),
                               width=scaled((4,))[0])
        draw_league_flag(draw, league, 287, y-49)
        center(draw, scaled((310, y-55, 515, y-22)), league_text,
               fit(draw, league_text, 300, 34, 18), (255, 255, 255),
               stroke_width=2, stroke_fill=(0, 0, 0))

        # Home | kickoff | away on one horizontal line, matching the reference.
        draw.rectangle(scaled((298, y-3, 402, y+32)), fill=(2, 8, 3))
        for separator_x in (300, 400):
            draw.line((round(separator_x*SCALE), round((y-3)*SCALE),
                       round(separator_x*SCALE), round((y+32)*SCALE)),
                      fill=(125, 255, 0), width=scaled((3,))[0])
        center(draw, scaled((28, y-3, 300, y+32)), home,
               fit(draw, home, 408, 40, 22), (255, 255, 255), **team_style)
        kickoff_text = kickoff.strftime("%H:%M")
        center(draw, scaled((300, y-3, 400, y+32)), kickoff_text,
               fit(draw, kickoff_text, 150, 40, 25), (255, 255, 255),
               **team_style)
        center(draw, scaled((400, y-3, 695, y+32)), away,
               fit(draw, away, 442, 40, 20), (255, 255, 255), **team_style)

        # Existing lower strip: market line and odds, without adding graphics.
        line_text = f"OVER {line:.1f} ROGÓW"
        center(draw, scaled((125, y+35, 560, y+70)), line_text,
               fit(draw, line_text, 652, 34, 22), (255, 255, 255),
               stroke_width=2, stroke_fill=(0, 0, 0))
        odds_text = f"{odds:.2f}"
        center(draw, scaled((565, y+34, 700, y+72)), odds_text,
               fit(draw, odds_text, 202, 52, 30), (0, 0, 0))

    combined, payout = calculate_coupon_totals([rows[0][4], rows[1][4]], stake)
    center(draw, scaled((235, 505, 425, 558)), f"{combined:.2f}",
           fit(draw, f"{combined:.2f}", 270, 37, 22), (190, 255, 0))
    center(draw, scaled((430, 505, 700, 558)), f"{payout:.2f} PLN",
           fit(draw, f"{payout:.2f} PLN", 390, 32, 18), (255, 235, 0))

    output = BytesIO()
    im.save(output, format="PNG", optimize=True)
    output.seek(0)
    return output
