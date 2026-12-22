"""Every failure the tool raises on purpose."""

from pathlib import Path


class BenchError(Exception):
    """Base for every failure this script raises."""


class QuestionFormatError(BenchError):
    def __init__(self, title: str):
        super().__init__(f"question '{title}' needs one 'User:' line and one 'Pass if:' line")
        self.title = title


class SystemPromptError(BenchError):
    def __init__(self, model: str, reason: str):
        super().__init__(f"failed to get the published system prompt for {model}: {reason}")
        self.model = model


class RunError(BenchError):
    def __init__(self, path: Path, reason: str):
        super().__init__(f"cannot use run {path}: {reason}")
        self.path = path


class ClaudeNotFoundError(BenchError):
    def __init__(self):
        super().__init__("the claude command is not on PATH")


class ClaudeCallError(BenchError):
    def __init__(self, model: str, reason: str):
        super().__init__(f"{model}: {reason}")
        self.model = model
        self.reason = reason


class MismatchError(BenchError):
    def __init__(self, what: str):
        super().__init__(f"results.json and the timeline's run don't fit together: {what}")
