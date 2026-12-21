"""PromptBench Lite: repeatable, provider-agnostic prompt checks."""

from .core import EvaluationResult, TestCase, evaluate, load_cases, load_outputs

__all__ = ["EvaluationResult", "TestCase", "evaluate", "load_cases", "load_outputs"]
__version__ = "0.2.0"
