from collections import deque


class ScriptedLLM:
    """No network: scripts model judgments while real modules validate/apply them."""
    def __init__(self):
        self.steps = deque()
        self.calls = []

    def add(self, task, result):
        self.steps.append((task, result))

    def generate(self, *, task, instructions, payload, response_model):
        self.calls.append((task, payload))
        expected, result = self.steps.popleft()
        assert expected == task, (expected, task)
        if isinstance(result, Exception):
            raise result
        if callable(result):
            result = result(payload)
        return response_model.model_validate(result)


def candidate(statement, evidence, kind="constraint", confidence=.9):
    return {"kind": kind, "statement": statement, "evidence": evidence, "confidence": confidence}


def context_link(context_id, evidence, strength="strong", label="Venue advice"):
    return {"context_id": context_id, "label": label, "strength": strength,
            "rationale": "The venue advice relies on this funding constraint.", "evidence": evidence}


EMPTY_EXTRACTION = {"items": []}
EMPTY_TRACE = {"context_links": [], "message_links": []}
EMPTY_DRIFT = {"matches": [], "proposals": []}
