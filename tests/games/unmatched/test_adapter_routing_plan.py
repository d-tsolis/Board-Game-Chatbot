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
    # Database filters by source_type, entity_type, and deck_slug
    assert query.where == {"source_type": "umdb", "entity_type": "card", "deck_slug": "medusa"}
    assert query.n_results == 1000  # Large enough to get all cards
    assert query.game == normalized_game
    
    # No post_filter needed since filtering happens in database query
    assert plan.post_filter is None
    
    # Should have deck_slug set
    assert plan.deck_slug == "medusa"
    
    # Ordering preference should be "none" for metadata enumeration (already filtered in database)
    assert plan.ordering_preference == "none"

