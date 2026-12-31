"""Препроцессор ответа realizer'а: вырезает речевые обороты (M40).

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

# M43: «как X, так и Y» — перечисление двух категорий, а не свойство
# одной для другой. Парсер видел в нём инверсию «Y имеет свойство X».
_CONJ_FLIP_RE = re.compile(
    r"\bкак\s+[^,;.!?…]+,\s*так\s+и\s+[^,;.!?…]+",
    re.IGNORECASE,
)

# M43: повтор подряд («о себе о себе») — речевая оговорка, а не два факта.
_REPEAT_RE = re.compile(
    r"(?i)\b([А-Яа-яЁёA-Za-z]+(?:\s+[А-Яа-яЁёA-Za-z]+)?)"
    r"(?:\s+\1\b)+"
)

# M43: в ответе о себе «я/меня/мне/мой» — это Гриша, а не пользователь.
_SELF_TITLE_RE = re.compile(
    r"(?i)^\s*я\s*(?:[—–-]\s*)?гриша\b",
)
_SELF_PRONOUN_RE = re.compile(
    r"(?i)(?<![А-Яа-яЁёA-Za-z])"
    r"(?:я|меня|мне|мной|мною)"
    r"(?![А-Яа-яЁёA-Za-z])"
)
# Притяжательные «моя задача» → «задача»: заменять их на «Гриша» нельзя,
# иначе парсер прочитает «Гриша задача» как «Гриша — это задача» (M43).
_SELF_POSSESSIVE_RE = re.compile(
    r"(?i)(?<![А-Яа-яЁёA-Za-z])"
    r"(?:мой|моя|моё|мое|мои|моего|моей|моему|моим|моих|моими)"
    r"(?![А-Яа-яЁёA-Za-z])\s*"
)


def strip_conj_flip(text: str) -> str:
    """Убирает перечисление «как X, так и Y» перед разбором фактов (M43).

    Это не два факта «X — свойство Y», а список однородных членов.
    Вырезаем всю конструкцию: лучше потерять перечисление, чем записать
    в граф ложную инверсию.
    """
    if not text:
        return ""
    return _CONJ_FLIP_RE.sub(" ", text)


def strip_repeats(text: str) -> str:
    """Схлопывает повторяющиеся подряд слова/фразы (M43).

    «о себе о себе рассказать» → «о себе рассказать». Повтор — оговорка,
    а не два независимых утверждения.
    """
    if not text:
        return ""
    previous = None
    while previous != text:
        previous = text
        text = _REPEAT_RE.sub(r"\1", text)
    return " ".join(text.split())


def rewrite_self_pronouns(text: str) -> str:
    """В ответе о себе заменяет первое лицо на имя Гриша (M43).

    Верификатор иначе привязывает «меня создали» к пользователю. Замена
    делается только для self-интентов: в обычном ответе «я» — это
    пользователь.
    """
    if not text:
        return ""
    text = _SELF_TITLE_RE.sub("Гриша", text)
    text = _SELF_POSSESSIVE_RE.sub("", text)
    return _SELF_PRONOUN_RE.sub("Гриша", text)


def _rewrite_sentences(text: str, rewrite) -> str:
    if not text:
        return ""
    sentences = _SENTENCE_RE.findall(text)
    cleaned = [
        stripped
        for sentence in sentences
        if (stripped := rewrite(sentence.strip()))
    ]
    return " ".join(cleaned)


def _strip_empathy_sentence(sentence: str) -> str:
    """Снимает эмпатийный оборот: «Понимаю, что…», «Рад…», «Извини…»."""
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
    return text


def _strip_discourse_sentence(sentence: str) -> str:
    """Снимает вводные слова и просьбы уточнить, не трогая эмпатию."""
    text = sentence.strip()
    if not text:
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


def strip_empathy_clauses(text: str) -> str:
    """Убирает целые эмпатийные обороты («Понимаю, что…», «Рад…»).

    Это не филлеры: эмпатия — мягкое содержание ответа. Отдельная
    функция нужна, чтобы Верификатор мог отличить её от служебных слов
    и не путать с фактом о мире (M47.6, ADR-047).
    """
    return _rewrite_sentences(text, _strip_empathy_sentence)


def strip_discourse_markers(text: str) -> str:
    """Убирает вводные слова («Слушай, …», «Короче, …») и просьбы уточнить."""
    return _rewrite_sentences(text, _strip_discourse_sentence)


def strip_fillers(text: str) -> str:
    """Убирает служебные обороты из начала и конца предложений.

    Совместимая обёртка M40: сначала эмпатийные обороты, затем вводные
    слова. Новому коду лучше называть функции явно: «эмпатия» и
    «дискурс» — разные вещи (M47.6, ADR-047).
    """
    return strip_discourse_markers(strip_empathy_clauses(text))
