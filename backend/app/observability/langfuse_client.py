"""Langfuse wrapper for observability and tracing.

Provides a safe, no-op wrapper around Langfuse that:
- Operates as no-op when LANGFUSE_PUBLIC_KEY/SECRET_KEY are missing
- Provides context managers for traces and spans
- Includes safe helpers for truncating IDs and previewing text
- Avoids logging secrets or full chunk content by default
- Fails open: all operations wrapped in try/except to prevent failures from affecting requests
"""

import logging
import os
from contextlib import contextmanager
from datetime import datetime
from typing import Any, List, Optional
from uuid import UUID

try:
    from langfuse import Langfuse
    _LANGFUSE_AVAILABLE = True
except ImportError:
    Langfuse = None
    _LANGFUSE_AVAILABLE = False

try:
    import langfuse
    _LANGFUSE_MODULE = langfuse
    _LANGFUSE_VERSION = getattr(langfuse, "__version__", "unknown")
except (ImportError, AttributeError):
    _LANGFUSE_MODULE = None
    _LANGFUSE_VERSION = "unknown"

try:
    from pydantic import BaseModel
except ImportError:
    BaseModel = None

logger = logging.getLogger(__name__)


def safe_json(x: Any) -> Any:
    """Recursively convert values to JSON-serializable formats.
    
    Handles:
    - UUID -> str
    - set/tuple -> list
    - datetime -> ISO format string
    - BaseModel/dict-like -> dict
    - Otherwise -> str(x) fallback
    
    Args:
        x: Value to convert
        
    Returns:
        JSON-serializable value
    """
    if x is None:
        return None
    
    # Handle UUID
    if isinstance(x, UUID):
        return str(x)
    
    # Handle datetime
    if isinstance(x, datetime):
        return x.isoformat()
    
    # Handle set/tuple -> list
    if isinstance(x, (set, tuple)):
        return [safe_json(item) for item in x]
    
    # Handle BaseModel
    if BaseModel is not None and isinstance(x, BaseModel):
        try:
            return safe_json(x.model_dump() if hasattr(x, 'model_dump') else x.dict())
        except Exception:
            return str(x)
    
    # Handle dict-like objects
    if isinstance(x, dict):
        return {str(k): safe_json(v) for k, v in x.items()}
    
    # Handle list
    if isinstance(x, list):
        return [safe_json(item) for item in x]
    
    # Handle primitive types (str, int, float, bool)
    if isinstance(x, (str, int, float, bool)):
        return x
    
    # Fallback: convert to string
    try:
        return str(x)
    except Exception:
        return None


class TraceCtx:
    """Trace context that holds root span and can create child spans (SDK v3)."""
    
    def __init__(self):
        pass
    
    def update(self, **kwargs):
        """Update trace with sanitized metadata."""
        if not _langfuse_enabled or _langfuse_client is None:
            return
        if not hasattr(_langfuse_client, 'update_current_trace'):
            return
        try:
            sanitized_kwargs = {k: safe_json(v) for k, v in kwargs.items()}
            _langfuse_client.update_current_trace(**sanitized_kwargs)
        except Exception:
            # Silently skip if no active trace
            pass
    
    def end(self, **kwargs):
        """End trace with sanitized parameters."""
        if not _langfuse_enabled or _langfuse_client is None:
            return
        if not hasattr(_langfuse_client, 'update_current_trace'):
            return
        try:
            sanitized_kwargs = {k: safe_json(v) for k, v in kwargs.items()}
            _langfuse_client.update_current_trace(**sanitized_kwargs)
        except Exception:
            # Silently skip if no active trace
            pass
    
    def set_span_metadata(self, metadata: dict):
        """Set metadata on the current span.
        
        This should be called while inside a `with trace_ctx.span(...)` block.
        Safely no-ops if no active span.
        
        Args:
            metadata: Dictionary of metadata to set on the current span
        """
        if not _langfuse_enabled or _langfuse_client is None:
            return
        if not hasattr(_langfuse_client, 'update_current_span'):
            return
        try:
            sanitized_metadata = safe_json(metadata)
            _langfuse_client.update_current_span(metadata=sanitized_metadata)
        except Exception:
            # Silently skip if no active span
            pass
    
    def set_span_output(self, output: Any):
        """Set output on the current span.
        
        This should be called while inside a `with trace_ctx.span(...)` block.
        Safely no-ops if no active span.
        
        Args:
            output: Output object to set on the current span
        """
        if not _langfuse_enabled or _langfuse_client is None:
            return
        if not hasattr(_langfuse_client, 'update_current_span'):
            return
        try:
            sanitized_output = safe_json(output)
            _langfuse_client.update_current_span(output=sanitized_output)
        except Exception:
            # Silently skip if no active span
            pass
    
    def set_trace_metadata(self, metadata: dict):
        """Set metadata on the current trace.
        
        Can be called at any time while the trace is active.
        Safely no-ops if no active trace.
        
        Args:
            metadata: Dictionary of metadata to set on the current trace
        """
        if not _langfuse_enabled or _langfuse_client is None:
            return
        if not hasattr(_langfuse_client, 'update_current_trace'):
            return
        try:
            sanitized_metadata = safe_json(metadata)
            _langfuse_client.update_current_trace(metadata=sanitized_metadata)
        except Exception:
            # Silently skip if no active trace
            pass
    
    def add_span_metadata(self, metadata: dict):
        """Add metadata to the current span while inside a span context.
        
        Deprecated: Use set_span_metadata() instead.
        This should be called while still inside a `with trace_ctx.span(...)` block
        to add metadata that is only known after the work has been done.
        
        Args:
            metadata: Dictionary of metadata to add to the current span
        """
        self.set_span_metadata(metadata)
    
    @contextmanager
    def span(self, name: str, metadata: Optional[dict] = None, input: Optional[Any] = None, output: Optional[Any] = None, **kwargs):
        """Create a nested span under this trace context.
        
        Args:
            name: Name of the span
            metadata: Optional span metadata dictionary (set at span creation)
            input: Optional span input (set at span creation)
            output: Optional span output (set at span creation)
            **kwargs: Additional span parameters
        
        Yields:
            TraceCtx instance (self) for calling helper methods like set_span_metadata()
        """
        if not _langfuse_enabled:
            yield self
            return
        
        # Use SDK v3 API - start_as_current_span automatically nests under current span
        # Use it as a context manager to properly manage span lifecycle
        try:
            span_ctx = _langfuse_client.start_as_current_span(name=name)
        except Exception:
            # If we can't start the span, yield self as no-op
            yield self
            return
        
        with span_ctx:
            # Set initial metadata, input, output if provided
            if metadata is not None or input is not None or output is not None or kwargs:
                try:
                    update_kwargs = {}
                    if metadata is not None:
                        update_kwargs["metadata"] = safe_json(metadata)
                    if input is not None:
                        update_kwargs["input"] = safe_json(input)
                    if output is not None:
                        update_kwargs["output"] = safe_json(output)
                    if kwargs:
                        sanitized_kwargs = {k: safe_json(v) for k, v in kwargs.items()}
                        update_kwargs.update(sanitized_kwargs)
                    
                    if update_kwargs and hasattr(_langfuse_client, 'update_current_span'):
                        try:
                            _langfuse_client.update_current_span(**update_kwargs)
                        except Exception:
                            # Silently skip if no active span
                            pass
                except Exception:
                    # Silently skip if update fails
                    pass
            
            # Yield self so helper methods can be called
            yield self


class SafeSpanWrapper:
    """Wrapper around Langfuse span that sanitizes inputs and fails open."""
    
    def __init__(self, span_obj: Any):
        self._span = span_obj
    
    def update(self, **kwargs):
        """Update span with sanitized metadata."""
        try:
            sanitized_kwargs = {k: safe_json(v) for k, v in kwargs.items()}
            self._span.update(**sanitized_kwargs)
        except Exception as e:
            logger.warning(f"Failed to update Langfuse span: {e}")
    
    def end(self, **kwargs):
        """End span with sanitized parameters."""
        try:
            sanitized_kwargs = {k: safe_json(v) for k, v in kwargs.items()}
            self._span.end(**sanitized_kwargs)
        except Exception as e:
            logger.warning(f"Failed to end Langfuse span: {e}")


class NoOpLangfuse:
    """No-op Langfuse client when credentials are missing or errors occur."""

    class NoOpTrace:
        """No-op trace object."""

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def update(self, **kwargs):
            pass

        def end(self, **kwargs):
            pass

    class NoOpSpan:
        """No-op span object."""

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def update(self, **kwargs):
            pass

        def end(self, **kwargs):
            pass


# Initialize Langfuse client or no-op (fail-open)
_langfuse_client: Optional[Any] = None
_langfuse_enabled: bool = False

# Configure Langfuse debug logging if enabled
if os.getenv("LANGFUSE_DEBUG", "false").lower() == "true":
    langfuse_logger = logging.getLogger("langfuse")
    langfuse_logger.setLevel(logging.DEBUG)

if _LANGFUSE_AVAILABLE:
    public_key = os.getenv("LANGFUSE_PUBLIC_KEY")
    secret_key = os.getenv("LANGFUSE_SECRET_KEY")
    
    # Read host: prefer LANGFUSE_HOST, fallback to LANGFUSE_BASE_URL
    langfuse_host = os.getenv("LANGFUSE_HOST") or os.getenv("LANGFUSE_BASE_URL")
    
    # Determine if keys are present (for logging, don't print keys)
    has_public_key = public_key is not None and public_key != ""
    has_secret_key = secret_key is not None and secret_key != ""
    
    if public_key and secret_key:
        try:
            # Build client init kwargs
            client_kwargs = {
                "public_key": public_key,
                "secret_key": secret_key,
            }
            if langfuse_host:
                client_kwargs["host"] = langfuse_host
            
            # Instantiate Langfuse client
            _langfuse_client = Langfuse(**client_kwargs)
            
            # Check if SDK v3 API is available on the client instance
            v3_methods = ["start_as_current_span", "start_span", "update_current_trace"]
            available_methods = [m for m in v3_methods if hasattr(_langfuse_client, m)]
            has_v3 = all(hasattr(_langfuse_client, m) for m in v3_methods)
            
            # Log which methods are available (only names, not secrets)
            logger.info(
                f"Langfuse client initialized (version: {_LANGFUSE_VERSION}). "
                f"Host: {langfuse_host or 'default'}. "
                f"Public key: {'present' if has_public_key else 'missing'}, "
                f"Secret key: {'present' if has_secret_key else 'missing'}. "
                f"Available v3 methods: {available_methods if available_methods else 'none'}."
            )
            
            if has_v3:
                _langfuse_enabled = True
                logger.info(
                    f"Langfuse enabled: SDK v3 API detected. "
                    f"All required methods available: {v3_methods}."
                )
            else:
                logger.warning(
                    f"Langfuse SDK initialized but SDK v3 API not fully detected. "
                    f"Missing methods: {[m for m in v3_methods if m not in available_methods]}. "
                    f"Operating in no-op mode."
                )
                _langfuse_client = NoOpLangfuse()
                _langfuse_enabled = False
        except Exception as e:
            logger.warning(f"Failed to initialize Langfuse client: {e}. Operating in no-op mode.")
            _langfuse_client = NoOpLangfuse()
            _langfuse_enabled = False
    else:
        _langfuse_client = NoOpLangfuse()
        _langfuse_enabled = False
        logger.info(
            f"Langfuse disabled. "
            f"Host: {langfuse_host or 'default'}. "
            f"Public key: {'present' if has_public_key else 'missing'}, "
            f"Secret key: {'present' if has_secret_key else 'missing'}."
        )
else:
    _langfuse_client = NoOpLangfuse()
    _langfuse_enabled = False
    # Read host and keys for logging even when SDK is not available
    langfuse_host = os.getenv("LANGFUSE_HOST") or os.getenv("LANGFUSE_BASE_URL")
    public_key = os.getenv("LANGFUSE_PUBLIC_KEY")
    secret_key = os.getenv("LANGFUSE_SECRET_KEY")
    has_public_key = public_key is not None and public_key != ""
    has_secret_key = secret_key is not None and secret_key != ""
    logger.info(
        f"Langfuse disabled: SDK not available. "
        f"Host: {langfuse_host or 'default'}. "
        f"Public key: {'present' if has_public_key else 'missing'}, "
        f"Secret key: {'present' if has_secret_key else 'missing'}."
    )


def is_enabled() -> bool:
    """Check if Langfuse is enabled (credentials configured).
    
    Returns:
        True if Langfuse is enabled, False if operating in no-op mode
    """
    return _langfuse_enabled


@contextmanager
def start_trace(name: str, metadata: Optional[dict] = None, tags: Optional[List[str]] = None, **kwargs):
    """Start a Langfuse trace as a context manager (SDK v3).
    
    Args:
        name: Name of the trace
        metadata: Optional trace metadata dictionary
        tags: Optional list of trace tags
        **kwargs: Additional trace parameters (e.g., user_id, session_id)
    
    Yields:
        TraceCtx object (or NoOpTrace if Langfuse is not configured or errors occur)
    
    Example:
        with start_trace("ask_endpoint", metadata={"game": "unmatched"}, tags=["production"]) as trace:
            trace.update(metadata={"additional": "data"})
    """
    if not _langfuse_enabled:
        trace = NoOpLangfuse.NoOpTrace()
        yield trace
        return
    
    # Open a ROOT span using client.start_as_current_span as a context manager
    # This will automatically close when exiting the with block
    try:
        root_span_ctx = _langfuse_client.start_as_current_span(name=name)
    except Exception:
        # If we can't start the span, yield no-op trace
        trace = NoOpLangfuse.NoOpTrace()
        yield trace
        return
    
    with root_span_ctx:
        # Inside it, call client.update_current_trace with sanitized metadata and tags
        try:
            trace_update_kwargs = {"name": name}
            if metadata is not None:
                trace_update_kwargs["metadata"] = safe_json(metadata)
            if tags is not None:
                trace_update_kwargs["tags"] = safe_json(tags)
            if kwargs:
                sanitized_kwargs = {k: safe_json(v) for k, v in kwargs.items()}
                trace_update_kwargs.update(sanitized_kwargs)
            
            _langfuse_client.update_current_trace(**trace_update_kwargs)
        except Exception:
            # Silently skip if no active trace
            pass
        
        # Create TraceCtx wrapper
        trace = TraceCtx()
        yield trace


@contextmanager
def span(name: str, trace: Optional[Any] = None, **kwargs):
    """Create a Langfuse span as a context manager (SDK v3).
    
    Spans automatically nest under the current span context.
    
    Args:
        name: Name of the span
        trace: Optional parent trace object (for compatibility, but not used in SDK v3)
        **kwargs: Additional span parameters (e.g., metadata, input, output)
    
    Yields:
        Span object (or NoOpSpan if Langfuse is not configured or errors occur)
    
    Example:
        with start_trace("ask_endpoint") as trace:
            with span("retrieval") as span_obj:
                span_obj.update(input={"query": "..."})
    """
    if not _langfuse_enabled:
        span_obj = NoOpLangfuse.NoOpSpan()
        yield span_obj
        return
    
    # Sanitize kwargs before passing to Langfuse
    sanitized_kwargs = {k: safe_json(v) for k, v in kwargs.items()}
    
    # Use SDK v3 API - start_as_current_span automatically nests under current span
    # Use it as a context manager to properly manage span lifecycle
    try:
        span_ctx = _langfuse_client.start_as_current_span(name=name, **sanitized_kwargs)
    except Exception:
        # If we can't start the span, yield no-op span
        span_obj = NoOpLangfuse.NoOpSpan()
        yield span_obj
        return
    
    with span_ctx as span_obj:
        # Wrap in SafeSpanWrapper to sanitize update calls
        span_wrapper = SafeSpanWrapper(span_obj)
        yield span_wrapper


def truncate_ids(ids: List[str], max_length: int = 50) -> List[str]:
    """Truncate a list of IDs to a maximum length.
    
    Args:
        ids: List of ID strings
        max_length: Maximum number of IDs to return (default: 50)
    
    Returns:
        Truncated list of IDs
    
    Example:
        chunk_ids = truncate_ids(all_chunk_ids)  # Returns first 50
    """
    return ids[:max_length] if ids else []


def preview_text(text: str, max_length: Optional[int] = None) -> Optional[str]:
    """Get a preview of text if logging is enabled.
    
    Args:
        text: Text to preview
        max_length: Optional maximum length for preview (default: None, returns full text if enabled)
    
    Returns:
        Text preview if LANGFUSE_LOG_CONTENT=true, None otherwise
    
    Example:
        preview = preview_text(chunk_text)  # Returns None by default
    """
    if os.getenv("LANGFUSE_LOG_CONTENT", "false").lower() == "true":
        if max_length is not None and len(text) > max_length:
            return text[:max_length] + "..."
        return text
    return None


def safe_metadata(metadata: dict, exclude_keys: Optional[List[str]] = None) -> dict:
    """Create safe metadata dict excluding sensitive fields.
    
    Args:
        metadata: Original metadata dictionary
        exclude_keys: Additional keys to exclude (default: common secret keys)
    
    Returns:
        Safe metadata dictionary with sensitive fields removed
    
    Example:
        safe = safe_metadata(chunk.metadata)  # Excludes secrets by default
    """
    if exclude_keys is None:
        exclude_keys = []
    
    # Default keys to exclude
    default_exclude = [
        "api_key",
        "secret",
        "password",
        "token",
        "auth",
        "credential",
    ]
    
    exclude_set = set(exclude_keys + default_exclude)
    
    safe = {}
    for key, value in metadata.items():
        key_lower = key.lower()
        # Exclude if key contains any excluded term
        if not any(excluded in key_lower for excluded in exclude_set):
            safe[key] = value
    
    return safe

