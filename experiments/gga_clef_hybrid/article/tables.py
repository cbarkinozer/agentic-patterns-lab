"""Per-game table as an image, for Medium (which has no tables)."""

from pathlib import Path

import matplotlib.pyplot as plt

ROWS = [
    ("Balloon popping", "Balon patlatma", 0.59, 0.87),
    ("Fruit catching", "Meyve yakalama", 0.08, 0.42),
    ("Rock rain", "Kaya yağmuru", 0.10, 0.40),
    ("Grid star collecting", "Kareli yıldız toplama", 0.01, 0.30),
    ("Fish eating", "Balık yeme", 0.03, 0.19),
    ("Mole whacking", "Köstebek vurma", 0.04, 0.10),
    ("Gem collecting", "Mücevher toplama", 0.01, 0.04),
    ("Grid maze", "Kareli labirent", 0.00, 0.04),
    ("asteroid_capitalist", "asteroid_capitalist", 0.19, 0.24),
    ("off_line", "off_line", 0.03, 0.02),
    ("blarglike", "blarglike", 0.00, 0.00),
    ("cavebots", "cavebots", 0.19, 0.13),
]
HEADS = {
    "en": ["Game (2 minutes, 3 runs)", "Explorer (no model)", "9B picks a skill"],
    "tr": ["Oyun (2 dakika, 3 deneme)", "Kâşif (modelsiz)", "Qwen3.5-9B seçince"],
}

for index, lang in enumerate(("en", "tr")):
    cells = []
    for row in ROWS:
        values = [f"{v:.2f}".replace(".", "," if lang == "tr" else ".") for v in row[2:]]
        cells.append([row[index], *values])
    figure, axes = plt.subplots(figsize=(7.5, 4.6), dpi=200)
    axes.axis("off")
    table = axes.table(
        cellText=cells,
        colLabels=HEADS[lang],
        colWidths=[0.44, 0.28, 0.28],
        cellLoc="center",
        loc="center",
    )
    table.auto_set_font_size(False)
    table.set_fontsize(10)
    table.scale(1, 1.5)
    for (line, column), cell in table.get_celld().items():
        cell.set_edgecolor("#dddddd")
        if column == 0:
            cell.set_text_props(ha="left")
        if line == 0:
            cell.set_text_props(weight="bold")
            cell.set_facecolor("#f2f2f2")
        elif column > 0:
            explorer, model = ROWS[line - 1][2:]
            mine, other = (explorer, model) if column == 1 else (model, explorer)
            if mine > other:
                cell.set_text_props(weight="bold")
    figure.savefig(Path(__file__).parent / f"per-game-{lang}.png", bbox_inches="tight")
    plt.close(figure)
