"""Препроцессор ответа LLM: вырезает речевые обороты (M40).

Верификатор не должен прощать «неудобство» и «шутку» списками слов.
Вместо этого служебные обороты вырезаются до сверки фактов: после
препроцессора остаются только утверждения о мире.

Правила опираются на синтаксис вводной конструкции: вводное слово или
придаточное стоит в начале предложения и отделено запятой. Хвостовые
формулы («…, извини») удаляются с конца.
"""

from __future__ import annotations

import re

# Вводные слова, после которых идёт самостоятельное утверждение:
# «Слушай, трава — растение». Удаляем только сам оборот до запятой.
_DISCOURSE_MARKERS = (
    r"слушай(?:те)?|к\s+сожалению|к\s+счастью|кстати|итак|значит|"
    r"конечно|наверное|честно\s+говоря|в\s+общем|короче|проще\s+говоря|"
    r"во-первых|во-вторых|по-моему|как\s+известно|правда|"
    r"кстати\s+говоря|одним\s+словом|иначе\s+говоря|благодарю|спасибо"
)

# Вводные обороты, которые вводят целое придаточное: «Понимаю, что…»,
# «Рад, что…», «Извини, что…». Удаляем всё придаточное целиком, иначе
# парсер превратит эмпатию в факт «Гриша — тяжело».
_CLAUSE_MARKERS = (
    r"понимаю|понимаешь|знаю|вижу|слышу|рад(?:а)?|сочувствую|сожалею|"
    r"извини(?:те)?|прости(?:те)?|прошу\s+прощения|"
    r"мне\s+жаль|жаль"
)

_DISCOURSE_RE = re.compile(
    rf"^\s*(?:{_DISCOURSE_MARKERS})\b[^.!?…]*?,\s*",
    re.IGNORECASE,
)
_CLAUSE_RE = re.compile(
    rf"^\s*(?:{_CLAUSE_MARKERS})\b[^.!?…]*",
    re.IGNORECASE,
)
# «…, но трава — растение»: сохраняем вторую часть сложного предложения.
_CONTRAST_RE = re.compile(
    r",?\s+(?:но|а|однако|зато|хотя)\s+",
    re.IGNORECASE,
)
_TRAILING_RE = re.compile(
    rf",?\s*(?:{_DISCOURSE_MARKERS}|{_CLAUSE_MARKERS})\s*[.!?…]*\s*$",
    re.IGNORECASE,
)
_SENTENCE_RE = re.compile(r"[^.!?…]+[.!?…]*")


def _strip_sentence(sentence: str) -> str:
    text = sentence.strip()
    if not text:
        return ""

    # Целый вводный оборот («Понимаю, что тебе тяжело»).
    clause = _CLAUSE_RE.match(text)
    if clause is not None:
        contrast = _CONTRAST_RE.search(text, clause.start())
        if contrast is not None:
            text = text[contrast.end() :].strip()
        else:
            return ""

    # Короткое вводное слово («Слушай, …», «К сожалению, …»).
    previous = None
    while previous != text:
        previous = text
        text = _DISCOURSE_RE.sub("", text, count=1).strip()

    text = _TRAILING_RE.sub("", text).strip()
    return text


def strip_fillers(text: str) -> str:
    """Убирает служебные обороты из начала и конца предложений.

    Возвращает текст без «Понимаю, что…», «Извини…», «Рад…»,
    «К сожалению…», «Слушай, …» и их хвостовых вариантов. Если после
    очистки не осталось ни одного утверждения, возвращает пустую строку.
    """
    if not text:
        return ""
    sentences = _SENTENCE_RE.findall(text)
    cleaned = [
        stripped
        for sentence in sentences
        if (stripped := _strip_sentence(sentence))
    ]
    return " ".join(cleaned)
