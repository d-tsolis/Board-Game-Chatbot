"""Centralized logging configuration for the FastAPI application."""

import logging
import logging.config
import os


def setup_logging():
    """
    Configure logging for the application.
    
    Sets up root logger with INFO level and configures backend.app loggers
    to propagate to root. Logs to STDOUT with timestamp, level, logger name, and message.
    """
    log_level = os.getenv("LOG_LEVEL", "INFO").upper()
    
    logging_config = {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "standard": {
                "format": "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
                "datefmt": "%Y-%m-%d %H:%M:%S",
            },
        },
        "handlers": {
            "default": {
                "level": log_level,
                "class": "logging.StreamHandler",
                "formatter": "standard",
                "stream": "ext://sys.stdout",
            },
        },
        "loggers": {
            "backend.app": {
                "level": log_level,
                "propagate": True,
            },
            "backend.app.services": {
                "level": log_level,
                "propagate": True,
            },
            "backend.app.services.ask_service": {
                "level": log_level,
                "propagate": True,
            },
            "backend.app.services.retrieval_service": {
                "level": log_level,
                "propagate": True,
            },
        },
        "root": {
            "level": log_level,
            "handlers": ["default"],
        },
    }
    
    logging.config.dictConfig(logging_config)

