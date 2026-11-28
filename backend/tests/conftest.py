"""Shared pytest setup for the backend test suite."""

import os
import sys
from pathlib import Path

os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault(
    "SECRET_KEY",
    "test-secret-key-that-is-at-least-32-characters-long",
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
