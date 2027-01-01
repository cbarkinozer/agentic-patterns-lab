"""Draws the two article figures as PNG (Medium takes images only). Needs Pillow."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent
FONTS = "/System/Library/Fonts/Supplemental/"
SURFACE, INK, SOFT, LINE = "#fcfcfb", "#0b0b0b", "#52514e", "#c9c8c2"
BLUE, BLUE_PALE, GREY_PALE = "#2a78d6", "#e3eefb", "#efeee9"


TR = {'The model chooses once. Code plays.': 'İlk tasarım: model bir kez seçer, kod oynar.', 'ONCE PER GAME (about 10 s)': 'OYUN BAŞINA BİR KEZ (yaklaşık 10 sn)', 'One screenshot': 'Tek ekran görüntüsü',
    "plus the game's description": 've oyunun açıklaması', 'and controls': 'ile kontrolleri', 'local, 4-bit, thinking off': 'yerel, 4 bit, düşünme kapalı', 'fills in a fixed form': 'sabit bir formu doldurur', 'A skill and its colours': 'Bir beceri ve renkleri', 'EVERY 0.2 s, WHILE THE GAME KEEPS RUNNING (code only)': 'HER 0,2 SANİYEDE, OYUN DURMADAN AKARKEN (yalnızca kod)', 'See': 'Gör', 'split the frame into coloured': 'ekranı renkli nesnelere ayırır,',
    "objects with speeds; 'me' is": "hızlarını ölçer; tuşlarla", 'what moves with my keys': 'birlikte hareket eden “ben”im', 'Act with the skill': 'Beceriyle hareket et', 'collect, click, dodge lanes,': 'topla, tıkla, şerit değiştir,', 'walk a grid, or shoot': 'karelerde yürü ya da ateş et', 'Keys and mouse': 'Tuşlar ve fare', 'sent to the game': 'oyuna gönderilir', 'Explorer (no model)': 'Kâşif (modelsiz)', 'gets past menus and fills in': 'menüleri geçer; becerinin', 'when the skill has no move': 'hamlesi yoksa devreye girer', 'Choosing a ready skill scored highest': 'Model denemelerinde en iyisi: bir kez seçmek', 'Mean score, 0 to 1. 12 games, 2 minutes each, 3 seeds. Local runs, not leaderboard scores.': 'Ortalama puan, 0–1. 12 oyun, her biri 2 dakika, 3 tekrar. Kendi denemelerimiz; liderlik tablosu puanı değil.', '9B picks a skill once': 'Qwen3.5-9B beceriyi bir kez seçiyor', 'Same, before we fixed our form': 'Aynısı, form düzeltilmeden önce', 'Qwen4-35B picks a skill': 'Qwen4-35B beceri seçiyor', 'Qwen4-35B writes its own code': 'Qwen4-35B kendi kodunu yazıyor', '9B rewrites its code during play': 'Qwen3.5-9B oyunda kodunu yeniliyor', '9B writes combined skills once': 'Qwen3.5-9B becerileri birleştiriyor', 'Game2Player-4B decides every action': 'Game2Player-4B her hamleyi seçiyor'}
LANGUAGE = "en"


def t(text):
    return TR[text] if LANGUAGE == "tr" else text


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONTS + ("Arial Bold.ttf" if bold else "Arial.ttf"), size)


def box(draw, at, title, body, fill):
    x, y, w, h = at
    draw.rounded_rectangle((x, y, x + w, y + h), 16, fill=fill, outline=LINE, width=2)
    draw.text((x + 24, y + 18), TR.get(title, title) if LANGUAGE == "tr" else title, font=font(30, True), fill=INK)
    for index, line in enumerate(body):
        draw.text((x + 24, y + 64 + 34 * index), TR.get(line, line) if LANGUAGE == "tr" else line, font=font(24), fill=SOFT)


def arrow(draw, start, end):
    draw.line((start, end), fill=SOFT, width=4)
    (x, y), down = end, end[0] == start[0]
    head = [(x, y), (x - 10, y - 16), (x + 10, y - 16)] if down else [(x, y), (x - 16, y - 10), (x - 16, y + 10)]
    draw.polygon(head, fill=SOFT)


def architecture() -> None:
    image = Image.new("RGB", (1600, 1000), SURFACE)
    draw = ImageDraw.Draw(image)
    draw.text((50, 36), t("The model chooses once. Code plays."), font=font(44, True), fill=INK)
    draw.text((50, 110), t("ONCE PER GAME (about 10 s)"), font=font(24, True), fill=BLUE)
    box(draw, (50, 150, 420, 200), "One screenshot", ["plus the game's description", "and controls"], GREY_PALE)
    box(draw, (590, 150, 420, 200), "Qwen3.5-9B", ["local, 4-bit, thinking off", "fills in a fixed form"], BLUE_PALE)
    box(draw, (1130, 150, 420, 200), "A skill and its colours", ['lanes(catch="red",', '      avoid="black")'], BLUE_PALE)
    arrow(draw, (470, 250), (590, 250))
    arrow(draw, (1010, 250), (1130, 250))
    draw.text((50, 430), t("EVERY 0.2 s, WHILE THE GAME KEEPS RUNNING (code only)"), font=font(24, True), fill=BLUE)
    box(draw, (50, 470, 420, 220), "See", ["split the frame into coloured", "objects with speeds; 'me' is", "what moves with my keys"], GREY_PALE)
    box(draw, (590, 470, 420, 220), "Act with the skill", ["collect, click, dodge lanes,", "walk a grid, or shoot"], GREY_PALE)
    box(draw, (1130, 470, 420, 220), "Keys and mouse", ["sent to the game"], GREY_PALE)
    arrow(draw, (470, 580), (590, 580))
    arrow(draw, (1010, 580), (1130, 580))
    arrow(draw, (1340, 350), (1340, 400))
    draw.line(((1340, 400), (800, 400)), fill=SOFT, width=4)
    arrow(draw, (800, 400), (800, 470))
    box(draw, (590, 780, 420, 180), "Explorer (no model)", ["gets past menus and fills in", "when the skill has no move"], GREY_PALE)
    arrow(draw, (800, 690), (800, 780))
    image.save(HERE / f"architecture-{LANGUAGE}.png")


def scores() -> None:
    rows = [
        ("9B picks a skill once", 0.23),
        ("Same, before we fixed our form", 0.18),
        ("Qwen4-35B picks a skill", 0.18),
        ("Qwen4-35B writes its own code", 0.18),
        ("9B rewrites its code during play", 0.16),
        ("9B writes combined skills once", 0.15),
        ("Game2Player-4B decides every action", 0.03),
    ]
    image = Image.new("RGB", (1600, 860), SURFACE)
    draw = ImageDraw.Draw(image)
    draw.text((50, 36), t("Choosing a ready skill scored highest"), font=font(44, True), fill=INK)
    draw.text((50, 100), t("Mean score, 0 to 1. 12 games, 2 minutes each, 3 seeds. Local runs, not leaderboard scores."), font=font(26), fill=SOFT)
    left, full = 620, 850
    for index, (name, value) in enumerate(rows):
        y = 180 + 92 * index
        draw.text((left - 24, y + 26), t(name), font=font(28, index == 0), fill=INK, anchor="rm")
        end = left + full * value / 0.25
        draw.rounded_rectangle((left - 8, y, end, y + 52), 8, fill=BLUE)
        draw.rectangle((left - 8, y, left, y + 52), fill=SURFACE)
        draw.text((end + 16, y + 26), f"{value:.2f}".replace(".", "," if LANGUAGE == "tr" else "."), font=font(28, True), fill=INK, anchor="lm")
    draw.line((left, 166, left, 180 + 92 * len(rows) - 26), fill=LINE, width=2)
    image.save(HERE / f"scores-{LANGUAGE}.png")


def explorer_tr() -> None:
    """The best player, for the Turkish article."""
    image = Image.new("RGB", (1600, 760), SURFACE)
    draw = ImageDraw.Draw(image)
    draw.text((50, 36), "En iyi oyuncumuz: modelsiz kâşif", font=font(44, True), fill=INK)
    draw.text((50, 110), "HER KARARDA (model yok, oyun durmadan akıyor)", font=font(24, True), fill=BLUE)
    box(draw, (50, 150, 420, 220), "Ekran ve kontroller", ["ekran görüntüsü, oyunun", "açıklaması ve kontrolleri"], GREY_PALE)
    box(draw, (590, 150, 420, 220), "Oyun tarzını seçer", ["kontrol metnine bakar:", "sıra tabanlı, nişan al,", "yönlendir ya da tıkla"], BLUE_PALE)
    box(draw, (1130, 150, 420, 220), "Tuşlar ve fare", ["oyuna gönderilir"], GREY_PALE)
    arrow(draw, (470, 260), (590, 260))
    arrow(draw, (1010, 260), (1130, 260))
    arrow(draw, (800, 370), (800, 460))
    box(draw, (590, 460, 420, 220), "Takılırsa menü dener", ["ekran donunca ve arada bir:", "yeniden başlatma tuşu, Space,", "Enter, butona tıklama"], GREY_PALE)
    draw.text((50, 705), "Herkese açık 4 oyun, 10 dakika: kâşif %23,2, model kullanan en iyi oyuncu %20,2.", font=font(26), fill=SOFT)
    image.save(HERE / "explorer-tr.png")


if __name__ == "__main__":
    for LANGUAGE in ("en", "tr"):
        architecture()
        scores()
    explorer_tr()
