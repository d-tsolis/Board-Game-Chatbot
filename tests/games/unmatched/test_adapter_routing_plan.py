"""Tests for Unmatched adapter routing and retrieval plan building."""

from backend.app.games.registry import get_adapter
from backend.app.games.base.types import RetrievalPlan
from backend.app.utils import normalize_game_id


def test_medusa_deck_enumeration_produces_metadata_plan():
    """Test that adapter.route + build_retrieval_plan for Medusa enumeration produces correct plan."""
    question = "Which cards in Medusa's deck discard cards?"
    game = "unmatched"
    normalized_game = normalize_game_id(game)
    
    # Get adapter
    adapter = get_adapter(normalized_game)
    
    # Route the question
    routing = adapter.route(question)
    
    # Verify routing decision
    assert routing.deck_slug == "medusa"
    assert routing.is_enumeration is True
    assert routing.deck_intent is True  # Should be True because deck_slug + enumeration triggers metadata enumeration
    
    # Build retrieval plan
    plan = adapter.build_retrieval_plan(
        question=question,
        top_k=40,
        routing=routing,
        game=normalized_game,
    )
    
    # Verify plan is consistent with enumeration/deck-scope behavior
    assert isinstance(plan, RetrievalPlan)
    
    # For deck enumeration, should use metadata enumeration plan
    assert len(plan.queries) == 1
    query = plan.queries[0]
    
    # Should be metadata-only query (no embedding)
    assert query.use_embedding is False
    assert query.where == {"source_type": "umdb"}
    assert query.n_results == 1000  # Large enough to get all cards
    assert query.game == normalized_game
    
    # Should have post_filter for entity_type and deck_slug
    assert plan.post_filter is not None
    assert plan.post_filter.get("entity_type") == "card"
    assert plan.post_filter.get("deck_slugs") == "medusa"
    
    # Should have deck_slug set
    assert plan.deck_slug == "medusa"
    
    # Ordering preference should be "none" for metadata enumeration (filtered in post-processing)
    assert plan.ordering_preference == "none"

