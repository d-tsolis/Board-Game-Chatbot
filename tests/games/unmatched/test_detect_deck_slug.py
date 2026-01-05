"""Unit tests for detect_deck_slug function."""

import pytest

from backend.app.games.unmatched.routing import detect_deck_slug


# Garbage slugs that should NEVER be returned
FORBIDDEN_SLUGS = {
    "in", "the", "in-the", "a", "an", "of", "to", "for", "with", "from",
    "across", "which", "what", "how", "many", "ones", "one",
    "deck", "decks", "card", "cards", "effect", "effects",
    "ability", "abilities", "action", "actions",
}


@pytest.mark.parametrize("input_text,expected", [
    # === Original test cases ===
    ("In Medusa's deck, which cards discard?", "medusa"),
    ("In Medusa's deck, which cards discard?", "medusa"),  # Curly apostrophe (') handled
    ("Medusa's cards", "medusa"),
    ("deck of Black Widow", "black-widow"),
    ("in the Black Widow deck", "black-widow"),
    ("across Medusa's deck", "medusa"),
    ("Black Widow deck", "black-widow"),
    ("In the medusa deck", "medusa"),
    ("Medusa's", "medusa"),
    ("Black Widow's", "black-widow"),
    ("in medusa's", "medusa"),
    ("across black widow's", "black-widow"),
    ("the medusa's", "medusa"),
    
    # === NEW: Complex questions that previously returned garbage ===
    # The main bug case - should return "medusa", NOT "in-the"
    ("Which ones of Medusa's card effects can discard cards? And how many time is each of these cards in the deck?", "medusa"),
    # Same with curly apostrophe
    ("Which ones of Medusa's card effects can discard cards?", "medusa"),
    # More complex questions
    ("What are Medusa's special abilities?", "medusa"),
    ("How many cards does Black Widow's deck have?", "black-widow"),
    ("List all of Bigfoot's attack cards", "bigfoot"),
    ("In Sinbad's deck, what cards deal damage?", "sinbad"),
    
    # === Edge cases with deck at end of sentence ===
    ("How many cards are in the deck?", None),  # No deck name - should return None
    ("What cards can discard from the deck?", None),  # No deck name
    ("Tell me about cards in the deck", None),  # No deck name
    
    # === Multi-word hero names ===
    ("deck of Doctor Ellie Sattler", "doctor-ellie-sattler"),
    ("What are Invisible Man's cards?", "invisible-man"),
    ("in the Bruce Lee deck", "bruce-lee"),
    ("King Arthur's abilities", "king-arthur"),
    
    # === Should NOT match garbage ===
    ("Which cards have special effects?", None),  # No deck name mentioned
    ("How many actions can I take?", None),  # No deck name
    ("What is the deck limit?", None),  # "the deck" is not a name
    
    # === Possessive with context words ===
    ("Medusa's card effects", "medusa"),
    ("Medusa's abilities and effects", "medusa"),
    ("Alice's deck strategies", "alice"),
    ("Robin Hood's attack cards", "robin-hood"),
])
def test_detect_deck_slug(input_text, expected):
    """Test detect_deck_slug with various input cases."""
    result = detect_deck_slug(input_text)
    assert result == expected, f"Input: {input_text!r}, Expected: {expected!r}, Got: {result!r}"
    
    # Extra check: ensure we never return a forbidden garbage slug
    assert result not in FORBIDDEN_SLUGS, f"Returned forbidden garbage slug: {result!r} for input: {input_text!r}"

