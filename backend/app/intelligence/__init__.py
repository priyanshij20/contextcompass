"""Composable intelligence services; no state mutation or UI responsibilities."""
from .assistant import ConversationAssistant
from .dependencies import DependencyTracer
from .drift import DriftDetector
from .extraction import ContextExtractor
from .provider import StructuredLLM


class Intelligence:
    def __init__(self, llm: StructuredLLM) -> None:
        self.extractor = ContextExtractor(llm)
        self.drift_detector = DriftDetector(llm)
        self.dependency_tracer = DependencyTracer(llm)
        self.assistant = ConversationAssistant(llm)
