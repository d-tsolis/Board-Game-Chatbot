"""Unmatched Database (UMDB) API ingestion with offline cache support."""

import json
import logging
from pathlib import Path

import requests

logger = logging.getLogger(__name__)

# API endpoints
CARDS_ENDPOINT = "https://unmatched.cards/api/db/cards"
SETS_ENDPOINT = "https://unmatched.cards/api/db/sets"

# Deterministic cache filenames
CACHE_CARDS_FILE = "unmatched_cards_api_db_cards.json"
CACHE_SETS_FILE = "unmatched_cards_api_db_sets.json"


def fetch_umdb_json(cache_dir: Path, refresh: bool = False) -> dict:
    """
    Fetch UMDB data from API or load from cache.
    
    Args:
        cache_dir: Directory to store/load cached JSON files
        refresh: If True, fetch from API even if cache exists. If False, load from cache if available.
        
    Returns:
        Dictionary with keys 'cards' and 'sets', each containing parsed JSON data.
        
    Raises:
        requests.RequestException: If API request fails
        FileNotFoundError: If refresh=False and cache files don't exist
        json.JSONDecodeError: If cached files contain invalid JSON
    """
    cache_dir.mkdir(parents=True, exist_ok=True)
    
    cards_path = cache_dir / CACHE_CARDS_FILE
    sets_path = cache_dir / CACHE_SETS_FILE
    
    result = {}
    
    # Fetch or load cards
    if refresh or not cards_path.exists():
        logger.info(f"Fetching cards from {CARDS_ENDPOINT}")
        response = requests.get(CARDS_ENDPOINT, timeout=30)
        response.raise_for_status()
        cards_data = response.json()
        
        with open(cards_path, "w", encoding="utf-8") as f:
            json.dump(cards_data, f, indent=2, ensure_ascii=False)
        logger.info(f"Cached cards to {cards_path}")
        result["cards"] = cards_data
    else:
        logger.info(f"Loading cards from cache: {cards_path}")
        with open(cards_path, "r", encoding="utf-8") as f:
            result["cards"] = json.load(f)
    
    # Fetch or load sets
    if refresh or not sets_path.exists():
        logger.info(f"Fetching sets from {SETS_ENDPOINT}")
        response = requests.get(SETS_ENDPOINT, timeout=30)
        response.raise_for_status()
        sets_data = response.json()
        
        with open(sets_path, "w", encoding="utf-8") as f:
            json.dump(sets_data, f, indent=2, ensure_ascii=False)
        logger.info(f"Cached sets to {sets_path}")
        result["sets"] = sets_data
    else:
        logger.info(f"Loading sets from cache: {sets_path}")
        with open(sets_path, "r", encoding="utf-8") as f:
            result["sets"] = json.load(f)
    
    return result


def _extract_card_list(payload) -> list:
    """Extract card list from payload (list or dict wrapper)."""
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict) and isinstance(payload.get("cards"), list):
        return payload["cards"]
    return []


def _extract_set_list(payload) -> list:
    """Extract set list from payload (list or dict wrapper)."""
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict) and isinstance(payload.get("sets"), list):
        return payload["sets"]
    return []


def _extract_text_fields(card: dict) -> str:
    """Extract and combine text fields from a card dict."""
    sections = []
    
    # Define field mappings: (key, prefix)
    field_mappings = [
        ("basicText", "Effect:"),
        ("immediateText", "Immediately:"),
        ("duringText", "During Combat:"),
        ("afterText", "After Combat:"),
    ]
    
    for key, prefix in field_mappings:
        value = card.get(key)
        if value and isinstance(value, str) and value.strip():
            # Preserve newlines in the text
            text_content = value.strip()
            sections.append(f"{prefix} {text_content}")
    
    # Join sections with blank lines between them
    return "\n\n".join(sections)


def _format_card_page(card: dict) -> dict:
    """Format a card dict into a page dict."""
    slug = card.get("slug")
    if not slug:
        return None
    
    title = card.get("title") or card.get("name") or slug
    
    lines = [f"[UMDB_CARD id=umdb:card:{slug} slug={slug}]"]
    lines.append(f"Title: {title}")
    
    # Type, Value, Boost (if present)
    type_val = card.get("type")
    value_val = card.get("value")
    boost_val = card.get("boost")
    
    info_parts = []
    if type_val:
        info_parts.append(f"Type: {type_val}")
    if value_val is not None:
        info_parts.append(f"Value: {value_val}")
    if boost_val is not None:
        info_parts.append(f"Boost: {boost_val}")
    
    if info_parts:
        lines.append(" ".join(info_parts))
    
    # Deck/Hero fields from card["decks"]
    decks = card.get("decks")
    if decks and isinstance(decks, list) and len(decks) > 0:
        for deck in decks:
            if not isinstance(deck, dict):
                continue
            
            deck_name = deck.get("name")
            deck_slug = deck.get("slug")
            playable_by = deck.get("characterName")
            qty = deck.get("quantity")
            
            # Build parts of the deck entry line
            parts = []
            
            # Deck/Hero part: name with optional slug in parentheses
            deck_hero_part = None
            if deck_name and isinstance(deck_name, str) and deck_name.strip():
                deck_hero_part = deck_name.strip()
                if deck_slug and isinstance(deck_slug, str) and deck_slug.strip():
                    deck_hero_part += f" (slug={deck_slug.strip()})"
                parts.append(f"Deck/Hero: {deck_hero_part}")
            
            # Playable by part
            if playable_by and isinstance(playable_by, str) and playable_by.strip():
                parts.append(f"Playable by: {playable_by.strip()}")
            
            # Quantity part (convert to int if present)
            if qty is not None:
                try:
                    qty_int = int(qty)
                    parts.append(f"Quantity in deck: {qty_int}")
                except (ValueError, TypeError):
                    # If conversion fails, skip quantity
                    pass
            
            # Add the line if we have at least one part
            if parts:
                lines.append(" | ".join(parts))
    
    # Text fields
    text_content = _extract_text_fields(card)
    if text_content:
        lines.append("Text:")
        lines.append(text_content)
    
    # Tags
    tags = card.get("tags")
    if tags:
        if isinstance(tags, list):
            tags_str = ", ".join(str(t) for t in tags if t)
        else:
            tags_str = str(tags)
        if tags_str:
            lines.append(f"Tags: {tags_str}")
    
    text = "\n".join(lines)
    
    return {
        "source_name": "UMDB /api/db/cards (cached)",
        "page_number": 0,
        "text": text,
    }


def _format_set_page(set_obj: dict) -> dict:
    """Format a set dict into a page dict."""
    slug = set_obj.get("slug")
    if not slug:
        return None
    
    title = set_obj.get("title") or set_obj.get("name") or slug
    
    lines = [f"[UMDB_SET id=umdb:set:{slug} slug={slug}]"]
    lines.append(f"Set: {title}")
    
    # Release date
    release_date = set_obj.get("releaseDate")
    if release_date:
        lines.append(f"Release: {release_date}")
    
    # Heroes/Decks (combined on one line)
    heroes = set_obj.get("heroes")
    decks = set_obj.get("decks")
    
    hero_deck_names = []
    if heroes:
        if isinstance(heroes, list):
            hero_names = [str(h.get("name") or h) if isinstance(h, dict) else str(h) for h in heroes]
            hero_deck_names.extend(hero_names)
        else:
            hero_deck_names.append(str(heroes))
    
    if decks:
        if isinstance(decks, list):
            deck_names = [str(d.get("name") or d) if isinstance(d, dict) else str(d) for d in decks]
            hero_deck_names.extend(deck_names)
        else:
            hero_deck_names.append(str(decks))
    
    if hero_deck_names:
        lines.append(f"Heroes/Decks: {', '.join(hero_deck_names)}")
    
    # Boards
    boards = set_obj.get("boards")
    if boards:
        if isinstance(boards, list):
            board_names = [str(b.get("name") or b) if isinstance(b, dict) else str(b) for b in boards]
            board_str = ", ".join(board_names)
        else:
            board_str = str(boards)
        if board_str:
            lines.append(f"Boards: {board_str}")
    
    text = "\n".join(lines)
    
    return {
        "source_name": "UMDB /api/db/sets (cached)",
        "page_number": 0,
        "text": text,
    }


def load_umdb_pages(cache_dir: Path, refresh: bool = False) -> list[dict]:
    """
    Load UMDB data and convert to page dict format matching PDF loader shape.
    
    Args:
        cache_dir: Directory to store/load cached JSON files
        refresh: If True, fetch from API even if cache exists
        
    Returns:
        List of dicts with keys: source_name, page_number, text
    """
    data = fetch_umdb_json(cache_dir, refresh=refresh)
    pages = []
    
    # Process cards
    cards_payload = data.get("cards", [])
    cards_list = _extract_card_list(cards_payload)
    
    # Sort cards by slug for deterministic output
    sorted_cards = sorted(cards_list, key=lambda c: c.get("slug", ""))
    
    for card in sorted_cards:
        page = _format_card_page(card)
        if page:
            pages.append(page)
    
    # Process sets
    sets_payload = data.get("sets", [])
    sets_list = _extract_set_list(sets_payload)
    
    # Sort sets by slug for deterministic output
    sorted_sets = sorted(sets_list, key=lambda s: s.get("slug", ""))
    
    for set_obj in sorted_sets:
        page = _format_set_page(set_obj)
        if page:
            pages.append(page)
    
    return pages


if __name__ == "__main__":
    import argparse
    import sys
    
    parser = argparse.ArgumentParser(description="Smoke test for UMDB API ingestion")
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Force refresh from API instead of using cache",
    )
    args = parser.parse_args()
    
    # Construct cache directory path (repo-relative: data/raw/unmatched/umdb/)
    # Note: path calculation updated for new location (ingestion/games/unmatched/)
    _project_root = Path(__file__).parent.parent.parent.parent.resolve()
    cache_dir = _project_root / "data" / "raw" / "unmatched" / "umdb"
    
    try:
        pages = load_umdb_pages(cache_dir, refresh=args.refresh)
        
        # Count pages by source
        card_pages = [p for p in pages if p["source_name"] == "UMDB /api/db/cards (cached)"]
        set_pages = [p for p in pages if p["source_name"] == "UMDB /api/db/sets (cached)"]
        
        print(f"Total UMDB pages: {len(pages)}")
        print(f"Card pages: {len(card_pages)}")
        print(f"Set pages: {len(set_pages)}")
        
        # Print first 20 lines of a card page that includes Hero/Deck
        if card_pages:
            # Try to find a card with Hero/Deck line, otherwise use first card
            preview_card = None
            for card_page in card_pages:
                if "Hero/Deck:" in card_page["text"]:
                    preview_card = card_page
                    break
            if not preview_card:
                preview_card = card_pages[0]
            
            preview_text = preview_card["text"]
            text_lines = preview_text.split("\n")
            preview_lines = text_lines[:20]
            print(f"\nCard page preview (first 20 lines):")
            print("\n".join(preview_lines))
        
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

