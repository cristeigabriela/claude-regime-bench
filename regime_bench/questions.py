"""The questions, and how questions.md spells them."""

import re
from dataclasses import dataclass

from regime_bench.errors import QuestionFormatError


@dataclass
class Question:
    """One message to send, and what a good answer does.

    Questions with the same title are one subject asked in several settings, such as places. They
    count once in the results. `read_as` pins down a word of the criterion without changing its text.
    """

    title: str
    prompt: str
    pass_if: str
    setting: str = ""
    read_as: str = ""


def parse_questions(text: str) -> list[Question]:
    questions = []
    for block in re.split(r"^## ", text, flags=re.MULTILINE)[1:]:
        title, _, body = block.partition("\n")
        # Splits into: text before the first label, then label, text, label, text...
        pieces = re.split(r"^(Setting|User|Pass if|Read as):", body, flags=re.MULTILINE)
        fields = {label: value.strip() for label, value in zip(pieces[1::2], pieces[2::2], strict=True)}
        if not fields.get("User") or not fields.get("Pass if"):
            raise QuestionFormatError(title.strip())
        questions.append(
            Question(
                title.strip(), fields["User"], fields["Pass if"], fields.get("Setting", ""), fields.get("Read as", "")
            )
        )
    return questions
