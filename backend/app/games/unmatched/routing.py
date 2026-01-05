"""Unmatched-specific routing functions for deck detection and intent analysis."""

import re


def normalize_apostrophes(text: str) -> str:
    """
    Normalize curly apostrophes to straight apostrophes.
    
    Converts ' and ' to ' for consistent regex matching.
    """
    return text.replace("'", "'").replace("'", "'").replace("`", "'")


def is_valid_deck_slug(slug: str) -> bool:
    """
    Validate that a detected slug is a plausible deck/hero name.
    
    Rejects common stopwords, question words, and garbage matches.
    
    Args:
        slug: The normalized slug (lowercase, hyphens for spaces)
        
    Returns:
        True if slug appears to be a valid deck name, False otherwise
    """
    if not slug:
        return False
    
    # Minimum length check (deck names should be at least 3 chars)
    if len(slug) < 3:
        return False
    
    # Must contain at least one alphabetic character
    if not any(c.isalpha() for c in slug):
        return False
    
    # Comprehensive set of garbage/stopword slugs to reject
    garbage_slugs = {
        # Articles and prepositions
        "in", "the", "in-the", "a", "an", "of", "to", "for", "with", "from",
        "across", "by", "on", "at", "into", "onto", "about", "through",
        # Question words
        "which", "what", "how", "many", "who", "when", "where", "why",
        "which-ones", "what-cards", "how-many", "what-is", "what-are",
        # Common verbs (frequently matched before possessives)
        "is", "are", "was", "were", "be", "been", "being",
        "do", "does", "did", "done", "doing",
        "has", "have", "had", "having",
        "can", "could", "will", "would", "shall", "should", "may", "might", "must",
        "get", "gets", "got", "getting",
        "let", "lets", "make", "makes", "made",
        # Card/deck related common words (not deck names)
        "deck", "decks", "card", "cards", "effect", "effects", "ability", "abilities",
        "action", "actions", "attack", "attacks", "defense", "defenses",
        "damage", "discard", "discards", "draw", "draws", "play", "plays",
        "hero", "heroes", "fighter", "fighters", "character", "characters",
        "game", "games", "turn", "turns", "round", "rounds", "phase", "phases",
        # Common pronouns and determiners
        "one", "ones", "each", "every", "all", "any", "some", "time", "times",
        "this", "that", "these", "those", "it", "its",
        "my", "your", "his", "her", "our", "their",
        # Common adjectives that might match
        "special", "basic", "unique", "common", "rare",
        # Numbers
        "one", "two", "three", "four", "five", "first", "second", "third",
        # Other common words
        "list", "tell", "show", "give", "find", "use", "uses", "using",
    }
    
    # Check if entire slug is garbage
    if slug in garbage_slugs:
        return False
    
    # Check if first token of multi-word slug is garbage (e.g., "are-medusa")
    first_token = slug.split("-")[0]
    if first_token in garbage_slugs:
        return False
    
    # Check if last token is garbage (e.g., "medusa-the")
    last_token = slug.split("-")[-1]
    if last_token in garbage_slugs:
        return False
    
    return True


def clean_slug_tokens(name: str) -> str | None:
    """
    Clean a matched name by removing leading/trailing stopwords.
    
    Args:
        name: Raw matched name (may contain leading stopwords)
        
    Returns:
        Cleaned name with stopwords removed, or None if nothing remains
    """
    # Comprehensive stopwords to strip from beginning and end
    strip_words = {
        # Articles and prepositions
        "in", "the", "a", "an", "of", "to", "for", "with", "from",
        "across", "by", "on", "at", "into", "onto", "about",
        # Question words
        "which", "what", "how", "many", "ones", "one", "who", "when", "where", "why",
        # Common verbs
        "is", "are", "was", "were", "be", "been", "being",
        "do", "does", "did", "done", "doing",
        "has", "have", "had", "having",
        "can", "could", "will", "would", "shall", "should", "may", "might", "must",
        "get", "gets", "got", "let", "lets", "make", "makes", "made",
        # Pronouns and determiners
        "this", "that", "these", "those", "it", "its",
        "my", "your", "his", "her", "our", "their",
        # Card/deck related words (often matched before hero names)
        "card", "cards", "deck", "decks", "effect", "effects",
        "ability", "abilities", "action", "actions",
        "attack", "attacks", "defense", "defenses",
        # Other common words
        "all", "any", "some", "each", "every",
        "list", "tell", "show", "give", "find", "use", "uses", "using",
    }
    
    words = name.split()
    
    # Strip leading stopwords
    while words and words[0] in strip_words:
        words.pop(0)
    
    # Strip trailing stopwords
    while words and words[-1] in strip_words:
        words.pop()
    
    if not words:
        return None
    
    return " ".join(words)


def detect_deck_slug(question: str) -> str | None:
    """
    Detect requested deck slug from the question for obvious cases.
    
    Examples: "Medusa's ..." -> "medusa", "Bigfoot" -> "bigfoot", "black widow" -> "black-widow"
    
    Returns:
        Normalized slug (lowercase, spaces replaced with hyphens) or None if not detected
    """
    # Normalize apostrophes first to handle curly apostrophes
    question_normalized = normalize_apostrophes(question)
    question_lower = question_normalized.lower()
    
    # --- PHASE 1: Possessive patterns (highest priority) ---
    # These are the most reliable indicators of deck names
    # Pattern supports up to 4 words: (\w+(?:\s+\w+){0,3}) matches "Medusa", "Black Widow", "Doctor Ellie Sattler", etc.
    possessive_patterns = [
        r"in\s+(\w+(?:\s+\w+){0,3})'s\s+deck",  # "in Medusa's deck"
        r"across\s+(\w+(?:\s+\w+){0,3})'s\s+deck",  # "across Medusa's deck"
        r"(\w+(?:\s+\w+){0,3})'s\s+(?:deck|cards?|effects?|abilities?)",  # "Medusa's deck/cards/effects"
        r"(\w+(?:\s+\w+){0,3})'s",  # Generic possessive: "Medusa's ..."
    ]
    
    for pattern in possessive_patterns:
        match = re.search(pattern, question_lower)
        if match:
            name = match.group(1).strip()
            # Clean stopwords from the matched name
            cleaned = clean_slug_tokens(name)
            if cleaned:
                slug = cleaned.replace(" ", "-")
                if is_valid_deck_slug(slug):
                    return slug
    
    # --- PHASE 2: Deck-of and deck patterns (lower priority) ---
    # Pattern supports up to 4 words for hero names
    deck_patterns = [
        r"deck\s+of\s+(\w+(?:\s+\w+){0,3})",  # "deck of Doctor Ellie Sattler"
        r"in\s+the\s+(\w+(?:\s+\w+){0,3})\s+deck",  # "in the Black Widow deck"
        r"(\w+(?:\s+\w+){0,3})\s+deck(?:\s|,|\.|\?|$)",  # "medusa deck" (with word boundary)
    ]
    
    for pattern in deck_patterns:
        match = re.search(pattern, question_lower)
        if match:
            name = match.group(1).strip()
            # Clean stopwords from the matched name
            cleaned = clean_slug_tokens(name)
            if cleaned:
                slug = cleaned.replace(" ", "-")
                if is_valid_deck_slug(slug):
                    return slug
    
    return None


def is_enumeration_question(question: str) -> bool:
    """
    Detect if question is asking for enumeration/list of items.
    
    Args:
        question: The user's question
        
    Returns:
        True if question asks for enumeration (list/which/what cards/how many), False otherwise
    """
    question_lower = question.lower()
    enumeration_keywords = ["which", "what cards", "list", "how many", "all", "total"]
    return any(keyword in question_lower for keyword in enumeration_keywords)


def has_deck_intent(question: str, use_metadata_enumeration: bool = False) -> bool:
    """
    Detect if question has strong deck/card intent requiring deck-scoped retrieval.
    
    Returns True only if the question contains strong deck/card signals such as:
    - Explicit deck references ("deck", "in <name>'s deck")
    - Card-specific terms ("card", "cards", "attack", "defense", "scheme", "versatile")
    - Combat timing terms ("immediately", "during combat", "after combat")
    - OR if use_metadata_enumeration is True (Unmatched + enumeration + detected deck slug)
    
    A possessive alone like "Shredder's" is NOT enough to trigger deck-scoped retrieval.
    
    Args:
        question: The user's question
        use_metadata_enumeration: Whether metadata enumeration is being used
        
    Returns:
        True if question has strong deck intent, False otherwise
    """
    # If metadata enumeration is active, this is a deck-scoped query
    if use_metadata_enumeration:
        return True
    
    question_lower = question.lower()
    
    # Strong deck/card signals
    deck_signals = [
        "deck",
        "'s deck",  # e.g., "in Medusa's deck"
        "card",
        "cards",
        "attack",
        "defense",
        "scheme",
        "versatile",
        "immediately",
        "during combat",
        "after combat",
    ]
    
    # Check if question contains any strong deck signals
    return any(signal in question_lower for signal in deck_signals)

