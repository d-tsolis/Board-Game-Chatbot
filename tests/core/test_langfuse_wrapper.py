"""Tests for Langfuse observability wrapper."""

import os
import pytest
from unittest.mock import patch


class TestLangfuseNoOpMode:
    """Test Langfuse wrapper behavior when credentials are missing."""
    
    @patch.dict(os.environ, {}, clear=True)
    def test_is_enabled_returns_false_when_keys_missing(self):
        """Test that is_enabled() returns False when credentials are missing."""
        # Reload module to pick up missing env vars
        import importlib
        import backend.app.observability.langfuse_client as langfuse_module
        importlib.reload(langfuse_module)
        
        # Should return False when keys are missing
        assert langfuse_module.is_enabled() is False
    
    @patch.dict(os.environ, {}, clear=True)
    def test_start_trace_no_op_when_disabled(self):
        """Test that start_trace is a no-op when Langfuse is disabled."""
        # Reload module to pick up missing env vars
        import importlib
        import backend.app.observability.langfuse_client as langfuse_module
        importlib.reload(langfuse_module)
        
        # Should not raise any exceptions
        with langfuse_module.start_trace("test_trace", metadata={"key": "value"}) as trace:
            # Should be able to call methods without exceptions
            trace.update(metadata={"another": "value"})
            trace.end()
        # Should complete without errors
    
    @patch.dict(os.environ, {}, clear=True)
    def test_span_no_op_when_disabled(self):
        """Test that span is a no-op when Langfuse is disabled."""
        # Reload module to pick up missing env vars
        import importlib
        import backend.app.observability.langfuse_client as langfuse_module
        importlib.reload(langfuse_module)
        
        # Should not raise any exceptions
        with langfuse_module.span("test_span", metadata={"key": "value"}) as span_obj:
            span_obj.update(metadata={"another": "value"})
            span_obj.end()
        # Should complete without errors
    
    @patch.dict(os.environ, {}, clear=True)
    def test_nested_trace_and_span_no_op(self):
        """Test that nested trace and span work as no-ops."""
        # Reload module to pick up missing env vars
        import importlib
        import backend.app.observability.langfuse_client as langfuse_module
        importlib.reload(langfuse_module)
        
        # Should not raise any exceptions
        with langfuse_module.start_trace("parent") as trace:
            with langfuse_module.span("child", trace=trace) as span_obj:
                span_obj.update(metadata={"test": "data"})
                trace.update(metadata={"parent": "data"})
        # Should complete without errors


class TestLangfuseHelperFunctions:
    """Test helper functions work independently of Langfuse state."""
    
    def test_truncate_ids(self):
        """Test truncate_ids helper function."""
        from backend.app.observability.langfuse_client import truncate_ids
        
        ids = [f"id_{i}" for i in range(100)]
        truncated = truncate_ids(ids, max_length=50)
        assert len(truncated) == 50
        assert truncated == ids[:50]
        
        # Test empty list
        assert truncate_ids([]) == []
    
    def test_preview_text_disabled(self):
        """Test preview_text returns None when LOG_CONTENT is false."""
        from backend.app.observability.langfuse_client import preview_text
        
        # Should return None when LOG_CONTENT is not set or false
        with patch.dict(os.environ, {}, clear=True):
            assert preview_text("some text") is None
        
        with patch.dict(os.environ, {"LANGFUSE_LOG_CONTENT": "false"}):
            assert preview_text("some text") is None
    
    def test_safe_metadata_filters_secrets(self):
        """Test safe_metadata filters out sensitive keys."""
        from backend.app.observability.langfuse_client import safe_metadata
        
        metadata = {"api_key": "secret", "game": "unmatched", "password": "hidden", "token": "xyz"}
        safe = safe_metadata(metadata)
        assert "api_key" not in safe
        assert "password" not in safe
        assert "token" not in safe
        assert safe["game"] == "unmatched"


class TestLangfuseNoNetworkCalls:
    """Test that no network calls are made in no-op mode."""
    
    @patch.dict(os.environ, {}, clear=True)
    @patch('backend.app.observability.langfuse_client.Langfuse')
    def test_no_langfuse_initialization_when_keys_missing(self, mock_langfuse_class):
        """Test that Langfuse client is not initialized when keys are missing."""
        # Reload module to pick up missing env vars
        import importlib
        import backend.app.observability.langfuse_client as langfuse_module
        importlib.reload(langfuse_module)
        
        # Langfuse class should not have been instantiated
        mock_langfuse_class.assert_not_called()
        
        # Verify is_enabled returns False
        assert langfuse_module.is_enabled() is False
    
    @patch.dict(os.environ, {}, clear=True)
    def test_no_exceptions_in_no_op_mode(self):
        """Test that no exceptions are raised in no-op mode."""
        # Reload module to pick up missing env vars
        import importlib
        import backend.app.observability.langfuse_client as langfuse_module
        importlib.reload(langfuse_module)
        
        # All operations should complete without exceptions
        try:
            with langfuse_module.start_trace("test") as trace:
                trace.update(metadata={"key": "value"})
                with langfuse_module.span("nested", trace=trace) as span_obj:
                    span_obj.update(input={"query": "test"})
                    span_obj.end()
                trace.end()
        except Exception as e:
            pytest.fail(f"No-op mode raised an exception: {e}")

