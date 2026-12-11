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

# M41: просьбы уточнить — служебный оборот, а не факт о мире.
_CLARIFY_MARKERS = (
    r"объясни(?:те)?(?:\s+мне)?\s+подробнее|"
    r"расскажи(?:те)?\s+поподробнее|"
    r"пожалуйста,?\s+объясни(?:те)?(?:\s+подробнее)?|"
    r"уточни(?:те)?(?:\s+пожалуйста)?|"
    r"что\s+ты\s+имеешь\s+в\s+виду|"
    r"что\s+вы\s+имеете\s+в\s+виду"
)

# «Извини, не понял…» — извинение относится к непониманию, а не ко всей
# реплике: сохраняем «не понял, что такое X», чтобы не терять вопрос.
_SOFT_APOLOGY_RE = re.compile(
    r"^\s*извини(?:те)?\s*,\s*"
    r"(?=(?:я\s+)?не\s+(?:понял|понимаю|разобрал|расслышал))",
    re.IGNORECASE,
)
_CLARIFY_LEAD_RE = re.compile(
    rf"^\s*(?:{_CLARIFY_MARKERS})\s*[,!.?…]*\s*",
    re.IGNORECASE,
)
_CLARIFY_TRAIL_RE = re.compile(
    rf",?\s*(?:{_CLARIFY_MARKERS})\s*[.!?…]*\s*$",
    re.IGNORECASE,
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

    # «Извини, не понял…» — снимаем только извинение, вопрос сохраняем.
    text = _SOFT_APOLOGY_RE.sub("", text, count=1).strip()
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

    # Просьбы уточнить в начале и конце предложения (M41).
    text = _CLARIFY_LEAD_RE.sub("", text, count=1).strip()
    text = _TRAILING_RE.sub("", text).strip()
    text = _CLARIFY_TRAIL_RE.sub("", text).strip()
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
