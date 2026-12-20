from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROMPTS_DIR = ROOT / "prompts"
INPUT_DIR = ROOT / "input"
OUTPUT_DIR = ROOT / "output"
MEMORY_PATH = ROOT / "memory" / "past_decisions.md"
GEMINI_DIR = ROOT / "gemini-enterprise"


@dataclass(frozen=True)
class ModelConfig:
    quick: str = "gemini-2.5-flash-lite"
    standard: str = "gemini-2.5-flash"
    deep: str = "gemini-2.5-pro"
    temperature: float = 0.0
    max_debate_rounds: int = 2
    max_retries: int = 1


# USD per 1M tokens (estimate for cost log)
PRICE_TABLE = {
    "gemini-2.5-flash-lite": (0.10, 0.40),
    "gemini-2.5-flash": (0.30, 2.50),
    "gemini-2.5-pro": (1.25, 10.00),
    "mock": (0.0, 0.0),
}

MODELS = ModelConfig()