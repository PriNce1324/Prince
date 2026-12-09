"""Demo data so the Excel pipeline can be previewed without touching Amazon."""

from __future__ import annotations

import hashlib

from .config import ScriptConfig
from .models import CatalogResult, CategoryStats, Product
from .parsing import build_affiliate_url, canonical_product_url
from .utils import utc_now_iso

ADJECTIVES = ["Wireless", "Compact", "Premium", "Portable", "Rechargeable", "Stainless Steel",
              "Ergonomic", "Smart", "Ultra-Slim", "Heavy-Duty", "Foldable", "Waterproof"]
QUALIFIERS = ["with Fast Charging", "for Home Office", "with Carry Case", "2-Pack",
              "Model X", "Pro Edition", "with LED Display", "One-Size", "Starter Kit", "Gen 2"]

# Category keyword -> realistic product nouns, so demo output reads like a catalog.
CATEGORY_NOUNS = {
    "electronics": ["Bluetooth Speaker", "Noise-Cancelling Headphones", "4K Streaming Stick", "Power Bank"],
    "computer": ["Laptop Stand", "USB-C Hub", "Wireless Mouse", "Mechanical Keyboard"],
    "cell phone": ["Phone Case", "Screen Protector", "Magnetic Charger", "Car Mount"],
    "home": ["Air Purifier", "LED Desk Lamp", "Throw Blanket", "Storage Bin"],
    "kitchen": ["Chef Knife", "Electric Kettle", "Coffee Grinder", "Cast Iron Skillet"],
    "health": ["Vitamin D3 Softgels", "Air Humidifier", "First Aid Kit", "Digital Thermometer"],
    "beauty": ["Facial Cleanser", "Hair Dryer", "Makeup Brush Set", "Sheet Mask"],
    "sports": ["Yoga Mat", "Adjustable Dumbbell", "Running Shoes", "Bike Helmet"],
    "toys": ["Building Block Set", "Board Game", "RC Car", "Plush Animal"],
    "pet": ["Pet Bed", "Cat Tree", "Dog Harness", "Slow Feeder Bowl"],
    "office": ["Ergonomic Chair", "Desk Organizer", "Gel Pen Set", "Whiteboard"],
    "tools": ["Cordless Drill", "Tool Set", "Tape Measure", "Work Bench Vise"],
    "clothing": ["Running Jacket", "Cotton T-Shirt", "Leather Belt", "Wool Socks"],
    "baby": ["Baby Monitor", "Stroller", "Diaper Bag", "Nursing Pillow"],
    "automotive": ["Dash Camera", "Tire Inflator", "Seat Cover", "Phone Holder"],
    "musical": ["Acoustic Guitar", "Digital Piano", "Audio Interface", "Guitar Stand"],
    "grocery": ["Olive Oil", "Coffee Beans", "Trail Mix", "Herbal Tea"],
    "video game": ["Gaming Headset", "Controller Charger", "Gaming Mouse", "Capture Card"],
    "book": ["Cookbook", "Mystery Novel", "Programming Guide", "Self-Help Journal"],
    "industrial": ["Safety Glasses", "Digital Caliper", "Work Gloves", "Shop Apron"],
}
DEFAULT_NOUNS = ["Multi-Purpose Organizer", "Travel Accessory", "Daily Essentials Kit", "Gift Set"]


def _nouns_for(category_name: str, keyword: str) -> list:
    haystack = f"{category_name} {keyword}".lower()
    for key, nouns in CATEGORY_NOUNS.items():
        if key in haystack:
            return nouns
    return DEFAULT_NOUNS



def _fake_asin(category: str, index: int) -> str:
    digest = hashlib.sha1(f"{category}:{index}".encode()).hexdigest().upper()
    return f"B0{digest[:8]}"


def build_demo_result(config: ScriptConfig) -> CatalogResult:
    """Generate plausible catalog rows for every configured category."""
    result = CatalogResult(engine="demo")
    counter = 0
    for category in config.categories:
        stats = CategoryStats(name=category.name, target=config.products_per_category)
        nouns = _nouns_for(category.name, category.keyword)
        for index in range(1, config.products_per_category + 1):
            counter += 1
            asin = _fake_asin(category.name, index)
            title = (
                f"{ADJECTIVES[counter % len(ADJECTIVES)]} "
                f"{nouns[counter % len(nouns)]} "
                f"{QUALIFIERS[counter % len(QUALIFIERS)]}"
            )
            price = round(9.99 + (counter * 3.17) % 180, 2)
            result.products.append(
                Product(
                    category=category.name,
                    asin=asin,
                    title=title,
                    description=(
                        f"{title} — sample description used to preview the catalog "
                        f"layout. Real runs replace this with the Amazon bullet points "
                        f"and product description text."
                    ),
                    price_text=f"${price:,.2f}",
                    price_value=price,
                    currency=config.currency,
                    image_url=f"https://m.media-amazon.com/images/I/demo{counter:04d}._AC_SL1500_.jpg",
                    product_url=canonical_product_url(asin, config.marketplace),
                    affiliate_url=build_affiliate_url(
                        asin, config.marketplace, config.affiliate_tag
                    ),
                    rating=round(3.4 + (counter % 16) * 0.1, 1),
                    reviews=37 + counter * 13,
                    rank=index,
                )
            )
            stats.collected += 1
        stats.pages_fetched = 3
        result.categories.append(stats)
    result.finished_at = utc_now_iso()
    return result
