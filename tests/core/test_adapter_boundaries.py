"""Tests for adapter boundary verification after refactor."""

from backend.app.games.registry import get_adapter
from backend.app.games.base.adapter import BaseGameAdapter
from backend.app.games.base.types import RetrievalPlan


def test_unknown_game_uses_base_adapter_and_builds_plan():
    """Test that unknown game still uses BaseGameAdapter and can build a plan."""
    # Test with an unknown game_id
    adapter = get_adapter("unknown-game-xyz")
    
    # Should return BaseGameAdapter instance
    assert isinstance(adapter, BaseGameAdapter)
    assert adapter.__class__.__name__ == "BaseGameAdapter"
    
    # Should be able to route without crashing
    routing = adapter.route("What is this game about?")
    assert routing is not None
    assert routing.deck_slug is None
    assert routing.deck_intent is False
    assert routing.is_enumeration is True  # "what" triggers enumeration
    
    # Should be able to build retrieval plan without crashing
    plan = adapter.build_retrieval_plan(
        question="What is this game about?",
        top_k=5,
        routing=routing,
        game="unknown-game-xyz",
    )
    assert plan is not None
    assert isinstance(plan, RetrievalPlan)
    assert len(plan.queries) > 0
    assert plan.queries[0].game == "unknown-game-xyz"
    assert plan.queries[0].use_embedding is True
    assert plan.ordering_preference == "none"


def test_prompt_rendering_driven_by_adapter_no_game_branching():
    """Test that prompt rendering is driven by adapter selection and renderer has no game branching."""
    from backend.app.prompts.renderer import render_system_prompt
    from backend.app.storage.vector_store import RetrievedChunk
    from backend.app.schemas import Citation
    
    # Create minimal test data
    chunks = [
        RetrievedChunk(
            text="Test chunk",
            chunk_id="chunk_123",
            metadata={"source_type": "pdf", "source_name": "test.pdf", "page": 1}
        )
    ]
    citations = [
        Citation(source="test.pdf", page=1, chunk_id="chunk_123", game="unmatched")
    ]
    
    # Test with unmatched game - should use UnmatchedAdapter's template
    unmatched_adapter = get_adapter("unmatched")
    template_path_unmatched = unmatched_adapter.get_prompt_template("unmatched")
    assert template_path_unmatched == "unmatched/full_prompt.j2"
    
    # Render with unmatched - should use adapter's template
    rendered_unmatched = render_system_prompt("unmatched", chunks, citations)
    assert rendered_unmatched is not None
    assert len(rendered_unmatched) > 0
    
    # Test with unknown game - should use BaseGameAdapter's template
    unknown_adapter = get_adapter("unknown-game-xyz")
    template_path_unknown = unknown_adapter.get_prompt_template("unknown-game-xyz")
    assert template_path_unknown == "base/full_prompt.j2"
    
    # Render with unknown game - should use base template
    rendered_unknown = render_system_prompt("unknown-game-xyz", chunks, citations)
    assert rendered_unknown is not None
    assert len(rendered_unknown) > 0
    
    # Both should render successfully (templates exist and are valid)
    # The key point is that renderer uses adapter.get_prompt_template(), not hardcoded game checks
    
    # Verify renderer.py has no hardcoded "unmatched" branching
    # (This is a static check - we verify by reading the file)
    import inspect
    from backend.app.prompts import renderer
    renderer_source = inspect.getsource(renderer)
    # Check that render_system_prompt doesn't have game-specific branching
    # It should only call adapter.get_prompt_template(), not check game == "unmatched"
    assert 'game == "unmatched"' not in renderer_source
    assert 'if game == "unmatched"' not in renderer_source
    assert 'elif game == "unmatched"' not in renderer_source
    # Should use adapter pattern instead
    assert "get_adapter" in renderer_source
    assert "get_prompt_template" in renderer_source

