"""Sleuth: an autonomous research agent that answers hard questions with cited reports."""

__version__ = "0.1.0"

from .agent import ResearchAgent
from .config import Settings, load_settings
from .report import Report, Source

__all__ = ["ResearchAgent", "Settings", "load_settings", "Report", "Source", "__version__"]
