"""Product matching across platforms.

Each platform names the same item differently:
    Blinkit:   "Amul Taaza Toned Fresh Milk (500 ml)"
    Zepto:     "Amul Taaza Toned Milk 500ml Pouch"
We build a deterministic `match_key` = brand | core words | quantity in base units.
Exact key match handles most cases; the scraper falls back to fuzzy matching
(rapidfuzz) restricted to the same brand + quantity for the rest.
"""
import re

_UNIT_TO_BASE = {
    "ml": ("ml", 1), "l": ("ml", 1000), "ltr": ("ml", 1000), "litre": ("ml", 1000), "liter": ("ml", 1000),
    "g": ("g", 1), "gm": ("g", 1), "gms": ("g", 1), "gram": ("g", 1), "grams": ("g", 1), "kg": ("g", 1000),
    "pc": ("pc", 1), "pcs": ("pc", 1), "pack": ("pc", 1),
}
_QTY_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(" + "|".join(sorted(_UNIT_TO_BASE, key=len, reverse=True)) + r")\b", re.I)

# Marketing words that differ between platforms but don't change the product.
_NOISE = {"fresh", "pouch", "pack", "packet", "of", "the", "and", "new", "combo", "bottle", "jar", "refill"}


def parse_quantity(text: str) -> str | None:
    """'Aashirvaad Atta 5kg' -> '5000g' ; '1 L' -> '1000ml'"""
    m = _QTY_RE.search(text)
    if not m:
        return None
    base_unit, factor = _UNIT_TO_BASE[m.group(2).lower()]
    value = float(m.group(1)) * factor
    return f"{value:g}{base_unit}"


def name_words(text: str) -> list[str]:
    text = _QTY_RE.sub(" ", text.lower())
    return [w for w in re.findall(r"[a-z0-9]+", text) if w not in _NOISE]


def make_match_key(brand: str | None, name: str, quantity: str | None = None) -> str:
    brand_words = name_words(brand or "")
    core = [w for w in name_words(name) if w not in brand_words]
    qty = parse_quantity(quantity or "") or parse_quantity(name) or "na"
    return f"{'-'.join(brand_words) or 'na'}|{'-'.join(sorted(core))}|{qty}"
