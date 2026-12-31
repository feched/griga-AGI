"""Perception: текст → узлы, утверждения, маркеры (ADR-002).

Гибридный разбор:

- UDPipe даёт синтаксис (кто субъект, кто объект, где предлог);
- pymorphy2 даёт леммы и часть речи;
- правила ниже переводят структуру в 4 базовых типа связей ADR-001.

Правила привязаны к структуре и категориям, а не к списку слов.
Если синтаксическая модель недоступна, включается эвристический fallback.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any

from griga.config import Config, load_config
from griga.graph.azbuka import (
    azbuka_abbreviations,
    azbuka_interjections,
    azbuka_meta_phrases,
    azbuka_meta_single_words,
    azbuka_service_class,
    azbuka_service_classes,
    azbuka_service_words,
    azbuka_type_words,
    is_azbuka_meta,
    is_azbuka_service_term,
)
from griga.graph.node import NodeType
from griga.graph.relations import RelationType
from griga.perception.models import (
    DESTINATION_PREPOSITIONS,
    EVENT_FOOD_LABEL,
    EVENT_LABEL,
    EVENT_OBJECT_LABEL,
    EVENT_PLACE_LABEL,
    PATH_NOUNS,
    SELF_LEMMA,
    USER_LEMMA,
    USER_NAME_LABEL,
    EventInfo,
    Markers,
    Mention,
    ParseError,
    ParseResult,
    Polarity,
    SpeechAct,
    Statement,
)
from griga.perception.morphology import Morphology, normalize_word
from griga.perception.syntax import DependencyParser, SyntaxToken, SyntaxTree
from griga.perception.timeutil import (
    RELATIVE_DAYS,
    event_date,
    find_date_expression,
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

# --- закрытые лексиконы маркеров (не растут как правила графа) ---------

_GREETINGS: tuple[str, ...] = (
    "доброе утро",
    "добрый день",
    "добрый вечер",
    "доброй ночи",
    "здравствуйте",
    "приветствую",
    "здравствуй",
    "привет",
    "здорово",
    "здарова",
    "здаров",
    "салют",
    "хай",
    "ку",
)
_GREETING_LEMMAS = frozenset(
    {
        "привет",
        "приветствие",
        "здравствуй",
        "здравствуйте",
        "здорово",
        "здарова",
        "здаров",
        "салют",
        "хай",
        "ку",
    }
)
# «Снова привет», «ну привет»: наречия/частицы перед приветствием не
# мешают распознать реплику (M14).
_GREETING_PREFIX_POS = frozenset(
    {"ADVB", "ADV", "PRCL", "PART", "INTJ", "CONJ"}
)

_QUESTION_WORDS = frozenset(
    {
        "кто",
        "что",
        "где",
        "когда",
        "почему",
        "зачем",
        "как",
        "какой",
        "какая",
        "какое",
        "какие",
        "каков",
        "чей",
        "сколько",
        "куда",
        "откуда",
        "разве",
        "неужели",
        "чего",
        "отчего",
    }
)
# Вопросительные слова, которые могут открывать вопрос без «?»
# («чего ты перепутал»). «чего то…» / «чего это…» — не вопросы.
_BARE_QUESTION_WORDS = frozenset({"чего", "отчего"})
_BARE_QUESTION_LEAD = frozenset({"а", "и", "ну", "да", "так"})
# M48: возраст из «мне 21 год» / «в 21 год» (в т.ч. внутри ingested-текста).
_AGE_RE = re.compile(
    r"(?<![а-яёa-z])(?:"
    r"(?:мне|у\s+меня)\s+(?:уже\s+|сейчас\s+)?|в\s+"
    r")(\d{1,3})\s*(?:год(?:а|ов)?|лет)(?![а-яёa-z])",
    re.IGNORECASE,
)

# слово → метка эмоции
_EMOTION_LEXICON: dict[str, str] = {
    "радость": "радость",
    "радостно": "радость",
    "рад": "радость",
    "рада": "радость",
    "счастлив": "радость",
    "счастлива": "радость",
    "весело": "радость",
    "отлично": "радость",
    "супер": "радость",
    "класс": "радость",
    "ура": "радость",
    "грусть": "грусть",
    "грустно": "грусть",
    "печаль": "грусть",
    "печально": "грусть",
    "тоска": "грусть",
    "плохо": "грусть",
    "устал": "усталость",
    "устала": "усталость",
    "усталость": "усталость",
    "злость": "агрессия",
    "злюсь": "агрессия",
    "злой": "агрессия",
    "злая": "агрессия",
    "бесит": "агрессия",
    "ненавижу": "агрессия",
    "страх": "тревога",
    "страшно": "тревога",
    "тревога": "тревога",
    "тревожно": "тревога",
    "боюсь": "тревога",
    "обида": "обида",
    "обидно": "обида",
    "жаль": "обида",
    "спасибо": "благодарность",
    "благодарю": "благодарность",
}
_EMOTION_LEMMAS = frozenset(_EMOTION_LEXICON)

# BUG-003: «супер» перед наречием или прилагательным — усилитель
# («супер подробно», «супер быстрый»), а не самостоятельная эмоция.
_INTENSIFIER_EMOTIONS = frozenset({"супер"})
_INTENSIFIER_TARGET_POS = frozenset(
    {"ADVB", "ADV", "ADJF", "ADJS", "COMP"}
)

_UNCERTAINTY_WORDS = frozenset(
    {
        "наверное",
        "возможно",
        "кажется",
        "вроде",
        "похоже",
        "вероятно",
        "пожалуй",
        "думаю",
        "полагаю",
        "наверно",
    }
)

_ATTRIBUTION_LEMMAS = frozenset(
    {
        "сказать",
        "говорить",
        "ответить",
        "спросить",
        "написать",
        "сообщить",
        "заявить",
        "пояснить",
        "уточнить",
        "добавить",
        "рассказать",
        "рассказывать",
    }
)

_COPULA_LEMMAS = frozenset(
    {"быть", "являться", "называться", "значить", "представлять"}
)
_CONTAINER_LEMMAS = frozenset({"содержать", "иметь"})
# BUG-014: онтологические виды типовых глагольно-предложных связей.
# Правила опираются только на грамматику: лемму глагола, предлог и падеж
# объекта, а не на конкретные существительные.
_ONTOLOGY_KIND_VISIT = "ходить_в"
_ONTOLOGY_KIND_ARRIVE = "приехать_в"
_ONTOLOGY_KIND_LOCATED = "бывать_в"
_ONTOLOGY_KIND_LIVE = "жить_в"
_ONTOLOGY_KIND_WORK = "работать_в"
_ONTOLOGY_KIND_LIKE = "любить"
_ONTOLOGY_KIND_HAVE = "иметь"
_ONTOLOGY_KIND_GENERIC = "общая_связь"
_ONTOLOGY_VISIT_VERBS = frozenset(
    {
        "идти",
        "пойти",
        "ходить",
        "сходить",
        "ездить",
        "съездить",
        "ехать",
        "поехать",
        "зайти",
        "заходить",
        "забежать",
        "забегать",
        "посетить",
        "посещать",
        "бывать",
        "побывать",
    }
)
_ONTOLOGY_ARRIVAL_VERBS = frozenset(
    {
        "приехать",
        "приезжать",
        "прийти",
        "приходить",
        "прибыть",
        "прибывать",
        "добраться",
        "добираться",
        "попасть",
        "попадать",
        "переехать",
        "переезжать",
    }
)
_ONTOLOGY_BE_VERBS = frozenset(
    {
        "быть",
        "бывать",
        "побывать",
        "находиться",
        "присутствовать",
        "оказаться",
        "оказываться",
    }
)
_ONTOLOGY_LIVE_VERBS = frozenset({"жить", "проживать", "обитать"})
_ONTOLOGY_WORK_VERBS = frozenset(
    {
        "работать",
        "поработать",
        "служить",
        "трудиться",
        "стажироваться",
        "подрабатывать",
    }
)
_ONTOLOGY_LIKE_VERBS = frozenset(
    {
        "любить",
        "полюбить",
        "обожать",
        "предпочитать",
        "нравиться",
    }
)
_ONTOLOGY_LOCATIVE_PREPOSITIONS = frozenset({"в", "во", "на"})
_ACCUSATIVE_CASES = frozenset({"acc", "accs", "accusative"})
_LOCATIVE_CASES = frozenset(
    {"loc", "loct", "loc1", "loc2", "prep", "prepositional"}
)
# M50 (ADR-050): контекстные глаголы с типизированными отношениями.
_CONTEXT_VERB_LEMMAS = frozenset(
    {"включать", "включить", "исключать", "исключить"}
)
_PART_LEMMAS = frozenset(
    {"часть", "элемент", "компонент", "деталь", "составляющая"}
)

_DASH_RE = re.compile(r"^(?P<left>.+?)\s+[—–-]\s+(?P<right>.+)$")
_COPULA_RE = re.compile(
    r"^(?P<left>[^,;:]+?)\s*,?\s+(?:—\s+)?"
    r"(?:это|является|называется|значит)\s+(?P<right>[^,;:]+)$",
    re.IGNORECASE,
)
# «Что такое чёрная дыра?» — вопрос об определении составного термина
# (DEBT-211). «Что такое Москва?» тоже сюда, термин из одного слова.
_DEFINITION_RE = re.compile(
    r"^\s*что\s+такое\s+(?P<term>[^?!.]+?)\s*[?!.]?\s*$",
    re.IGNORECASE,
)
# «Давай разберём, что такое X»: просьба объяснить слово может быть
# встроена в предложение, а не стоять в начале (M14).
_DEFINITION_CUE_RE = re.compile(
    r"\bчто\s+такое\s+(?P<term>[^?!.,;:]+)",
    re.IGNORECASE,
)
# «Что значит X?», «Что означает X?» — мета-вопрос об определении (M15).
_META_DEFINITION_RE = re.compile(
    r"^\s*что\s+(?P<verb>[А-Яа-яЁёA-Za-z]+)\b(?P<rest>.*)$",
    re.IGNORECASE,
)
_META_MEANING_LEMMAS = frozenset(
    {"значить", "означать", "обозначать", "понимать"}
)
# pymorphy2 не всегда приводит «значит» к инфинитиву (видит союз),
# поэтому проверяем и поверхностную форму.
_META_MEANING_FORMS = frozenset(
    {"значит", "означает", "обозначает", "понимает", "понимать"}
)
_META_MEANING_SENTENCE_RE = re.compile(
    r"^\s*(?:(?:слово|термин|понятие|выражение|лексема)\s+)?"
    r"(?P<subject>[^,;:]+?)\s+"
    r"(?:обозначает|означает|значит)\s+"
    r"(?P<object>[^,;:.!?]+?)\s*[.!?]?\s*$",
    re.IGNORECASE,
)
# Вопросы о мнении/вере — не справка о Грише (M15).
# M48 P1.3: «чувствуешь себя живым?» — вопрос о самоощущении, а не о вере.
_BELIEF_LEMMAS = frozenset(
    {"верить", "думать", "считать", "полагать", "надеяться"}
)
# «О чём мы говорили?», «Что я рассказывал?» — просьба пересказать
# контекст диалога, а не вопрос о факте графа (M16).
_SUMMARY_CONTEXT_RE = re.compile(
    r"(?:"
    r"\bо\s+ч[её]м\b.*\b(?:говор|обсужда|рассказ)"
    r"|\bчто\s+(?:мы|я|ты)\b.*\b(?:обсужда|рассказ|говор)"
    r")",
    re.IGNORECASE,
)
# BUG-006: «а причем тут я?», «при чём здесь я?», «как это связано со мной?» —
# вопрос о связи темы с говорящим, а не факт.
_CONNECTION_QUESTION_RE = re.compile(
    r"(?:"
    r"\bпри\s*ч[её]м\b[^?!.]{0,40}\b(?:я|меня|мне|мной|мы|нас|нам)\b"
    r"|\b(?:я|меня|мне|мной|мы|нас|нам)\b[^?!.]{0,40}\bпри\s*ч[её]м\b"
    r"|\bкак\b[^?!.]{0,30}\bсвязан\w*\b[^?!.]{0,20}\bсо\s+мной\b"
    r"|\bкакое\b[^?!.]{0,20}\bотношени\w*\b[^?!.]{0,20}\bко\s+мне\b"
    r")",
    re.IGNORECASE,
)
# Части речи и падежи — грамматика вне компетенции v0.1 (M16).
_LINGUISTIC_TERMS = frozenset(
    {
        "глагол",
        "наречие",
        "прилагательное",
        "падеж",
        "существительное",
        "местоимение",
        "причастие",
        "деепричастие",
        "числительное",
        "предлог",
        "союз",
        "частица",
    }
)
# Слова-обёртки, за которыми стоит настоящий термин: «слово опять…».
_META_WORD_LEMMAS = frozenset(
    {"слово", "термин", "понятие", "выражение", "лексема"}
)
# Части речи, которые могут быть термином в мета-вопросе.
_META_TERM_POS = frozenset(
    {"NOUN", "PROPN", "ADJF", "ADJS", "ADVB", "ADV"}
)
_NOMINAL_POS = frozenset({"NOUN", "PROPN"})
# Начало объяснения слова: «X это …», «X — это …». Нужно именно начало,
# потому что дальше может идти пример через запятую (M14).
_DEFINITION_HEAD_RE = re.compile(
    r"^(?P<left>[^,;:]+?)\s+(?:[—–-]\s+)?"
    r"(?:это|является|называется|значит|есть)\b",
    re.IGNORECASE,
)
# Продолжение объяснения слова: «Это значит, что…», «То есть…».
# Анафора/вводный оборот отсылает к предыдущему определению (M14).
_DEFINITION_CONTINUATION_RE = re.compile(
    r"^\s*(?:"
    r"это|то|значит|сиречь|"
    r"то\s+есть|иными\s+словами|другими\s+словами|"
    r"иначе\s+говоря|проще\s+говоря|например"
    r")\b",
    re.IGNORECASE,
)
_WORD_RE = re.compile(r"[А-Яа-яЁёA-Za-z]+(?:-[А-Яа-яЁёA-Za-z]+)?")
# M45: латинское слово-термин. Латиницу не лемматизируем и не чиним.
_LATIN_WORD_RE = re.compile(r"[A-Za-z]+(?:-[A-Za-z]+)?")
# M43: слова-заполнители не несут факта. Раньше «прям» попадало в
# unknown_words, и Гриша отвечал «не знаю, что такое прям».
_FILLER_WORDS = frozenset(
    {
        "прям",
        "просто",
        "реально",
        "вообще",
        "типа",
        "вот",
        "ну",
        "вощем",
        "воощем",
        "чё",
        "че",
    }
)
# M43: повтор подряд («о себе о себе») — оговорка, а не два факта.
_REPEAT_RE = re.compile(
    r"(?i)\b([А-Яа-яЁёA-Za-z]+(?:\s+[А-Яа-яЁёA-Za-z]+)?)(?:\s+\1\b)+"
)
# M43: «Прям о себе рассказать?» — вводный заполнитель в начале, не тема.
# M48: «вообще-то» — цельный заполнитель: дефис не должен обрезаться
# границей слова и оставлять «-то» в теме.
_LEADING_FILLER_RE = re.compile(
    r"(?i)^\s*(?:(?:а|ну|вот|прям|просто|реально|вообще-то|вообще|"
    r"типа|вощем|воощем|чё|че)(?![\w-])[\s,]*)+"
)
# M48: сокращение — 2+ заглавных буквы (ПО, МГУ, РФ).
_ABBREVIATION_RE = re.compile(r"[А-ЯЁA-Z]{2,}")
# M43: «как X, так и Y» — перечисление, а не свойство X у Y.
_CONJ_FLIP_RE = re.compile(
    r"\bкак\s+[^,;.!?…]+,\s*так\s+и\s+[^,;.!?…]+",
    re.IGNORECASE,
)


def _strip_repeated_phrases(text: str) -> str:
    previous = None
    while previous != text:
        previous = text
        text = _REPEAT_RE.sub(r"\1", text)
    return text


def _strip_leading_fillers(text: str) -> str:
    cleaned = _LEADING_FILLER_RE.sub("", text, count=1).strip()
    return cleaned or text


def _strip_meta_phrases(text: str) -> str:
    """M48: «по сообщению», «по твоему сообщению» — мета-оборот, не факт."""
    changed = False
    for phrase in sorted(azbuka_meta_phrases(), key=len, reverse=True):
        pattern = re.compile(
            r"(?<![\w-])" + re.escape(phrase) + r"(?![\w-])",
            re.IGNORECASE,
        )
        text, count = pattern.subn(" ", text)
        changed = changed or count > 0
    if not changed:
        return text
    cleaned = " ".join(text.split()).strip(" ,;:—–-")
    return cleaned or text
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?…])\s+|\n+")
# «…, который передаёт знания» — придаточное определительное (M24).
# Разбираем его как отдельное предложение, подставив антецедент.
_RELATIVE_CLAUSE_RE = re.compile(
    r",\s*котор(?:ый|ая|ое|ые|ого|ому|ым|ой|ую|ых|ыми|ом)\b",
    re.IGNORECASE,
)
# «…, а …», «…, и …», «…, но …»: сочинительная связь. UDPipe может
# отдать её как conj, parataxis или cc, поэтому делим по союзу и
# разбираем каждую часть отдельно (M15).
_COORDINATION_SPLIT_RE = re.compile(
    r"\s*,\s*(?:а|и|но|или)\s+", re.IGNORECASE
)
# «X это Y и Z это W» без запятой: делим, только если обе части
# содержат связку «это». Так «я люблю кофе и чай» и «Саша живёт в
# Москве и работает в школе» остаются одним предложением (M15).
_COPULAR_COORDINATION_RE = re.compile(
    r"^(?P<left>.+?\bэто\b.+?)\s+и\s+(?P<right>.+?\bэто\b.+?)$",
    re.IGNORECASE,
)
# Причина (M20): «…, потому что …», «…, так как …», «… из-за …».
# Эффект — главная часть, причина — зависимая. Сначала ищем союзную
# причину: «из-за» может встретиться и внутри эффекта («стоял из-за угла»).
_CAUSAL_CLAUSE_RE = re.compile(
    r"^(?P<effect>.+?)(?:[,;]\s*|\s+)"
    r"(?P<marker>потому\s+что|так\s+как|из-за\s+того\s+что|поскольку)"
    r"\s+(?P<cause>.+)$",
    re.IGNORECASE,
)
_CAUSAL_NOUN_RE = re.compile(
    r"^(?P<effect>.+?)\s+(?P<marker>из-за)\s+(?P<cause>.+)$",
    re.IGNORECASE,
)
# Слова-маркеры, которые не входят в фразу причины.
_CAUSAL_MARKER_WORDS = frozenset(
    {"потому", "поскольку", "так", "что", "из-за", "того", "как"}
)
# Первое лицо в причине звучит от лица Гриши: «мне нужна» → «тебе нужна» (M20).
_FIRST_TO_SECOND = {
    "я": "ты",
    "меня": "тебя",
    "мне": "тебе",
    "мной": "тобой",
    "мною": "тобой",
    "мой": "твой",
    "моя": "твоя",
    "мое": "твое",
    "мои": "твои",
    "моего": "твоего",
    "моей": "твоей",
    "моему": "твоему",
    "моим": "твоим",
    "моих": "твоих",
    "моими": "твоими",
}
_TERMINAL_RE = re.compile(r"[\s.!?…\"'»)]+$")

# «Нет, …» / «Не, …» в начале реплики — маркер коррекции, а не отрицание
# всего утверждения (DEBT-209). Запятая после «нет» тоже допустима.
_NEGATION_RE = re.compile(
    r"(?<![А-Яа-яЁёA-Za-z])(?:не|нет|ни)(?![А-Яа-яЁёA-Za-z])",
    re.IGNORECASE,
)
_CORRECTION_RE = re.compile(
    r"^\s*(?:нет|не)\s*[,:;—–-]\s*\S", re.IGNORECASE
)
# M47.2: «я не обзор, я саша» — две клаузы, вторая тоже от первого лица.
# Только именная ретракция «я не X» (не «я не рассказывал, …»): иначе
# запятая с «я» рвёт обычные продолжения и коррекции.
_RETRACTION_CLAUSE_RE = re.compile(
    r"^(?P<left>(?:я|мы)\s+(?:больше\s+)?не\s+[А-Яа-яЁёA-Za-z]+)"
    r"\s*,\s*(?=(?:я|мы)\b)",
    re.IGNORECASE,
)

# Местоимения и притяжательные формы первого лица → узел «пользователь».
_FIRST_PERSON_FORMS = frozenset(
    {
        "я",
        "меня",
        "мне",
        "мной",
        "мною",
        "мой",
        "моя",
        "моё",
        "мое",
        "мои",
        "моих",
        "моим",
        "моими",
        "моей",
        "моем",
        "моём",
        "наш",
        "наша",
        "наше",
        "наши",
    }
)
_NAME_VERBS = frozenset({"звать", "называть", "называться"})
# M45: «я человек» — это класс, «я преподаватель» — профессия, а
# «я обзор / ночь» — обрывок без глагольной связи.
_HUMAN_NOUNS = frozenset(
    {
        "человек",
        "люди",
        "бог",
        "мужчина",
        "женщина",
        "ребенок",
        "друг",
        "врач",
        "учитель",
        "преподаватель",
        "программист",
        "инженер",
        "студент",
        "ученик",
        "создатель",
        "автор",
        "творец",
        "пользователь",
        "собеседник",
        "помощник",
        "ассистент",
    }
)
_HUMAN_SUFFIXES = (
    "тель",
    "ник",
    "ист",
    "ец",
    "чик",
    "щик",
    "ент",
    "ант",
    "олог",
    "вед",
)
_ROLE_NOUNS = frozenset(
    {"создатель", "бог", "автор", "творец", "владелец", "хозяин"}
)

# Притяжательные формы первого лица: «Ульяна моя девушка» (M26).
_FIRST_PERSON_POSSESSIVES = frozenset(
    {
        "мой",
        "моя",
        "моё",
        "мое",
        "мои",
        "моего",
        "моей",
        "моему",
        "моим",
        "моих",
        "моими",
        "моем",
        "моём",
        "наш",
        "наша",
        "наше",
        "наши",
        "нашего",
        "нашей",
        "нашему",
        "нашим",
        "наших",
        "нашими",
    }
)

# Притяжательные определения для приложения «Твоя девушка Ульяна» (M29).
# Первое лицо уже покрыто _FIRST_PERSON_POSSESSIVES; здесь — остальные
# формы, которые встречаются в ответах realizer'а.
_POSSESSIVE_DETERMINERS = _FIRST_PERSON_POSSESSIVES | frozenset(
    {
        "твой",
        "твоя",
        "твоё",
        "твое",
        "твои",
        "твоего",
        "твоей",
        "твоему",
        "твоим",
        "твоих",
        "твоими",
        "твоем",
        "ваш",
        "ваша",
        "ваше",
        "ваши",
        "вашего",
        "вашей",
        "вашему",
        "вашим",
        "ваших",
        "вашими",
        "вашем",
        "его",
        "ее",
        "их",
    }
)

# Местоимения, которые могут отсылать к предыдущему существительному:
# «про Ульяну, это моя девушка, я её люблю» (M26).
_ANAPHORIC_PRONOUNS = frozenset(
    {
        "это",
        "этот",
        "эта",
        "эти",
        "тот",
        "та",
        "те",
        "он",
        "она",
        "оно",
        "они",
        "его",
        "ее",
        "её",
        "их",
        "ему",
        "ей",
        "им",
        "ими",
        "него",
        "нее",
        "неё",
        "них",
        "нем",
        "ней",
        "ним",
        "ними",
    }
)

# Императивы восприятия в начале реплики — дискурсивные маркеры, а не
# команда что-то сделать: «Смотри, я поел суп» (M22).
_DISCOURSE_MARKERS = frozenset({"смотри", "слушай", "представь", "гляди"})
_DISCOURSE_MARKER_RE = re.compile(
    r"^\s*(?:смотри|слушай|представь|гляди)(?:\s*[-–—]\s*ка)?"
    r"\s*[,:;—–-]\s*",
    re.IGNORECASE,
)

_PROPERTY_POS = frozenset({"ADJF", "ADJS", "COMP", "PRTF", "PRTS"})
# M45: оценочные предикаты о пользователе («мне сложно», «мне скучно») —
# это состояние разговора, а не свойство, которое стоит записывать в граф.
_EVALUATIVE_PROPERTIES = frozenset(
    {
        "сложно",
        "сложный",
        "просто",
        "интересно",
        "нормально",
        "хорошо",
        "плохо",
        "скучно",
        "грустно",
        "весело",
        "конкретный",
    }
)

# M46: мета-действия в ответе — речевой акт, а не факт о мире.
# «Ты правильно определил», «удалось настроиться»: субъект — не тот,
# кто действовал, а сам разговор (ADR-046).
_GENERATED_META_ACTIONS = frozenset(
    {
        "понять",
        "определить",
        "прочитать",
        "удаться",
        "сказать",
        "говорить",
        "ответить",
        "объяснить",
    }
)

# Части речи, которые могут быть синонимами: наречия и прилагательные.
# «Снова — это заново» — synonym_of, а не is_a (M14).
_SYNONYM_POS = frozenset(
    {"ADVB", "ADV", "ADJF", "ADJS", "COMP"}
)

# Слова-связки, которые могут стоять в правой части объяснения слова.
_SYNONYM_COPULA_WORDS = frozenset(
    {"это", "является", "значит", "есть", "называется"}
)

# Части речи, при которых «X — это Y» объясняет слово, а не мир (M14).
_WORD_DEFINITION_POS = frozenset(
    {"ADVB", "ADV", "ADJF", "ADJS", "COMP", "INFN", "VERB", "PRTF", "PRTS"}
)

# Модальные глаголы, после которых инфинитив вводит рассказ (M12 фаза 5).
_MODAL_LEMMAS = frozenset({"хотеть", "мочь", "собираться", "намереваться"})
# «Сущность должна быть уникальной»: модальная связка + инфинитив «быть»
# + прилагательное. Свойством становится прилагательное, а модальность
# сохраняется в metadata (M27).
_MODAL_PROPERTY_LEMMAS = {
    "должный": "obligation",
    "должен": "obligation",
    "мочь": "possibility",
    "хотеть": "desire",
}
# Вопрос о непонимании: «ты/тебе» + «понять/понятно».
_UNDERSTANDING_LEMMAS = frozenset(
    {"понять", "понимать", "понятный", "понятно"}
)
# M45: «что тебе не понятно?» — запрос объяснения, а не проверка.
_EXPLAIN_FAILURE_RE = re.compile(
    r"\bчто\b[^.!?…]{0,30}\b(?:не\s*понятно|непонятно|не\s*ясно|неясно|"
    r"не\s*понял(?:а|и)?|не\s*разобрал(?:а|и)?)\b"
)
# «Ты понял?», «Тебе всё понятно?», «Всё ли понятно?» — проверка.
_UNDERSTANDING_CHECK_RE = re.compile(
    r"\b(?:ты|вы|тебе|вам)\b[^.!?…]{0,25}"
    r"\b(?:понял|поняла|поняли|понятно)\b"
    r"|^\s*(?:вс[её]\s+)?(?:ли\s+)?понятно\b"
)
_SECOND_PERSON_FORMS = frozenset(
    {
        "ты",
        "тебе",
        "тебя",
        "тобой",
        "твой",
        "твоя",
        "твое",
        "твои",
        "твоего",
        "твоему",
        "твоим",
        "твоей",
        "твою",
        "твоих",
        "твоими",
        "твоем",
    }
)

# Глаголы речи: «хочу рассказать…», «давай я расскажу…» — это начало
# рассказа, а не факт для графа (M13). Не список фраз, а класс глаголов.
_NARRATIVE_VERBS = frozenset(
    {
        "рассказать",
        "рассказывать",
        "описать",
        "описывать",
        "поведать",
        "поделиться",
        "сообщить",
        "говорить",
    }
)

# BUG-009: краткие прилагательные «намерен» и «готов» с инфинитивом:
# «я намерен поговорить», «я готов обсудить». Без инфинитива это
# обычное свойство («Я намерен», «Готов к экзамену»), поэтому форма
# проверяется только вместе с инфинитивом.
_INVITATION_MODAL_ADJECTIVE_FORMS = frozenset(
    {
        "намерен",
        "намерена",
        "намерено",
        "намерены",
        "готов",
        "готова",
        "готово",
        "готовы",
    }
)
# pymorphy2 разбирает «намерена/намерены» как причастие от «намерить»,
# поэтому дополнительно проверяем лемму, если разбор дал прилагательное.
_INVITATION_MODAL_ADJECTIVE_LEMMAS = frozenset({"намеренный", "готовый"})
# Диалоговые глаголы: модальная связка + такой инфинитив — намерение
# поговорить (приглашение), а не факт-действие.
_DIALOGUE_VERBS = frozenset(
    {
        "поговорить",
        "поболтать",
        "побеседовать",
        "пообщаться",
        "потрещать",
        "обсудить",
        "обсуждать",
        "спросить",
        "рассказать",
        "рассказывать",
        "говорить",
        "разговаривать",
    }
)

# Время события (M13): наречия и часы.
_TEMPORAL_ADVERBS = frozenset(
    {
        "сегодня",
        "вчера",
        "завтра",
        "сейчас",
        "утром",
        "днем",
        "вечером",
        "ночью",
        "позавчера",
        "послезавтра",
        "раньше",
        "позже",
        "потом",
    }
)
_CLOCK_RE = re.compile(r"^\d{1,2}(?::\d{2})?$")

# Служебные глаголы вопроса: «Что я делал?», «Где я был?» — они не
# уточняют, какое именно событие искать (M19).
_GENERIC_QUESTION_ACTIONS = frozenset(
    {"быть", "делать", "происходить", "случаться", "случиться"}
)

# Время суток: «в обед», «утром» — часть события, а не объект (M13).
_TIME_OF_DAY = frozenset(
    {"утро", "день", "вечер", "ночь", "обед", "полдень", "полночь"}
)

# Глаголы, которые не описывают событие: связки, модальные, речь,
# называние. Список — это класс служебных глаголов, а не фразы.
# Свойства события: «поел суп» → еда, «зашел в помещение» → место (M19).
_EVENT_FOOD_ACTIONS = frozenset(
    {
        "поесть",
        "есть",
        "съесть",
        "попить",
        "пить",
        "выпить",
        "завтракать",
        "обедать",
        "ужинать",
    }
)
_EVENT_PLACE_ACTIONS = frozenset(
    {
        "зайти",
        "пойти",
        "поехать",
        "прийти",
        "приехать",
        "вернуться",
        "идти",
        "ехать",
        "гулять",
    }
)

_EVENT_EXCLUDED_LEMMAS = (
    frozenset(
        {
            "быть",
            "являться",
            "становиться",
            "стать",
            "называться",
            "звать",
            "называть",
            "хотеть",
            "мочь",
            "собираться",
            "намереваться",
            "уметь",
        }
    )
    | _NARRATIVE_VERBS
    | _ATTRIBUTION_LEMMAS
)


def _normalize_clock(value: str) -> str:
    """«12» → «12:00», «12:30» остаётся как есть (M13)."""
    value = normalize_word(value)
    if ":" in value:
        return value
    if value.isdigit() and 0 <= int(value) <= 23:
        return f"{int(value):02d}:00"
    return value


def _unique_time_parts(parts: list[str]) -> list[str]:
    """Убирает повторы времени, сохраняя порядок (M17).

    «сегодня утром сегодня в 07:00» → «сегодня утром в 07:00», а не
    «Ты проснулся сегодня сегодня».
    """
    seen: set[str] = set()
    unique: list[str] = []
    for part in parts:
        if part and part not in seen:
            seen.add(part)
            unique.append(part)
    return unique


def _strip_terminal(text: str) -> str:
    return _TERMINAL_RE.sub("", text.strip())


def _split_sentences(text: str) -> tuple[str, ...]:
    parts = [part.strip() for part in _SENTENCE_SPLIT_RE.split(text.strip())]
    return tuple(part for part in parts if part)


def _strip_discourse_markers(text: str) -> str:
    """Убирает «смотри/слушай/представь/гляди» в начале предложения (M22)."""
    cleaned: list[str] = []
    for sentence in _split_sentences(text):
        rest = sentence
        while True:
            stripped = _DISCOURSE_MARKER_RE.sub("", rest, count=1).strip()
            if not stripped or stripped == rest:
                break
            rest = stripped
        cleaned.append(rest or sentence)
    return " ".join(cleaned)


def _split_coordinated(sentences: tuple[str, ...]) -> tuple[str, ...]:
    """Делит предложения по сочинительным союзам (M15).

    Это модель-независимый аналог обхода ``conj``: «снова это опять, а
    опять это повторение» → два самостоятельных факта. Союз «и» без
    запятой делится только для двух связочных клауз, чтобы не рвать
    обычные перечисления и глагольные ряды.
    """
    parts: list[str] = []
    for sentence in sentences:
        # M47.2: «я не обзор, я саша» — две клаузы от первого лица.
        # Отрицание в первой не должно гасить имя во второй.
        match = _RETRACTION_CLAUSE_RE.match(sentence.strip())
        pieces = (
            [match.group("left"), sentence.strip()[match.end() :]]
            if match is not None
            else [sentence]
        )
        for piece in pieces:
            for part in _COORDINATION_SPLIT_RE.split(piece):
                part = part.strip()
                if not part:
                    continue
                match = _COPULAR_COORDINATION_RE.match(part)
                if match is None:
                    parts.append(part)
                    continue
                left = match.group("left").strip()
                right = match.group("right").strip()
                if left and right:
                    parts.extend([left, right])
                else:
                    parts.append(part)
    return tuple(parts)


def _split_relative_clauses(
    sentences: tuple[str, ...], morph: Morphology
) -> tuple[str, ...]:
    """«X, который Y» → «X» + «Y» с подставленным антецедентом (M24).

    Придаточное определительное описывает главное существительное, а не
    продолжает именную часть сказуемого. Поэтому «Преподаватель — это
    специалист, который передаёт знания» даёт два факта: «преподаватель
    — это специалист» и «специалист передаёт знания».
    """
    parts: list[str] = []
    for sentence in sentences:
        match = _RELATIVE_CLAUSE_RE.search(sentence)
        if match is None:
            parts.append(sentence)
            continue

        head_text = sentence[: match.start()].strip()
        tail = sentence[match.end() :].strip()
        antecedent = None
        for word in reversed(_WORD_RE.findall(head_text)):
            if morph.pos(word) in {"NOUN", "PROPN"}:
                antecedent = word
                break
        if not head_text or not tail or antecedent is None:
            parts.append(sentence)
            continue

        parts.append(head_text)
        parts.append(f"{antecedent} {tail}")
    return tuple(parts)


def _has_negation(sentence: str) -> bool:
    return bool(_NEGATION_RE.search(" " + sentence + " "))


def _starts_with_bare_question_word(sentence: str) -> bool:
    """«Чего ты перепутал» — вопрос, даже если забыт «?»."""
    words = _WORD_RE.findall(normalize_word(sentence))
    index = 0
    while index < len(words) and words[index] in _BARE_QUESTION_LEAD:
        index += 1
    if index >= len(words) or words[index] not in _BARE_QUESTION_WORDS:
        return False
    if (
        words[index] == "чего"
        and index + 1 < len(words)
        and words[index + 1] in {"то", "это"}
    ):
        return False
    return True


@dataclass(frozen=True)
class _CausalLink:
    """Связь причины и следствия, найденная в дереве UDPipe (M20)."""

    cause: SyntaxToken
    effect: SyntaxToken
    marker_ids: frozenset[int]
    # ``clause`` — причина-клауза (глагол/прилагательное),
    # ``noun`` — «из-за дождя».
    kind: str = "clause"


class PerceptionParser:
    """Главный парсер v0.1: три выхода ADR-002."""

    def __init__(
        self,
        config: Config | None = None,
        *,
        morph: Morphology | None = None,
        syntax: DependencyParser | None = None,
        clock: Callable[[], datetime] | None = None,
        session_meta: object | None = None,
    ) -> None:
        from griga.session.time_provider import SystemTimeProvider

        self.config = config or load_config()
        self.morph = morph or Morphology()
        self.clock = clock or SystemTimeProvider().now
        self.session_meta = session_meta

        if syntax is not None:
            self.syntax = syntax
        elif self.config.perception.use_syntax:
            model_path = Path(self.config.perception.udpipe_model)
            if not model_path.is_absolute():
                model_path = PROJECT_ROOT / model_path
            self.syntax = (
                DependencyParser(str(model_path)) if model_path.exists() else None
            )
        else:
            self.syntax = None

    # --- публичный вход ------------------------------------------------

    def parse(self, text: str, *, source: str = "user") -> ParseResult:
        raw = " ".join(text.replace("\u00a0", " ").split())
        if not raw:
            return ParseResult(text=text, markers=Markers(speech_act=SpeechAct.UNKNOWN))
        raw = _strip_repeated_phrases(raw)
        raw = _strip_meta_phrases(raw)
        raw = _strip_leading_fillers(raw)
        raw = _CONJ_FLIP_RE.sub(" ", raw)

        unknown_words = self._collect_unknown_words(raw)

        # Опечатки исправляем до синтаксиса: «рассказтть» → «рассказать»
        # (M12 фаза 5). Слова, которых нет в словаре, остаются как есть.
        normalized = self.morph.correct_words(raw)
        # «Здарова» корректор может принять за опечатку и испортить
        # приветствие; тогда оставляем исходный текст (M25).
        if (
            self._detect_greeting(_split_sentences(raw)) is not None
            and self._detect_greeting(_split_sentences(normalized)) is None
        ):
            normalized = raw
        # «Смотри, я поел суп» — маркер восприятия, а не команда (M22).
        normalized = _strip_discourse_markers(normalized)

        sentences = _split_sentences(normalized)
        first_tree = (
            self.syntax.parse(sentences[0])
            if self.syntax is not None and sentences
            else None
        )
        markers = self._build_markers(normalized, sentences, first_tree)
        # «Доброе утро» — чистое приветствие: не создаём узлы «утро» и
        # «добрый» (M26). Если в реплике есть ещё факты, разбираем как обычно.
        if (
            markers.speech_act is SpeechAct.GREETING
            and sentences
            and all(self._is_pure_greeting(sentence) for sentence in sentences)
        ):
            greeting_text = markers.greeting or normalized
            return ParseResult(
                text=greeting_text.capitalize(),
                markers=markers,
                unknown_words=unknown_words,
                sentences=(greeting_text,),
                error=None,
            )
        # Придаточные «который …» разбираем отдельно: иначе их слова
        # приклеиваются к именной части главного предложения (M24).
        # M48: «Привет, я саша» — приветствие в той же фразе не должно
        # мешать факту об имени; разбираем остаток после приветствия.
        parse_sentences = self._strip_greeting_prefix(sentences)
        if parse_sentences != sentences:
            first_tree = (
                self.syntax.parse(parse_sentences[0])
                if self.syntax is not None and parse_sentences
                else None
            )
        expanded = _split_relative_clauses(parse_sentences, self.morph)
        # Сочинительные части разбираем как отдельные предложения: так
        # «X — это Y, а Y — это Z» даёт два факта, даже если UDPipe
        # пометил связь как parataxis/cc, а не conj (M15).
        clauses = _split_coordinated(expanded)
        reuse_first_tree = clauses == parse_sentences

        mentions: list[Mention] = []
        statements: list[Statement] = []
        events: list[EventInfo] = []
        # Предыдущее предложение объясняло слово: его продолжения
        # («Это значит…») тоже не факты о мире (M14).
        definition_context = False

        for index, sentence in enumerate(clauses):
            is_question = sentence.rstrip().endswith("?") or (
                _starts_with_bare_question_word(sentence)
            )
            is_definition = self._is_word_definition(sentence)
            is_continuation = definition_context and (
                self._is_definition_continuation(sentence)
            )
            definition_context = is_definition or is_continuation
            # «Хочу рассказать…» и «что тебе не понятно?» — намерения,
            # а не факты: синтаксис не должен писать их в граф.
            intent_only = index == 0 and (
                markers.narrative_start
                or markers.dialogue_invitation
                or markers.explain_failure
                or markers.connection_question
            )

            # «Моё имя Васильев Александр Ильич» — личный факт об имени,
            # а не определение слова «имя» (M22).
            name_statement = self._name_noun_statement(
                sentence,
                is_question,
                self._sentence_polarity(sentence, markers),
            )
            if name_statement is not None:
                mentions.append(name_statement.object)
                if not intent_only:
                    statements.append(name_statement)
                continue

            # Связка через тире обрабатывается до синтаксиса: это структура
            # «X — это Y», «X — часть Y», «X — зелёная».
            dash_mentions, dash_statements = self._parse_dash(
                sentence, markers, is_question
            )
            if dash_statements:
                if is_definition:
                    # Объяснение слова: оставляем только синоним,
                    # остальные связи были бы фактами о мире (M14).
                    dash_statements = [
                        statement
                        for statement in dash_statements
                        if statement.relation is RelationType.SYNONYM
                    ]
                if not dash_statements:
                    continue
                mentions.extend(dash_mentions)
                if not intent_only:
                    statements.extend(dash_statements)
                continue

            if index == 0 and first_tree is not None and reuse_first_tree:
                tree = first_tree
            else:
                tree = (
                    self.syntax.parse(sentence)
                    if self.syntax is not None
                    else None
                )
            if tree is None:
                (
                    sentence_mentions,
                    sentence_statements,
                    sentence_events,
                ) = self._parse_heuristic(sentence, markers, is_question)
            else:
                (
                    sentence_mentions,
                    sentence_statements,
                    sentence_events,
                ) = self._parse_tree(sentence, tree, markers, is_question)

            # «Снова — это наречение…, например, я снова съел яблоко»:
            # объяснение слова не должно порождать событие из примера.
            if is_definition or is_continuation:
                sentence_statements = []
                sentence_events = []

            copula_mentions: list[Mention] = []
            copula_statements: list[Statement] = []
            # «Слово X значит Y» уже разобрано как мета-факт; обычная
            # связка не должна добавлять второй факт про «слово» (M15).
            if _META_MEANING_SENTENCE_RE.match(sentence) is None:
                copula_mentions, copula_statements = self._parse_copula(
                    sentence, markers, is_question
                )
            if not copula_statements and "," in sentence:
                # «Близки, но не совсем, день это промежуток времени»:
                # вводная часть перед последней запятой — не факт.
                tail = sentence.rsplit(",", 1)[-1].strip()
                if tail and tail != sentence:
                    copula_mentions, copula_statements = self._parse_copula(
                        tail, markers, is_question
                    )
            if not copula_statements and "," in sentence:
                # «Утро это время суток, обычно с 4:00 до 12:00»:
                # определение стоит до первой запятой (M13).
                head = sentence.split(",", 1)[0].strip()
                if head and head != sentence:
                    copula_mentions, copula_statements = self._parse_copula(
                        head, markers, is_question
                    )
            if copula_statements:
                # Связка «X это Y» уже разобрана структурно; не дублируем
                # её упрощённым фактом из дерева, если у Y есть
                # прилагательное («оплачиваемое занятие») (M24).
                copula_subjects = {
                    (statement.subject.lemma, statement.relation)
                    for statement in copula_statements
                }
                sentence_statements = [
                    statement
                    for statement in sentence_statements
                    if (statement.subject.lemma, statement.relation)
                    not in copula_subjects
                ]
            mentions.extend(sentence_mentions)
            mentions.extend(copula_mentions)
            # BUG-009: «я намерен с тобой поговорить» — глагол разговора
            # не теряется, хотя реплика не создаёт факт-свойство.
            if index == 0 and markers.dialogue_invitation:
                invitation = self._dialogue_infinitive(sentence, tree)
                if invitation is not None:
                    lemma, form = invitation
                    mentions.append(
                        Mention(
                            lemma=lemma,
                            form=form,
                            pos="INFN",
                            node_type=NodeType.CONCEPT,
                            features={"dialogue_invitation": "true"},
                        )
                    )
            if is_question and markers.definition:
                # Мета-вопрос «что значит…» не должен порождать факт
                # «пользователь съел яблоко» (M15).
                sentence_statements = []
                copula_statements = []
                sentence_events = []
            if not intent_only:
                statements.extend(sentence_statements)
                statements.extend(copula_statements)
                events.extend(sentence_events)

            # «Что такое чёрная дыра?» — термин из прилагательного и
            # существительного ищем как единый концепт (DEBT-211).
            term = self._definition_term(sentence)
            if term is not None:
                mentions.append(term)

        if markers.dialogue_invitation:
            # BUG-009: «намерен/готов» здесь — модальная связка, а не
            # свойство пользователя; узел-свойство не нужен.
            mentions = [
                mention
                for mention in mentions
                if not (
                    mention.node_type is NodeType.PROPERTY
                    and mention.lemma
                    in _INVITATION_MODAL_ADJECTIVE_LEMMAS
                )
            ]
        deduped_statements = self._dedupe_statements(statements)
        # M45: оценка состояния пользователя не становится свойством.
        deduped_statements = [
            statement
            for statement in deduped_statements
            if not (
                statement.relation is RelationType.HAS_PROPERTY
                and statement.subject.node_type
                in {NodeType.USER, NodeType.SELF}
                and statement.object.lemma in _EVALUATIVE_PROPERTIES
            )
        ]
        # «…, в данном случае тебя» — оборот речи, а не факт «человек
        # создаёт случай». Убираем мусорные рёбра вокруг «случай» (M45).
        if re.search(r"\bв\s+данном\s+случае\b", normalize_word(normalized)):
            deduped_statements = [
                statement
                for statement in deduped_statements
                if statement.subject.lemma not in {"случай", "данный"}
                and statement.object.lemma not in {"случай", "данный"}
            ]
        # «…, и это я» может быть отделено сочинительным делением.
        # Возвращаем связь «пользователь — предмет владения» (M45).
        if re.search(r"\bэто\s+я\b", normalize_word(normalized)):
            identity = [
                self._statement(
                    self._user_mention(),
                    RelationType.RELATED_TO,
                    statement.subject,
                    statement.subject.lemma,
                    polarity=Polarity.ASSERTED,
                    is_question=False,
                    sentence=normalized,
                    metadata={"rule": "possession_identity"},
                )
                for statement in deduped_statements
                if statement.metadata.get("rule") == "possession"
                and statement.object.node_type is NodeType.SELF
            ]
            if identity:
                deduped_statements = self._dedupe_statements(
                    [*deduped_statements, *identity]
                )
        if source == "llm":
            # ADR-046: ответ — стиль, а не знание. Мета-действия,
            # события и утверждения от первого лица не становятся рёбрами;
            # «ты» в ответе — пользователь. Свойства остаются: их сверяет
            # Верификатор, иначе «трава красная» пройдёт как факт.
            deduped_statements = self._filter_generated_statements(
                deduped_statements
            )
        elif source == "ingest":
            # ADR-046: автор ingested-текста — не Гриша и не пользователь.
            # «Я бы сказала так…» не должно давать фактов от первого лица.
            # Мета-действия и события ingest оставляет: это факты о мире.
            deduped_statements = self._filter_ingest_statements(
                deduped_statements
            )
        # M48: возраст — личный факт, который нужен и в ingest-ходе
        # («…у меня появилось жильё, в 21 год…»). Добавляем после
        # фильтра первого лица, иначе он бы потерялся.
        if not markers.is_question:
            age_statements = self._age_statements(normalized)
            if age_statements:
                deduped_statements = self._dedupe_statements(
                    [*deduped_statements, *age_statements]
                )
                for age_statement in age_statements:
                    mentions.extend(
                        (age_statement.subject, age_statement.object)
                    )
        (
            events,
            deduped_statements,
            mentions,
            rejected_events,
        ) = self._reject_implausible_events(
            events, deduped_statements, mentions
        )
        if rejected_events:
            # «мелено» вместо «медленно»: слово известно словарю как редкая
            # форма, но событием быть не может. Отдаём его как
            # непонятое, а не пишем в граф (M36).
            # M48: известные служебные слова/классы («предлог») не
            # становятся непонятыми из-за ложной глагольной омонимии.
            unknown_words = tuple(
                dict.fromkeys(
                    (
                        *unknown_words,
                        *(
                            word
                            for word in rejected_events
                            if not self._is_service_lexicon_word(word)
                        ),
                    )
                )
            )
        # «Здарова, <мусор>»: приветствие без явного факта или события
        # не должно тянуть остаток фразы в граф (M25).
        if (
            markers.is_greeting
            and not deduped_statements
            and not events
            and not markers.is_question
        ):
            greeting_text = markers.greeting or normalized
            return ParseResult(
                text=greeting_text.capitalize(),
                markers=markers,
                unknown_words=unknown_words,
                sentences=(greeting_text,),
                error=None,
            )
        error = self._parse_error(raw, markers, deduped_statements)
        return ParseResult(
            text=normalized,
            nodes=tuple(self._dedupe_mentions(mentions)),
            statements=tuple(deduped_statements),
            unknown_words=unknown_words,
            markers=markers,
            sentences=sentences,
            error=error,
            events=tuple(events),
        )

    def _filter_generated_statements(
        self, statements: list[Statement]
    ) -> list[Statement]:
        """Чистит statements из ответа realizer'а (ADR-046).

        Первое лицо проверяется до замены SELF → USER, иначе «ты» тоже
        получило бы ``person="1"``. Второе лицо в ответе — пользователь,
        поэтому SELF-упоминания заменяются на USER.
        """
        kept = [
            statement
            for statement in statements
            if not self._is_generated_meta_action(statement.subject)
            and not self._is_generated_meta_action(statement.object)
            and not (
                statement.label
                and normalize_word(statement.label) in _GENERATED_META_ACTIONS
            )
            and not self._is_event_mention(statement.subject)
            and not self._is_event_mention(statement.object)
            and not self._is_first_person_mention(statement.subject)
        ]
        return [
            replace(
                statement,
                subject=(
                    self._user_mention()
                    if statement.subject.node_type is NodeType.SELF
                    else statement.subject
                ),
                object=(
                    self._user_mention()
                    if statement.object.node_type is NodeType.SELF
                    else statement.object
                ),
            )
            for statement in kept
        ]

    @staticmethod
    def _filter_ingest_statements(
        statements: list[Statement],
    ) -> list[Statement]:
        """Убирает факты от первого лица из ingested-текста (ADR-046).

        Только первое лицо: события и мета-действия ingest — факты о мире.
        """
        return [
            statement
            for statement in statements
            if not PerceptionParser._is_first_person_mention(statement.subject)
        ]

    @staticmethod
    def _is_adjunct_modifier(
        adjective: SyntaxToken, tree: SyntaxTree
    ) -> bool:
        """Прилагательное-определение при существительном в обороте с предлогом."""
        head = tree.token(adjective.head)
        return (
            head is not None
            and head.is_noun
            and head.has_preposition
            and head.deprel in {"obl", "nmod"}
        )

    @staticmethod
    def _is_first_person_mention(mention: Mention) -> bool:
        return str(mention.features.get("person") or "") == "1"

    @staticmethod
    def _is_event_mention(mention: Mention) -> bool:
        return mention.node_type is NodeType.EVENT

    def _is_generated_meta_action(self, mention: Mention) -> bool:
        """Мета-действие («понял», «определил», «удалось») — не факт."""
        action = mention.features.get("action")
        if isinstance(action, str) and action:
            return self.morph.normal_form(action) in _GENERATED_META_ACTIONS
        if mention.node_type is NodeType.EVENT:
            base = mention.lemma.split("_", 1)[0]
            return self.morph.normal_form(base) in _GENERATED_META_ACTIONS
        return False

    # --- маркеры -------------------------------------------------------

    def _build_markers(
        self,
        text: str,
        sentences: tuple[str, ...],
        tree: SyntaxTree | None = None,
    ) -> Markers:
        lowered = normalize_word(text)
        words = _WORD_RE.findall(lowered)

        greeting = self._detect_greeting(sentences)
        is_question = "?" in text or any(
            _starts_with_bare_question_word(sentence)
            for sentence in (sentences or (text,))
        )
        question_word = next(
            (word for word in words if word in _QUESTION_WORDS), None
        )

        emotion = None
        for index, word in enumerate(words):
            label = _EMOTION_LEXICON.get(word)
            if label is None:
                label = _EMOTION_LEXICON.get(self.morph.normal_form(word))
            if label is not None:
                # BUG-003: «супер подробно» — усилитель при наречии или
                # прилагательном, а не эмоция. Самостоятельное «Супер!»
                # остаётся «радостью».
                if (
                    word in _INTENSIFIER_EMOTIONS
                    and index + 1 < len(words)
                    and self.morph.pos(words[index + 1])
                    in _INTENSIFIER_TARGET_POS
                ):
                    continue
                emotion = label
                break

        attribution = self._detect_attribution(sentences)
        modality = next((w for w in words if w in _UNCERTAINTY_WORDS), None)
        has_negation = _has_negation(text)
        correction = any(_CORRECTION_RE.match(sentence) for sentence in sentences)
        command = self._is_command(sentences)
        meta_definition = self._is_meta_definition(
            sentences[0] if sentences else text
        )
        definition = any(
            _DEFINITION_RE.match(sentence) for sentence in sentences
        )
        # «Ты не знаешь, что такое вредная?»: определение может быть
        # встроено в вопрос, а не стоять в его начале. «Что такое» важнее
        # обращения к «ты» (M27).
        if not definition and is_question:
            definition = any(
                _DEFINITION_CUE_RE.search(sentence) for sentence in sentences
            )
        # «Что значит X?» — вопрос об определении, даже если слова
        # идут без «такое» (M15).
        if meta_definition:
            definition = True
            is_question = True
        # «Давай разберём, что такое снова» — это просьба объяснить слово,
        # а не команда что-то сделать. Иначе Гриша отвечает отказом от
        # действий вместо честной границы знания (M14).
        if not definition and command:
            definition = any(
                _DEFINITION_CUE_RE.search(sentence)
                for sentence in sentences
            )
            if definition:
                is_question = True
        narrative_start = self._is_narrative_start(
            sentences[0] if sentences else text, tree
        )
        # BUG-002/M13: «хочу рассказать, как прошёл день» уже размечен как
        # начало рассказа; приглашение к беседе его не перебивает.
        dialogue_invitation = (
            not narrative_start
            and self._is_dialogue_invitation(
                sentences[0] if sentences else text, tree
            )
        )
        explain_failure = bool(is_question) and self._is_explain_failure(
            sentences[0] if sentences else text
        )
        understanding_check = (
            bool(is_question)
            and not explain_failure
            and self._is_understanding_check(
                sentences[0] if sentences else text
            )
        )
        word_definition = any(
            self._is_word_definition(sentence) for sentence in sentences
        )
        belief = any(
            self.morph.normal_form(word) in _BELIEF_LEMMAS
            for word in words
        )
        summarize_context = bool(_SUMMARY_CONTEXT_RE.search(lowered))
        connection_question = bool(is_question) and bool(
            _CONNECTION_QUESTION_RE.search(lowered)
        )
        linguistic_limit = bool(is_question or definition) and any(
            normalize_word(word) in _LINGUISTIC_TERMS
            or self.morph.normal_form(word) in _LINGUISTIC_TERMS
            for word in words
        )
        past_tense = any(
            self.morph.feature(word, "tense") == "past" for word in words
        )
        event_day, event_day_label = find_date_expression(
            text, self.clock()
        )
        why_question = is_question and (
            any(word in {"почему", "отчего", "зачем"} for word in words)
            or "из-за чего" in lowered
            or "из за чего" in lowered
            # BUG-004: «за что ты рад?» — вопрос о причине состояния,
            # а не «что ты…?» (иначе уходит в ANSWER_SELF).
            or re.search(r"\bза\s+что\b", lowered) is not None
        )
        why_kind = None
        if why_question:
            if any(word == "зачем" for word in words):
                # «Зачем?» — вопрос о цели, а не о прошлой причине (M40).
                why_kind = "purpose"
            elif "из-за чего" in lowered or "из за чего" in lowered:
                why_kind = "iz_za"
            else:
                why_kind = "why"
        question_action = None
        if is_question:
            question_action = next(
                (
                    self.morph.normal_form(word)
                    for word in words
                    if self.morph.pos(word) == "VERB"
                    and self.morph.feature(word, "tense") == "past"
                    and self.morph.normal_form(word)
                    not in _GENERIC_QUESTION_ACTIONS
                ),
                None,
            )

        if greeting is not None:
            speech_act = SpeechAct.GREETING
        elif is_question:
            speech_act = SpeechAct.QUESTION
        elif emotion is not None:
            speech_act = SpeechAct.EMOTION
        elif command:
            speech_act = SpeechAct.COMMAND
        elif words:
            speech_act = SpeechAct.STATEMENT
        else:
            speech_act = SpeechAct.UNKNOWN

        return Markers(
            speech_act=speech_act,
            is_question=is_question,
            has_negation=has_negation,
            emotion=emotion,
            attribution=attribution,
            question_word=question_word,
            greeting=greeting,
            modality=modality,
            correction=correction,
            definition=definition,
            narrative_start=narrative_start,
            dialogue_invitation=dialogue_invitation,
            explain_failure=explain_failure,
            understanding_check=understanding_check,
            word_definition=word_definition,
            belief=belief,
            summarize_context=summarize_context,
            linguistic_limit=linguistic_limit,
            past_tense=past_tense,
            event_date=event_day,
            event_date_label=event_day_label,
            question_action=question_action,
            why_question=why_question,
            why_kind=why_kind,
            connection_question=connection_question,
        )

    # --- намерения, выводимые из структуры (M12 фаза 5) ----------------

    def _is_narrative_start(
        self, sentence: str, tree: SyntaxTree | None
    ) -> bool:
        """Начало рассказа, а не факт-событие (M13).

        Два структурных случая, оба только в первом лице:

        - модальный глагол + инфинитив **глагола речи**: «хочу
          рассказать, как прошёл день»;
        - личный глагол речи с придаточным: «давай я расскажу, как
          прошло утро».

        «Собираюсь устроить уборку» сюда не попадает: «устроить» — не
        глагол речи, значит это факт-действие.
        """
        if sentence.strip().endswith("?"):
            return False

        if tree is not None:
            for verb in tree.verbs:
                if verb.feats.get("Person") != "1":
                    continue
                lemma = self.morph.normal_form(verb.form)
                if lemma in _MODAL_LEMMAS:
                    for child in verb.children:
                        if (
                            child.deprel == "xcomp"
                            and child.is_verb
                            and child.feats.get("VerbForm") == "Inf"
                            and self.morph.normal_form(child.form)
                            in _NARRATIVE_VERBS
                        ):
                            return True
                if (
                    lemma in _NARRATIVE_VERBS
                    and verb.feats.get("VerbForm") == "Fin"
                ):
                    if any(
                        child.deprel in {"ccomp", "advcl", "xcomp"}
                        for child in verb.children
                    ):
                        return True
                    # «Расскажу о поездке», «Поведаю, как всё было»:
                    # глагол речи с «как/о» — начало рассказа (M22).
                    if any(
                        child.form.lower() in {"как", "о", "об", "про"}
                        or child.deprel == "mark"
                        for child in verb.children
                    ):
                        return True
                    # Предлог может быть ребёнком существительного
                    # («расскажу [о поездке]»), поэтому смотрим слова.
                    if any(
                        normalize_word(word) in {"как", "о", "об", "про"}
                        for word in _WORD_RE.findall(sentence)
                    ):
                        return True
            return False

        words = _WORD_RE.findall(sentence)
        for index, word in enumerate(words):
            if self.morph.feature(word, "person") != "1per":
                continue
            lemma = self.morph.normal_form(word)
            if lemma in _MODAL_LEMMAS:
                for following in words[index + 1 :]:
                    pos = self.morph.pos(following)
                    if pos == "INFN":
                        return (
                            self.morph.normal_form(following)
                            in _NARRATIVE_VERBS
                        )
                    if pos in {"NOUN", "ADJF"}:
                        break
            if lemma in _NARRATIVE_VERBS and self.morph.pos(word) == "VERB":
                rest = words[index + 1 :]
                if any(self.morph.pos(item) == "VERB" for item in rest):
                    return True
                # «Расскажу о поездке», «Поведаю, как всё было» (M22).
                if any(
                    normalize_word(item) in {"как", "о", "об", "про"}
                    for item in rest
                ):
                    return True
        return False

    def _is_dialogue_invitation(
        self, sentence: str, tree: SyntaxTree | None
    ) -> bool:
        """«Я намерен / собираюсь / хочу / готов поговорить» (BUG-009).

        Модальная связка (краткое прилагательное «намерен/готов», глагол
        «хотеть» или возвратный «собираться») + диалоговый инфинитив в
        первом лице — намерение поговорить, а не факт-свойство
        «пользователь намеренный».

        Инвариант M13 сохраняется: «Собираюсь устроить уборку» — не
        диалоговый глагол, поэтому остаётся фактом-действием, а не
        приглашением и не narrative_start.
        """
        return self._dialogue_infinitive(sentence, tree) is not None

    def _dialogue_infinitive(
        self, sentence: str, tree: SyntaxTree | None
    ) -> tuple[str, str] | None:
        """Возвращает ``(лемма, форма)`` диалогового инфинитива (BUG-009)."""
        stripped = sentence.strip()
        if stripped.endswith("?"):
            return None
        words = _WORD_RE.findall(stripped)
        if not words:
            return None
        explicit_first = any(
            normalize_word(word) in {"я", "мы"} for word in words
        )

        if tree is not None:
            for token in tree.tokens:
                if not self._is_invitation_modal(token, explicit_first):
                    continue
                for child in token.children:
                    if (
                        child.feats.get("VerbForm") == "Inf"
                        or self.morph.pos(child.form) == "INFN"
                    ):
                        lemma = self.morph.normal_form(child.form)
                        if lemma in _DIALOGUE_VERBS:
                            return (lemma, child.form.lower())
                # Инфинитив может быть не прямым ребёнком (например,
                # разорван обстоятельством): ищем зависимый xcomp/inf.
                for child in tree.tokens:
                    if child.head != token.id:
                        continue
                    if self.morph.pos(child.form) != "INFN":
                        continue
                    lemma = self.morph.normal_form(child.form)
                    if lemma in _DIALOGUE_VERBS:
                        return (lemma, child.form.lower())
            return None

        modal_index: int | None = None
        for index, word in enumerate(words):
            norm = normalize_word(word)
            lemma = self.morph.normal_form(word)
            if norm in _INVITATION_MODAL_ADJECTIVE_FORMS:
                modal_index = index
                continue
            if (
                self.morph.pos(word) == "VERB"
                and lemma in _MODAL_LEMMAS
                and (
                    self.morph.feature(word, "person") == "1per"
                    or explicit_first
                )
            ):
                modal_index = index
        if modal_index is None:
            return None
        for word in words[modal_index + 1 :]:
            if self.morph.pos(word) != "INFN":
                continue
            lemma = self.morph.normal_form(word)
            if lemma in _DIALOGUE_VERBS:
                return (lemma, word.lower())
        return None

    def _is_invitation_modal(
        self, token: SyntaxToken, explicit_first: bool
    ) -> bool:
        """Модальная связка намерения в первом лице (BUG-009)."""
        norm = normalize_word(token.form)
        lemma = self.morph.normal_form(token.form)
        if token.is_adjective and (
            norm in _INVITATION_MODAL_ADJECTIVE_FORMS
            or lemma in _INVITATION_MODAL_ADJECTIVE_LEMMAS
        ):
            return True
        if token.is_verb and lemma in _MODAL_LEMMAS:
            return token.feats.get("Person") == "1" or explicit_first
        return False

    def _is_explain_failure(self, sentence: str) -> bool:
        """«Что тебе не понятно?» — вопрос о непонимании (M12 фаза 5).

        M45: «Ты понял?» и «Тебе всё понятно?» — не тот же вопрос, а
        проверка понимания. Их разбирает :meth:`_is_understanding_check`.
        """
        return bool(_EXPLAIN_FAILURE_RE.search(normalize_word(sentence)))

    def _is_understanding_check(self, sentence: str) -> bool:
        """«Ты понял?», «Тебе всё понятно?» — проверка понимания (M45)."""
        return bool(
            _UNDERSTANDING_CHECK_RE.search(normalize_word(sentence))
        )

    def _is_word_definition(self, sentence: str) -> bool:
        """«Снова — это заново»: объяснение слова, а не факт о мире (M14).

        Признак структурный: слева от связки стоит наречие,
        прилагательное, инфинитив или глагол. Существительное слева —
        обычное определение («Трава — это растение»), его не трогаем.
        """
        body = _strip_terminal(sentence)
        match = _DEFINITION_HEAD_RE.match(body)
        if match is None:
            match = _DASH_RE.match(body)
        if match is None:
            return False

        words = _WORD_RE.findall(match.group("left"))
        if not words:
            return False
        return all(
            self.morph.pos(word) in _WORD_DEFINITION_POS for word in words
        )

    def _is_definition_continuation(self, sentence: str) -> bool:
        """Предложение продолжает объяснение слова («Это значит…»)."""
        return bool(_DEFINITION_CONTINUATION_RE.match(sentence))

    def _is_meta_definition(self, sentence: str) -> bool:
        """«Что значит X?» / «Что означает X?» — вопрос об определении."""
        match = _META_DEFINITION_RE.match(sentence.strip())
        if match is None:
            return False
        word = normalize_word(match.group("verb"))
        return (
            word in _META_MEANING_FORMS
            or self.morph.normal_form(word) in _META_MEANING_LEMMAS
        )

    def _collect_unknown_words(self, text: str) -> tuple[str, ...]:
        """Слова вне словаря pymorphy2, которые не являются опечатками.

        Они не мешают разбору (если факт собрался), но полезно знать,
        что именно в реплике осталось непонятым.
        """
        unknown: list[str] = []
        seen: set[str] = set()
        for word in _WORD_RE.findall(text):
            if len(word) < 2:
                continue
            if word.casefold() in _FILLER_WORDS:
                continue
            if self.morph.word_is_known(word):
                continue
            if self.morph.correct_typo(word) is not None:
                continue
            key = word.casefold()
            if key in seen:
                continue
            seen.add(key)
            unknown.append(word)
        return tuple(unknown)

    def _parse_error(
        self,
        raw_text: str,
        markers: Markers,
        statements: tuple[Statement, ...],
    ) -> ParseError | None:
        """Возвращает причину, по которой реплика не дала факта."""
        if statements:
            return None
        if (
            markers.is_greeting
            or markers.emotion is not None
            or markers.speech_act is SpeechAct.COMMAND
            or markers.speech_act is SpeechAct.UNKNOWN
            or markers.narrative_start
            or markers.explain_failure
            or markers.connection_question
        ):
            return None

        if markers.word_definition:
            # Честная граница: фразу-объяснение слова не записываем.
            return ParseError(
                reason="definition_unparsed", raw_text=raw_text
            )

        if markers.definition:
            # «Что значит…» без распознаваемого слова-термина: честно
            # просим уточнить, о каком слове речь (M15).
            if not any(
                self._definition_term(sentence)
                for sentence in _split_sentences(raw_text)
            ):
                return ParseError(
                    reason="definition_unclear", raw_text=raw_text
                )
            return None

        for word in _WORD_RE.findall(raw_text):
            if self.morph.word_is_known(word):
                continue
            if self.morph.correct_typo(word) is not None:
                continue
            return ParseError(
                reason="unknown_word",
                raw_text=raw_text,
                word=word,
            )
        return ParseError(reason="no_fact", raw_text=raw_text)

    def _detect_greeting(self, sentences: tuple[str, ...]) -> str | None:
        if not sentences:
            return None
        words = _WORD_RE.findall(normalize_word(sentences[0]))
        for greeting in _GREETINGS:
            parts = _WORD_RE.findall(greeting)
            if not parts:
                continue
            for start in range(len(words) - len(parts) + 1):
                if words[start : start + len(parts)] != parts:
                    continue
                # «Снова привет»: перед приветствием могут стоять только
                # наречия и частицы (M14).
                if all(
                    self.morph.pos(word) in _GREETING_PREFIX_POS
                    for word in words[:start]
                ):
                    return greeting
                break
        return None

    def _is_pure_greeting(self, sentence: str) -> bool:
        """«Доброе утро» — только приветствие, а не факт «утро доброе».

        Если вся реплика состоит из приветствия и допустимых частиц
        перед ним, синтаксис не должен создавать узлы (M26).
        """
        words = _WORD_RE.findall(normalize_word(sentence))
        if not words:
            return False
        for greeting in _GREETINGS:
            parts = _WORD_RE.findall(greeting)
            if not parts:
                continue
            if words == parts:
                return True
            if (
                len(words) > len(parts)
                and words[-len(parts) :] == parts
                and all(
                    self.morph.pos(word) in _GREETING_PREFIX_POS
                    for word in words[: -len(parts)]
                )
            ):
                return True
        return False

    def _strip_greeting_prefix(
        self, sentences: tuple[str, ...]
    ) -> tuple[str, ...]:
        """«Привет, я саша» → («я саша»,): приветствие не мешает разбору."""
        if not sentences:
            return sentences
        first = sentences[0]
        greeting = self._detect_greeting((first,))
        if greeting is None:
            return sentences
        match = re.search(
            rf"(?<![А-Яа-яЁёA-Za-z]){re.escape(greeting)}"
            r"(?![А-Яа-яЁёA-Za-z])",
            first,
            re.IGNORECASE,
        )
        if match is None:
            return sentences
        prefix_words = _WORD_RE.findall(first[: match.start()])
        if any(
            self.morph.pos(word) not in _GREETING_PREFIX_POS
            for word in prefix_words
        ):
            return sentences
        rest = first[match.end() :].lstrip(" \t,;:—–-!.")
        if not rest.strip():
            return sentences
        return (rest,) + tuple(sentences[1:])

    def _age_statements(self, text: str) -> list[Statement]:
        """«Мне 21 год» / «в 21 год» → пользователь — возраст — 21 (M48)."""
        normalized = normalize_word(text)
        match = _AGE_RE.search(normalized)
        if match is None:
            return []
        age = int(match.group(1))
        if not 1 <= age <= 120:
            return []
        value = str(age)
        user = self._user_mention()
        age_mention = Mention(
            lemma=value,
            form=value,
            pos="NUM",
            node_type=NodeType.CONCEPT,
            features={"age": "true"},
        )
        return [
            self._statement(
                user,
                RelationType.RELATED_TO,
                age_mention,
                "возраст",
                polarity=Polarity.ASSERTED,
                is_question=False,
                sentence=text,
                metadata={"rule": "age", "count": value},
            )
        ]

    def _detect_attribution(self, sentences: tuple[str, ...]) -> str | None:
        for sentence in sentences:
            words = _WORD_RE.findall(sentence)
            for index, word in enumerate(words[:-1]):
                if self.morph.normal_form(word) in _ATTRIBUTION_LEMMAS:
                    for candidate in reversed(words[:index]):
                        if self.morph.pos(candidate) == "NOUN":
                            return candidate
                    break
        return None

    def _is_command(self, sentences: tuple[str, ...]) -> bool:
        if not sentences:
            return False
        first_word = _WORD_RE.findall(sentences[0])
        if not first_word:
            return False
        return self.morph.is_imperative(first_word[0])

    # --- построение утверждений ---------------------------------------

    def _polarity(
        self, negated: bool, markers: Markers, sentence: str
    ) -> Polarity:
        if negated:
            return Polarity.NEGATED
        words = set(_WORD_RE.findall(normalize_word(sentence)))
        if words & _UNCERTAINTY_WORDS:
            return Polarity.UNSURE
        return Polarity.ASSERTED

    def _sentence_polarity(
        self, sentence: str, markers: Markers
    ) -> Polarity:
        """Отрицание, но не «Нет, …» — это коррекция, а не отказ от факта."""
        correction = bool(_CORRECTION_RE.match(sentence.strip()))
        return self._polarity(
            _has_negation(sentence) and not correction,
            markers,
            sentence,
        )

    @staticmethod
    def _adjective_negated(adjective, markers: Markers) -> bool:
        """«Нет, яблоко сухое» — коррекция, а не «яблоко не сухое».

        UDPipe может прицепить вводное «Нет» к прилагательному-сказуемому.
        Если из отрицающих частиц есть только «нет», это маркер коррекции.
        """
        if not adjective.negated:
            return False
        if not markers.correction:
            return True
        negating = {
            child.form.lower()
            for child in adjective.children
            if child.form.lower() in {"не", "нет", "ни"}
        }
        return bool(negating & {"не", "ни"})

    def _confidence(
        self, polarity: Polarity, is_question: bool
    ) -> float:
        if is_question:
            return 0.3
        if polarity is Polarity.NEGATED:
            return 0.35
        if polarity is Polarity.UNSURE:
            return 0.4
        return 0.55

    def _statement(
        self,
        subject: Mention,
        relation: RelationType,
        obj: Mention,
        label: str,
        *,
        polarity: Polarity,
        is_question: bool,
        sentence: str,
        metadata: dict[str, Any] | None = None,
        retraction: bool = False,
    ) -> Statement:
        statement_metadata = {
            "parser": "udpipe" if self.syntax else "heuristic"
        }
        if metadata:
            statement_metadata.update(metadata)
        # BUG-014: владение из DeepParser и базового разбора получает
        # онтологический вид «иметь» и не считается слабым.
        if (
            relation is RelationType.RELATED_TO
            and statement_metadata.get("rule") == "possession"
            and "weak" not in statement_metadata
        ):
            statement_metadata["kind"] = _ONTOLOGY_KIND_HAVE
            statement_metadata["weak"] = False
        return Statement(
            subject=subject,
            relation=relation,
            object=obj,
            label=label,
            polarity=polarity,
            confidence=self._confidence(polarity, is_question),
            is_question=is_question,
            source_text=sentence,
            metadata=statement_metadata,
            correction=bool(_CORRECTION_RE.match(sentence.strip())),
            retraction=retraction,
        )

    @staticmethod
    def _verb_ontology_metadata(
        lemma: str, preposition: str | None, case: str | None
    ) -> dict[str, Any]:
        """BUG-014: вид связи по глаголу, предлогу и падежу.

        Возвращает ``kind`` из закрытой онтологии типовых конструкций.
        Нераспознанный паттерн остаётся ``RELATED_TO``, но получает
        ``weak=True``: BUG-012 не должен тащить его в контекст ответа и в
        зародыши активации.
        """
        normalized_lemma = normalize_word(lemma)
        prep = normalize_word(preposition) if preposition else None
        normalized_case = (case or "").casefold()
        accusative = not normalized_case or normalized_case in _ACCUSATIVE_CASES
        locative = not normalized_case or normalized_case in _LOCATIVE_CASES
        kind: str | None = None
        if prep in _ONTOLOGY_LOCATIVE_PREPOSITIONS:
            if locative:
                if normalized_lemma in _ONTOLOGY_LIVE_VERBS:
                    kind = _ONTOLOGY_KIND_LIVE
                elif normalized_lemma in _ONTOLOGY_WORK_VERBS:
                    kind = _ONTOLOGY_KIND_WORK
                elif normalized_lemma in _ONTOLOGY_BE_VERBS:
                    kind = _ONTOLOGY_KIND_LOCATED
            if kind is None and accusative:
                if normalized_lemma in _ONTOLOGY_ARRIVAL_VERBS:
                    kind = _ONTOLOGY_KIND_ARRIVE
                elif normalized_lemma in _ONTOLOGY_VISIT_VERBS:
                    kind = _ONTOLOGY_KIND_VISIT
        elif prep is None and normalized_lemma in _ONTOLOGY_LIKE_VERBS:
            kind = _ONTOLOGY_KIND_LIKE
        if kind is None:
            return {"kind": _ONTOLOGY_KIND_GENERIC, "weak": True}
        return {"kind": kind, "weak": False}

    def _verb_relation(
        self,
        lemma: str,
        preposition: str | None,
        case: str | None = None,
    ) -> tuple[RelationType, str, bool, dict[str, Any]]:
        """Возвращает (тип, метка, менять_ли_местами, metadata).

        ``менять_ли_местами``: true для «Y состоит из X» / «Y содержит X»,
        где частью является объект, а не субъект.

        BUG-014: ``RELATED_TO`` больше не catch-all. Для типовых
        глагольно-предложных паттернов в metadata кладётся ``kind`` из
        онтологии и ``weak=False``; для остальных — ``weak=True``.
        Тип связи остаётся ``RELATED_TO``, чтобы не менять перечисление
        ``RelationType`` и существующую схему хранения.
        """
        if lemma in _COPULA_LEMMAS:
            return RelationType.IS_A, "это", False, {}
        if lemma in {"включать", "включить"}:
            return RelationType.INCLUDES, "включает", False, {}
        if lemma in {"исключать", "исключить"}:
            return RelationType.EXCLUDES, "исключает", False, {}
        if lemma == "состоять" and preposition == "из":
            return RelationType.PART_OF, "часть", True, {}
        if lemma in _CONTAINER_LEMMAS:
            return RelationType.PART_OF, "часть", True, {}
        if lemma == "входить" and preposition == "в":
            return RelationType.PART_OF, "часть", False, {}
        metadata = self._verb_ontology_metadata(lemma, preposition, case)
        if preposition:
            return (
                RelationType.RELATED_TO,
                f"{lemma}_{preposition}",
                False,
                metadata,
            )
        return RelationType.RELATED_TO, lemma, False, metadata

    # --- личные факты и местоимения (DEBT-207) ------------------------

    @staticmethod
    def _is_first_person(token: SyntaxToken) -> bool:
        # UDPipe тегирует «мой» то как PRON, то как DET, поэтому форму
        # проверяем до части речи.
        if normalize_word(token.form) in _FIRST_PERSON_FORMS:
            return True
        if not token.is_pronoun:
            return False
        return token.feats.get("Person") == "1"

    def _is_first_person_word(self, word: str) -> bool:
        if normalize_word(word) in _FIRST_PERSON_FORMS:
            return True
        return (
            self.morph.is_pronoun(word)
            and self.morph.feature(word, "person") == "1per"
        )

    @staticmethod
    def _is_second_person(token: SyntaxToken) -> bool:
        if normalize_word(token.form) in _SECOND_PERSON_FORMS:
            return True
        return token.is_pronoun and token.feats.get("Person") == "2"

    def _is_second_person_word(self, word: str) -> bool:
        if normalize_word(word) in _SECOND_PERSON_FORMS:
            return True
        return (
            self.morph.is_pronoun(word)
            and self.morph.feature(word, "person") == "2per"
        )

    @staticmethod
    def _user_mention() -> Mention:
        """«Я/меня/мне» — центр личного подграфа, тип user (M14).

        Раньше это был концепт ``пользователь``: рядом с узлом-владельцем
        появлялся дубль, и факты висели на нём.
        """
        return Mention(
            lemma=USER_LEMMA,
            form="я",
            pos="PRON",
            node_type=NodeType.USER,
            features={"person": "1"},
        )

    @staticmethod
    def _self_mention() -> Mention:
        """«Ты/тебе/тебя» — сам Гриша, отдельный узел типа self (M13)."""
        return Mention(
            lemma=SELF_LEMMA,
            form="ты",
            pos="PRON",
            node_type=NodeType.SELF,
            features={"person": "2"},
        )

    @staticmethod
    def _event_mention(event: EventInfo) -> Mention:
        """Узел события с уникальным именем: ``поел_2026-12-02`` (M19).

        Дата входит в имя, чтобы события разных дней не перезаписывали
        друг друга. Время и дата также лежат в метаданных узла.
        """
        name = event.name or event.action_form
        if event.name is None and event.date:
            name = f"{name}_{event.date}"
            clock = re.search(r"\b(\d{1,2}:\d{2})\b", event.time or "")
            if clock is not None:
                name = f"{name}_{clock.group(1)}"

        features = {
            "action": event.action,
            "action_form": event.action_form,
        }
        if event.date:
            features["date"] = event.date
        if event.date_label:
            features["date_label"] = event.date_label
        if event.preposition:
            features["preposition"] = event.preposition
        if event.phrase:
            features["phrase"] = event.phrase
        features.update(PerceptionParser._event_time_metadata(event))
        return Mention(
            lemma=name,
            form=event.action_form,
            pos="VERB",
            node_type=NodeType.EVENT,
            features=features,
        )

    @staticmethod
    def _event_time_metadata(event: EventInfo) -> dict[str, str]:
        """Время суток или часы события, без относительной даты (M19)."""
        text = event.time or ""
        metadata: dict[str, str] = {}
        clock = re.search(r"\b(\d{1,2}:\d{2})\b", text)
        if clock is not None:
            metadata["time"] = clock.group(1)
            return metadata

        remainder = " ".join(
            word
            for word in normalize_word(text).split()
            if word not in RELATIVE_DAYS
        )
        if remainder:
            metadata["time"] = remainder
        return metadata

    def _preposition_before(
        self,
        analyzed: list[tuple[str, str, Mention | None]],
        index: int,
    ) -> str | None:
        if index > 0 and self.morph.is_preposition(analyzed[index - 1][0]):
            return normalize_word(analyzed[index - 1][0])
        return None

    def _best_event_object_pair(
        self,
        items: list[tuple[Mention, str | None]],
    ) -> tuple[Mention, str | None] | None:
        """Объект события и его предлог (M25)."""
        best: tuple[Mention, str | None] | None = None
        best_score = -1
        for mention, preposition in items:
            if preposition == "по" and mention.lemma in PATH_NOUNS:
                continue
            score = (
                2 if preposition in DESTINATION_PREPOSITIONS else 1
            )
            if score >= best_score:
                best = (mention, preposition)
                best_score = score
        return best

    def _best_event_object(
        self,
        items: list[tuple[Mention, str | None]],
    ) -> Mention | None:
        """Объект события: предпочитаем место, а не «по пути» (M19)."""
        pair = self._best_event_object_pair(items)
        return pair[0] if pair is not None else None

    # --- причинно-следственные связи (M20) ----------------------------

    def _subtree_tokens(self, token: SyntaxToken) -> list[SyntaxToken]:
        result = [token]
        for child in token.children:
            result.extend(self._subtree_tokens(child))
        return result

    def _causal_tree(self, tree: SyntaxTree) -> _CausalLink | None:
        """Ищет «потому что / так как / поскольку / из-за» в дереве (M20)."""
        for token in tree.tokens:
            if token.deprel != "mark":
                continue
            form = normalize_word(token.form)
            if form not in {"потому", "поскольку", "так"}:
                continue
            # «так» — причинный маркер только вместе с «как»: «так как».
            if form == "так" and not any(
                child.deprel == "fixed"
                and normalize_word(child.form) == "как"
                for child in token.children
            ):
                continue
            cause = tree.token(token.head)
            if cause is None or cause.deprel not in {"advcl", "conj"}:
                continue
            effect = tree.token(cause.head)
            if effect is None or not effect.is_verb:
                continue
            marker_ids = {token.id}
            for child in token.children:
                if child.deprel == "fixed":
                    marker_ids.add(child.id)
                    marker_ids.update(item.id for item in child.children)
            for item in self._subtree_tokens(cause):
                if normalize_word(item.form) in {"из-за", "того"}:
                    marker_ids.add(item.id)
            return _CausalLink(
                cause=cause,
                effect=effect,
                marker_ids=frozenset(marker_ids),
                kind="clause",
            )

        # «… из-за дождя»: причина — существительное при предлоге.
        for token in tree.tokens:
            if token.upos != "ADP":
                continue
            if normalize_word(token.form) != "из-за":
                continue
            cause = tree.token(token.head)
            if cause is None:
                continue

            # «…, из-за того что комиссар не подписал справку»:
            # «того» — местоимение, а причина — целая клауза.
            if normalize_word(cause.form) in {"того", "то"}:
                verb = tree.token(cause.head)
                if verb is not None and verb.is_verb:
                    marker_ids = {token.id, cause.id}
                    for child in verb.children:
                        if (
                            child.deprel == "mark"
                            and normalize_word(child.form) == "что"
                        ):
                            marker_ids.add(child.id)
                    effect = tree.token(verb.head)
                    if effect is not None and effect.is_verb:
                        return _CausalLink(
                            cause=verb,
                            effect=effect,
                            marker_ids=frozenset(marker_ids),
                            kind="clause",
                        )
                continue

            effect = tree.token(cause.head)
            if effect is None or not effect.is_verb:
                continue
            return _CausalLink(
                cause=cause,
                effect=effect,
                marker_ids=frozenset({token.id}),
                kind="noun",
            )
        return None

    @staticmethod
    def _second_person_word(word: str) -> str:
        """«мне» → «тебе», остальные слова сохраняют исходную форму."""
        return _FIRST_TO_SECOND.get(normalize_word(word), word)

    def _clause_phrase(
        self,
        tokens: list[SyntaxToken],
        marker_ids: frozenset[int],
    ) -> str:
        """Фраза причины в порядке слов, от второго лица (M20)."""
        parts: list[str] = []
        for token in sorted(tokens, key=lambda item: item.id):
            if token.id in marker_ids or token.upos == "PUNCT":
                continue
            word = normalize_word(token.form)
            if (
                word in _CAUSAL_MARKER_WORDS
                and token.deprel in {"mark", "fixed", "case"}
            ):
                continue
            if word:
                parts.append(self._second_person_word(token.form))
        return " ".join(parts).strip(" ,;:—-")

    def _clause_event_name(self, phrase: str, date: str | None) -> str:
        words = [
            normalize_word(word) for word in _WORD_RE.findall(phrase)
        ][:6]
        slug = "_".join(words) or "причина"
        if date:
            slug = f"{slug}_{date}"
        return slug

    def _object_pairs(
        self,
        verb: SyntaxToken,
        tree: SyntaxTree,
    ) -> list[tuple[Mention, str | None]]:
        pairs: list[tuple[Mention, str | None]] = []
        tokens = tree.objects_of(verb) + tree.prepositional_objects_of(verb)
        for token in tokens:
            mention = self._mention(token)
            if mention is not None:
                pairs.append((mention, token.preposition))
        return pairs

    def _event_mention_for_verb(
        self,
        verb: SyntaxToken,
        tree: SyntaxTree,
        sentence: str,
    ) -> tuple[Mention | None, list[Mention], list[Statement]]:
        subject = self._subject_mention(tree.subject_of(verb))
        if subject is None:
            subject = self._inherited_subject(verb, tree)
        if subject is None:
            return None, [], []
        pair = self._best_event_object_pair(
            self._object_pairs(verb, tree)
        )
        obj = pair[0] if pair is not None else None
        preposition = pair[1] if pair is not None else None
        time = self._event_time_tree(verb, tree)
        date, date_label = event_date(time, self.clock())
        event = EventInfo(
            action=self.morph.normal_form(verb.form),
            action_form=normalize_word(verb.form),
            object=obj.lemma if obj is not None else None,
            object_form=obj.form if obj is not None else None,
            preposition=preposition,
            time=time,
            date=date,
            date_label=date_label,
        )
        event_mentions, event_statements = self._event_statements(
            subject,
            event,
            obj,
            polarity=Polarity.ASSERTED,
            sentence=sentence,
        )
        return event_mentions[0], event_mentions, event_statements

    def _causal_tree_statements(
        self,
        tree: SyntaxTree,
        sentence: str,
        mentions: list[Mention],
        statements: list[Statement],
        event_mentions: dict[int, Mention],
    ) -> None:
        """Добавляет узел причины и ребро CAUSES (M20)."""
        link = self._causal_tree(tree)
        if link is None:
            return

        effect_mention = event_mentions.get(link.effect.id)
        if effect_mention is None:
            (
                effect_mention,
                extra_mentions,
                extra_statements,
            ) = self._event_mention_for_verb(link.effect, tree, sentence)
            if effect_mention is None:
                return
            mentions.extend(extra_mentions)
            statements.extend(extra_statements)

        if link.kind == "noun":
            phrase = self.morph.normal_form(link.cause.form)
            date, date_label = event_date(
                self._event_time_tree(link.effect, tree), self.clock()
            )
            cause = EventInfo(
                action=phrase,
                action_form=normalize_word(link.cause.form),
                date=date,
                date_label=date_label,
                phrase=phrase,
                name=self._clause_event_name(phrase, date),
            )
            cause_mention = self._event_mention(cause)
            mentions.append(cause_mention)
        else:
            cause_token = link.cause
            phrase = self._clause_phrase(
                self._subtree_tokens(cause_token), link.marker_ids
            )
            if not phrase:
                return
            cause_time = self._event_time_tree(cause_token, tree)
            date, date_label = event_date(
                cause_time or self._event_time_tree(link.effect, tree),
                self.clock(),
            )
            cause = EventInfo(
                action=self.morph.normal_form(cause_token.form),
                action_form=normalize_word(cause_token.form),
                time=cause_time,
                date=date,
                date_label=date_label,
                phrase=phrase,
                name=self._clause_event_name(phrase, date),
            )

            subject = None
            if cause_token.is_verb and not cause_token.negated:
                subject = self._subject_mention(
                    tree.subject_of(cause_token)
                )
                if subject is None:
                    subject = self._inherited_subject(cause_token, tree)

            if subject is not None:
                pair = self._best_event_object_pair(
                    self._object_pairs(cause_token, tree)
                )
                obj = pair[0] if pair is not None else None
                cause = replace(
                    cause,
                    object=obj.lemma if obj is not None else None,
                    object_form=obj.form if obj is not None else None,
                    preposition=pair[1] if pair is not None else None,
                )
                cause_mentions, cause_statements = self._event_statements(
                    subject,
                    cause,
                    obj,
                    polarity=Polarity.ASSERTED,
                    sentence=sentence,
                )
                mentions.extend(cause_mentions)
                statements.extend(cause_statements)
                cause_mention = cause_mentions[0]
            else:
                cause_mention = self._event_mention(cause)
                mentions.append(cause_mention)

        statements.append(
            self._statement(
                cause_mention,
                RelationType.CAUSES,
                effect_mention,
                RelationType.CAUSES.label_ru,
                polarity=Polarity.ASSERTED,
                is_question=False,
                sentence=sentence,
            )
        )

    def _event_time_tree(
        self, verb: SyntaxToken, tree: SyntaxTree
    ) -> str | None:
        """Время события из синтаксиса: «сегодня», «в 12», «в обед»."""
        parts: list[str] = []
        for token in tree.tokens:
            if (
                token.upos == "ADV"
                and normalize_word(token.form) in _TEMPORAL_ADVERBS
            ):
                parts.append(normalize_word(token.form))

        clock: str | None = None
        for token in tree.tokens:
            if token.upos != "NUM":
                continue
            if token.head == verb.id:
                clock = _normalize_clock(token.form)
                break
            head = tree.token(token.head)
            if (
                head is not None
                and head.upos == "ADP"
                and head.head == verb.id
            ):
                clock = _normalize_clock(token.form)
                break
        if clock:
            parts.append(f"в {clock}")

        if not parts:
            for token in tree.tokens:
                if token.upos != "NOUN":
                    continue
                if self.morph.normal_form(token.form) not in _TIME_OF_DAY:
                    continue
                head = tree.token(token.head)
                if (
                    head is not None
                    and head.upos == "ADP"
                    and head.head == verb.id
                ):
                    parts.append(
                        f"{normalize_word(head.form)} "
                        f"{normalize_word(token.form)}"
                    )
                    break

        return " ".join(_unique_time_parts(parts)) or None

    def _event_time_words(
        self,
        words: list[str],
        verb_index: int,
        sentence: str | None = None,
    ) -> str | None:
        """Время события без синтаксиса (M13)."""
        parts: list[str] = []
        for word in words:
            if normalize_word(word) in _TEMPORAL_ADVERBS:
                parts.append(normalize_word(word))

        clock: str | None = None
        if sentence is not None:
            match = re.search(
                r"(?<![А-Яа-яЁёA-Za-z])в\s+(\d{1,2}(?::\d{2})?)"
                r"(?![\d:])",
                sentence,
                re.IGNORECASE,
            )
            if match is not None:
                clock = _normalize_clock(match.group(1))
        if clock:
            parts.append(f"в {clock}")

        if not parts:
            for index in range(verb_index + 1, len(words)):
                word = normalize_word(words[index])
                if (
                    word in _TIME_OF_DAY
                    and index > 0
                    and normalize_word(words[index - 1]) == "в"
                ):
                    parts.append(f"в {word}")
                    break

        return " ".join(_unique_time_parts(parts)) or None

    @staticmethod
    def _event_object_label(action: str) -> str:
        """Семантическая метка свойства события (M19)."""
        if action in _EVENT_FOOD_ACTIONS:
            return EVENT_FOOD_LABEL
        if action in _EVENT_PLACE_ACTIONS:
            return EVENT_PLACE_LABEL
        return EVENT_OBJECT_LABEL

    def _event_statements(
        self,
        subject: Mention,
        event: EventInfo,
        obj: Mention | None,
        *,
        polarity: Polarity,
        sentence: str,
    ) -> tuple[list[Mention], list[Statement]]:
        """Рёбра события: ``пользователь -[совершил]-> событие`` и детали."""
        mentions: list[Mention] = []
        statements: list[Statement] = []
        event_mention = self._event_mention(event)
        mentions.append(event_mention)
        statements.append(
            self._statement(
                subject,
                RelationType.RELATED_TO,
                event_mention,
                EVENT_LABEL,
                polarity=polarity,
                is_question=False,
                sentence=sentence,
            )
        )
        if obj is not None:
            statements.append(
                self._statement(
                    event_mention,
                    RelationType.RELATED_TO,
                    obj,
                    self._event_object_label(event.action),
                    polarity=polarity,
                    is_question=False,
                    sentence=sentence,
                )
            )
        return mentions, statements

    # --- фильтр событий (M36) ------------------------------------------

    def _event_is_credible(self, event: EventInfo) -> bool:
        """Может ли слово события быть глаголом-действием.

        Опечатка «мелено» есть в словаре pymorphy2 как причастие «мелить»
        и раньше создавала событие «мелено_<дата>». Для события нужна
        именно глагольная форма, а не причастие/прилагательное; слова вне
        словаря тоже отбрасываются (M36).
        """
        form = normalize_word(event.action_form or "")
        if not form or " " in form:
            return False
        if not self.morph.word_is_known(form):
            return False
        return self.morph.pos(form) == "VERB"

    def _reject_implausible_events(
        self,
        events: list[EventInfo],
        statements: list[Statement],
        mentions: list[Mention],
    ) -> tuple[
        list[EventInfo], list[Statement], list[Mention], tuple[str, ...]
    ]:
        """Убирает события из не-глаголов и их рёбра из фактов.

        Возвращает оставшиеся события, факты, узлы и слова, которые
        нужно показать как непонятые.
        """
        kept: list[EventInfo] = []
        rejected_actions: set[str] = set()
        rejected_words: list[str] = []
        for event in events:
            if self._event_is_credible(event):
                kept.append(event)
                continue
            rejected_actions.add(normalize_word(event.action))
            rejected_words.append(event.action_form)
        if not rejected_actions:
            return events, statements, mentions, ()

        def bad(mention: Mention) -> bool:
            return (
                mention.node_type is NodeType.EVENT
                and normalize_word(str(mention.features.get("action") or ""))
                in rejected_actions
            )

        statements = [
            statement
            for statement in statements
            if not bad(statement.subject) and not bad(statement.object)
        ]
        mentions = [mention for mention in mentions if not bad(mention)]
        words = tuple(dict.fromkeys(rejected_words))
        return kept, statements, mentions, words

    @staticmethod
    def _open_mention(question_word: str | None) -> Mention:
        """Заполнитель для вопроса, где искомый объект не назван."""
        form = question_word or "что"
        return Mention(
            lemma=form,
            form=form,
            pos="PRON",
            node_type=NodeType.CONCEPT,
            features={"open_question": "true"},
        )

    def _subject_mention(self, token: SyntaxToken | None) -> Mention | None:
        if token is None:
            return None
        if self._is_first_person(token):
            return self._user_mention()
        if self._is_second_person(token):
            return self._self_mention()
        if token.is_pronoun:
            return None
        # «Ульяна вредная»: UDPipe может пометить имя как ADJ/DET, но
        # pymorphy2 знает, что это имя собственное. Такое имя становится
        # субъектом свойства (M27).
        mention = self._nominal_mention(token)
        if mention is None or not mention.is_concept:
            return None
        return mention

    def _inherited_subject(
        self, verb: SyntaxToken, tree: SyntaxTree
    ) -> Mention | None:
        """Подлежащее модальной цепочки: «собираюсь [устроить]».

        У инфинитива при модальном глаголе своего подлежащего нет —
        берём его у вершины цепочки (M13).
        """
        current = verb
        for _ in range(3):
            if current.deprel not in {
                "xcomp",
                "ccomp",
                "advcl",
                "conj",
                "parataxis",
            }:
                return None
            head = tree.token(current.head)
            if head is None or not head.is_verb:
                return None
            subject = self._subject_mention(tree.subject_of(head))
            if subject is not None:
                return subject
            current = head
        return None

    def _verb_polarity(
        self, verb: SyntaxToken, markers: Markers, sentence: str
    ) -> Polarity:
        """Отрицание относится к своему глаголу, а не ко всей реплике (M26).

        «Я не рассказывал про Ульяну, это моя девушка»: «не» гасит только
        «рассказывал», а второй факт остаётся утвердительным.
        """
        if verb.negated:
            # «Нет, я люблю чай» — коррекция, а не отрицание глагола.
            if markers.correction:
                negating = {
                    child.form.lower()
                    for child in verb.children
                    if child.form.lower() in {"не", "нет", "ни"}
                }
                if not (negating & {"не", "ни"}):
                    return self._polarity(False, markers, sentence)
            return Polarity.NEGATED
        return self._polarity(False, markers, sentence)

    def _nominal_mention(self, token: SyntaxToken) -> Mention | None:
        """Имя собственное, которое UDPipe ошибочно пометил ADJ.

        «Ульяна моя девушка»: «Ульяна» — субъект-концепт, а не свойство
        «девушка — ульяна» (M26). UDPipe иногда помечает имя как ADJ
        («Ульяна вредная») или DET («Саша умный»), поэтому проверяем
        морфологию pymorphy2, а не только upos (M27).
        """
        abbreviation = self._abbreviation_mention(token.form)
        if abbreviation is not None:
            return abbreviation
        if not token.is_noun and self.morph.is_proper_word(token.form):
            lemma = self.morph.proper_name_lemma(token.form)
            if not self._is_node_word(lemma):
                return None
            return Mention(
                lemma=lemma,
                form=token.form,
                pos="PROPN",
                node_type=NodeType.CONCEPT,
                features=dict(token.feats),
            )
        return self._mention(token)

    def _resolve_pronoun(
        self, token: SyntaxToken, tree: SyntaxTree
    ) -> Mention | None:
        """Анафора «это/её» → ближайшее предшествующее имя (M26)."""
        if not token.is_pronoun:
            return None
        if normalize_word(token.form) not in _ANAPHORIC_PRONOUNS:
            return None
        candidates = [
            item
            for item in tree.tokens
            if item.id < token.id and item.is_noun
        ]
        if not candidates:
            return None
        proper = [item for item in candidates if item.is_proper_noun]
        antecedent = proper[-1] if proper else candidates[-1]
        return self._mention(antecedent)

    def _is_possessive_name(
        self, adjective: SyntaxToken, tree: SyntaxTree
    ) -> bool:
        """«Ульяна» в «Ульяна моя девушка» — имя, а не прилагательное."""
        if not self.morph.is_proper_word(adjective.form):
            return False
        for noun in tree.nouns:
            if noun.deprel not in {"nsubj", "root"}:
                continue
            if tree.token(noun.head) is not adjective:
                continue
            if any(
                child.deprel in {"det", "poss"}
                and normalize_word(child.form) in _FIRST_PERSON_POSSESSIVES
                for child in noun.children
            ):
                return True
        return False

    def _possessive_statements(
        self,
        tree: SyntaxTree,
        sentence: str,
        markers: Markers,
        is_question: bool,
    ) -> tuple[list[Mention], list[Statement]]:
        """«Ульяна моя девушка» → Ульяна is_a девушка (M26).

        Притяжательное «моя» не делает «девушку» субъектом. Субъект —
        имя/местоимение, к которому относится притяжательное.
        """
        mentions: list[Mention] = []
        statements: list[Statement] = []
        polarity = self._polarity(False, markers, sentence)

        for noun in tree.nouns:
            if not any(
                child.deprel in {"det", "poss"}
                and normalize_word(child.form) in _FIRST_PERSON_POSSESSIVES
                for child in noun.children
            ):
                continue

            subject_token = tree.subject_of(noun)
            if subject_token is None and noun.deprel in {"nsubj", "root"}:
                head = tree.token(noun.head)
                if head is not None and (
                    head.is_noun or head.is_adjective
                ):
                    subject_token = head
            if subject_token is None:
                continue

            if subject_token.is_pronoun:
                subject = self._resolve_pronoun(subject_token, tree)
            else:
                subject = self._nominal_mention(subject_token)
            obj = self._mention(noun)
            if (
                subject is None
                or obj is None
                or not subject.is_concept
                or not obj.is_concept
            ):
                continue
            if subject.lemma.casefold() == obj.lemma.casefold():
                continue

            mentions.extend([subject, obj])
            statements.append(
                self._statement(
                    subject,
                    RelationType.IS_A,
                    obj,
                    "притяжательное",
                    polarity=polarity,
                    is_question=is_question,
                    sentence=sentence,
                )
            )

        return mentions, statements

    def _appositive_possessive_statements(
        self,
        tree: SyntaxTree,
        sentence: str,
        markers: Markers,
        is_question: bool,
    ) -> tuple[list[Mention], list[Statement]]:
        """«Твоя девушка Ульяна» → Ульяна is_a девушка (M29).

        Имя-приложение идёт сразу за существительным с притяжательным
        определением. Без этой связи фраза не давала факта, и верификатор
        не мог поймать подмену «Твоя жена Ульяна».
        """
        mentions: list[Mention] = []
        statements: list[Statement] = []
        if is_question:
            return mentions, statements

        polarity = self._polarity(False, markers, sentence)
        for noun in tree.nouns:
            has_possessive = any(
                child.deprel in {"det", "poss"}
                and normalize_word(child.form) in _POSSESSIVE_DETERMINERS
                for child in noun.children
            )
            if not has_possessive:
                continue

            appositive = next(
                (
                    child
                    for child in noun.children
                    if child.deprel == "appos"
                    and child.is_proper_noun
                    and child.id == noun.id + 1
                ),
                None,
            )
            if appositive is None:
                continue

            subject = self._nominal_mention(appositive)
            obj = self._mention(noun)
            if subject is None or obj is None:
                continue
            if subject.lemma.casefold() == obj.lemma.casefold():
                continue

            mentions.extend([subject, obj])
            statements.append(
                self._statement(
                    subject,
                    RelationType.IS_A,
                    obj,
                    "притяжательное",
                    polarity=polarity,
                    is_question=is_question,
                    sentence=sentence,
                )
            )

        return mentions, statements

    def _name_statement(
        self,
        verb: SyntaxToken,
        tree: SyntaxTree,
        markers: Markers,
        is_question: bool,
        sentence: str,
        polarity: Polarity,
    ) -> tuple[Statement | None, bool]:
        """«Меня зовут Саша» → пользователь -[имя]-> Саша.

        Возвращает ``(statement, handled)``. ``handled=True`` значит, что
        глагол уже разобран и обычные правила к нему применять не нужно.
        """
        lemma = self.morph.normal_form(verb.form)
        if lemma not in _NAME_VERBS:
            return None, False

        # «Меня» — местоимение, поэтому objects_of (только существительные)
        # его не видит; смотрим всех детей глагола.
        first_person = next(
            (
                token
                for token in verb.children
                if self._is_first_person(token)
            ),
            None,
        )
        if first_person is None:
            return None, False

        user = self._user_mention()
        subject_token = tree.subject_of(verb)
        if subject_token is not None and self._is_first_person(subject_token):
            subject_token = None
        name = (
            self._name_mention(subject_token, tree)
            if subject_token is not None
            else None
        )
        if name is not None and not name.is_concept:
            name = None

        if name is None:
            if not is_question:
                return None, True
            name = self._open_mention(markers.question_word or "что")

        statement = self._statement(
            user,
            RelationType.RELATED_TO,
            name,
            USER_NAME_LABEL,
            polarity=polarity,
            is_question=is_question,
            sentence=sentence,
        )
        return statement, True

    def _is_proper_token(self, token: SyntaxToken) -> bool:
        if token.upos == "PROPN":
            return True
        return token.is_noun and self.morph.is_proper_word(token.form)

    def _name_mention(
        self, token: SyntaxToken, tree: SyntaxTree
    ) -> Mention | None:
        """Имя из одного или нескольких имён собственных подряд (M22).

        «Васильев Александр Ильич» — один узел, а не три отдельных.
        """
        if not self._is_proper_token(token):
            return self._mention(token)

        tokens = sorted(tree.tokens, key=lambda item: item.id)
        index = next(
            (i for i, item in enumerate(tokens) if item.id == token.id),
            None,
        )
        if index is None:
            return self._mention(token)

        run = [token]
        cursor = index + 1
        while cursor < len(tokens) and self._is_proper_token(tokens[cursor]):
            run.append(tokens[cursor])
            cursor += 1
        cursor = index - 1
        while cursor >= 0 and self._is_proper_token(tokens[cursor]):
            run.insert(0, tokens[cursor])
            cursor -= 1

        if len(run) == 1:
            return self._mention(token)
        return self._combined_name_mention(
            [item.form for item in run], dict(token.feats)
        )

    def _combined_name_mention(
        self, forms: list[str], features: dict[str, str] | None = None
    ) -> Mention:
        lemmas = [self.morph.normal_form(form) for form in forms]
        return Mention(
            lemma=" ".join(lemmas),
            form=" ".join(forms),
            pos="PROPN",
            node_type=NodeType.CONCEPT,
            features=dict(features or {}),
        )

    def _drop_name_components(
        self, mentions: list[Mention], name: Mention
    ) -> list[Mention]:
        """Убирает отдельные части ФИО, оставляя один составной узел (M22)."""
        if " " not in name.lemma:
            return mentions
        parts = set(name.lemma.split())
        return [
            mention
            for mention in mentions
            if not (
                mention.is_concept
                and mention.lemma in parts
                and self.morph.is_proper_word(mention.form)
            )
        ]

    def _name_noun_statement(
        self,
        sentence: str,
        is_question: bool,
        polarity: Polarity,
    ) -> Statement | None:
        """«Моё имя Васильев Александр Ильич» → пользователь -[имя]-> … (M22)."""
        if is_question:
            return None
        words = _WORD_RE.findall(sentence)
        normalized = [normalize_word(word) for word in words]
        if "имя" not in normalized:
            return None
        index = normalized.index("имя")
        if not any(word in _FIRST_PERSON_FORMS for word in normalized[:index]):
            return None

        proper: list[str] = []
        for word in words[index + 1 :]:
            if normalize_word(word) in {"это", "является", "есть"}:
                continue
            if self.morph.is_proper_word(word):
                proper.append(word)
                continue
            if proper:
                break
        if not proper:
            return None

        name = self._combined_name_mention(proper)
        return self._statement(
            self._user_mention(),
            RelationType.RELATED_TO,
            name,
            USER_NAME_LABEL,
            polarity=polarity,
            is_question=False,
            sentence=sentence,
        )

    # --- разбор по дереву UDPipe ---------------------------------------

    def _parse_tree(
        self,
        sentence: str,
        tree: SyntaxTree,
        markers: Markers,
        is_question: bool,
    ) -> tuple[list[Mention], list[Statement], list[EventInfo]]:
        mentions = [
            mention
            for token in tree.tokens
            if (mention := self._mention(token))
        ]
        if any(self._is_first_person(token) for token in tree.tokens):
            mentions.append(self._user_mention())
        if any(self._is_second_person(token) for token in tree.tokens):
            mentions.append(self._self_mention())

        polarity = self._sentence_polarity(sentence, markers)
        statements: list[Statement] = []
        events: list[EventInfo] = []
        definition_question = is_question and markers.definition
        # «Узел это сущность»: именная связка важнее похожего на глагол
        # слова слева. События в такой фразе не ищем (M27).
        copula_left_forms = self._nominal_copula_left_forms(sentence)
        # «Сущность должна быть уникальной»: свойство берём с
        # прилагательного, модальность сохраняем в metadata (M27).
        modal_chains = (
            [] if definition_question else self._modal_property_chains(tree)
        )
        modal_chain_ids = {
            token.id
            for modal, prop, _ in modal_chains
            for token in (modal, prop)
        }
        context_adjective_ids = {
            child.id
            for verb in tree.verbs
            if self.morph.normal_form(verb.form) in _CONTEXT_VERB_LEMMAS
            for object_token in tree.objects_of(verb)
            for child in object_token.children
            if child.deprel == "amod"
        }
        # «Я преподаватель в колледже» — профессия и место работы (M24).
        statements.extend(
            self._profession_statements(
                tree, sentence, polarity, is_question
            )
        )
        # «У тебя есть создатель, и это я» — владение и роль (M45).
        statements.extend(
            self._possession_statements(
                tree, sentence, polarity, is_question
            )
        )
        # Причину разбираем отдельно: её узел должен получить фразу для
        # ответа «Почему?», а не потеряться среди обычных событий (M20).
        causal = self._causal_tree(tree)
        skip_event_ids = (
            {causal.cause.id}
            if causal is not None and causal.cause.is_verb
            else set()
        )
        event_mentions_by_verb: dict[int, Mention] = {}

        # 1. Глагольные рёбра: субъект → глагол(+предлог) → объект.
        for verb in tree.verbs:
            lemma = self.morph.normal_form(verb.form)
            if verb.upos == "AUX":
                continue
            # Модальная цепочка разбирается как свойство, а не как
            # отдельное глагольное ребро (M27).
            if verb.id in modal_chain_ids:
                continue
            # «Узел это сущность»: «Узел» ошибочно распознан как глагол,
            # но структура — именная связка (M27).
            if copula_left_forms and (
                normalize_word(verb.form) in copula_left_forms
                or lemma in _COPULA_LEMMAS
            ):
                continue
            verb_polarity = self._verb_polarity(
                verb, markers, sentence
            )

            # «Вася сказал, что ...» — глагол речи с придаточным:
            # сам по себе он не факт, придаточное разберётся отдельно.
            if lemma in _ATTRIBUTION_LEMMAS and any(
                child.deprel == "ccomp" for child in verb.children
            ):
                continue

            # «Меня зовут Саша» / «Как меня зовут?» — отдельная связка
            # «пользователь -[имя]-> Саша» (DEBT-207).
            name_statement, handled = self._name_statement(
                verb, tree, markers, is_question, sentence, polarity
            )
            if handled:
                if name_statement is not None:
                    statements.append(name_statement)
                    mentions[:] = self._drop_name_components(
                        mentions, name_statement.object
                    )
                    mentions.append(name_statement.object)
                continue

            # «Слово опять обозначает повторение»: мета-глагол говорит
            # о слове, а не о мире. Субъект — само слово, связь is_a
            # (M15).
            meta_statement = self._meta_meaning_statement(
                verb,
                tree,
                markers,
                is_question,
                sentence,
                polarity,
            )
            if meta_statement is not None:
                statements.append(meta_statement)
                continue

            subject_token = tree.subject_of(verb)
            subject = self._subject_mention(subject_token)
            if (
                subject is None
                and subject_token is not None
                and lemma in _CONTEXT_VERB_LEMMAS
            ):
                # «ЕГЭ включает …»: аббревиатура-подлежащее — законный
                # узел-свойство, а не только концепт (M50).
                subject = self._mention(subject_token)
            if subject is None:
                subject = self._inherited_subject(verb, tree)
            if subject is None and verb.feats.get("Tense") == "Past":
                # Эллипсис подлежащего: «Сделал завтрак» = пользователь (M26).
                subject = self._user_mention()
            if subject is None:
                continue

            object_items: list[
                tuple[SyntaxToken, str | None, Mention]
            ] = []
            for token in tree.objects_of(verb):
                mention = self._mention(token)
                if mention is not None and lemma in _CONTEXT_VERB_LEMMAS:
                    mention = self._context_object_mention(mention, token)
                if mention is not None:
                    object_items.append((token, token.preposition, mention))
            for token in tree.prepositional_objects_of(verb):
                mention = self._mention(token)
                if mention is not None:
                    object_items.append((token, token.preposition, mention))
            # «я её люблю»: местоимение-объект отсылает к имени (M26).
            for child in verb.children:
                if (
                    child.is_pronoun
                    and child.deprel in {"obj", "obl", "iobj"}
                ):
                    mention = self._resolve_pronoun(child, tree)
                    if mention is not None:
                        object_items.append(
                            (child, child.preposition, mention)
                        )

            usable_objects = [
                (token, preposition, mention)
                for token, preposition, mention in object_items
                if mention is not None
            ]

            if usable_objects:
                for object_token, preposition, obj in usable_objects:
                    relation, label, swap, relation_metadata = (
                        self._verb_relation(
                            lemma, preposition, object_token.case
                        )
                    )
                    statements.append(
                        self._statement(
                            obj if swap else subject,
                            relation,
                            subject if swap else obj,
                            label,
                            polarity=verb_polarity,
                            is_question=is_question,
                            sentence=sentence,
                            metadata=relation_metadata,
                        )
                    )
            elif is_question and markers.question_word is not None:
                # «Что я люблю?», «Где я живу?» — объект ещё не назван.
                relation, label, swap, relation_metadata = (
                    self._verb_relation(lemma, None)
                )
                obj = self._open_mention(markers.question_word)
                statements.append(
                    self._statement(
                        obj if swap else subject,
                        relation,
                        subject if swap else obj,
                        label,
                        polarity=verb_polarity,
                        is_question=True,
                        sentence=sentence,
                        metadata=relation_metadata,
                    )
                )

            # 1b. Событие: «я вчера поел суп», «я проснулся в 12» (M13).
            #     Событие — отдельный узел, а не просто личный факт.
            if (
                not is_question
                and not copula_left_forms
                and verb.feats.get("Tense") == "Past"
                and lemma not in _EVENT_EXCLUDED_LEMMAS
                and subject.lemma in {USER_LEMMA, SELF_LEMMA}
                and verb.id not in skip_event_ids
            ):
                event_pairs = [
                    (mention, preposition)
                    for token, preposition, mention in usable_objects
                    if mention is not None
                ]
                event_pair = self._best_event_object_pair(event_pairs)
                event_object = (
                    event_pair[0] if event_pair is not None else None
                )
                event_time = self._event_time_tree(verb, tree)
                event_day, event_day_label = event_date(
                    event_time, self.clock()
                )
                event = EventInfo(
                    action=lemma,
                    action_form=verb.form.lower(),
                    object=event_object.lemma if event_object else None,
                    object_form=event_object.form if event_object else None,
                    preposition=(
                        event_pair[1] if event_pair is not None else None
                    ),
                    time=event_time,
                    date=event_day,
                    date_label=event_day_label,
                )
                event_mentions, event_statements = self._event_statements(
                    subject,
                    event,
                    event_object,
                    polarity=verb_polarity,
                    sentence=sentence,
                )
                mentions.extend(event_mentions)
                statements.extend(event_statements)
                events.append(event)
                event_mentions_by_verb[verb.id] = event_mentions[0]

        # 1c. Причина и следствие: причина --(CAUSES)--> следствие (M20).
        #     Вопрос «Из-за чего …?» — это запрос причины, а не факт.
        if not is_question:
            self._causal_tree_statements(
                tree,
                sentence,
                mentions,
                statements,
                event_mentions_by_verb,
            )

        # 2. Свойства: прилагательное-сказуемое при существительном.
        #    Прилагательное-определение (amod) в вопросе «Что такое …?»
        #    или в связке «Чёрная дыра — это объект» — часть термина, а не
        #    факт «дыра чёрная» (DEBT-211).
        has_copula = any(
            token.deprel == "cop"
            or token.form.lower() in {"это", "является"}
            for token in tree.tokens
        )
        # «Сущность должна быть уникальной»: свойство — «уникальная»,
        # модальность — obligation (M27).
        for modal, property_token, modality in modal_chains:
            subject_token = tree.subject_of(modal)
            subject = self._subject_mention(subject_token)
            obj = self._mention(property_token)
            if subject is None or obj is None:
                continue
            statements.append(
                self._statement(
                    subject,
                    RelationType.HAS_PROPERTY,
                    obj,
                    "свойство",
                    polarity=polarity,
                    is_question=is_question,
                    sentence=sentence,
                    metadata={"modality": modality},
                )
            )

        for adjective in tree.adjectives:
            if definition_question:
                continue
            if adjective.id in modal_chain_ids:
                continue
            if adjective.id in context_adjective_ids:
                # «профильная математика» в «ЕГЭ включает …» — часть
                # составного объекта INCLUDES/EXCLUDES (M50).
                continue
            # «Второе имя» — составной термин, а не свойство (M22).
            if self.morph.is_ordinal(adjective.form):
                continue
            # «Ульяна моя девушка»: имя, а не свойство «девушка — ульяна».
            if self._is_possessive_name(adjective, tree):
                continue
            if adjective.deprel == "amod" and has_copula:
                continue
            # M46: определение внутри предложной группы («на рабочий лад»,
            # «к новым задачам», «после активного отдыха», «в следующий
            # раз») — часть обстоятельства, а не свойство субъекта.
            if adjective.deprel == "amod" and self._is_adjunct_modifier(
                adjective, tree
            ):
                continue
            subject_token = tree.subject_of(adjective)
            if subject_token is None:
                head = tree.token(adjective.head)
                # «Ульяна вредная»: UDPipe пометил имя как ADJ, но для
                # pymorphy2 это имя собственное (M27).
                if head is not None and (
                    head.is_noun
                    or self._subject_mention(head) is not None
                ):
                    subject_token = head
            if subject_token is None:
                # «Саша умный»: имя собственное прицеплено как det, а не
                # nsubj. Ищем его среди зависимых прилагательного (M27).
                # M46: «Ой, Саша, кажется, тебе нужно…» — обращение
                # (parataxis) и обстоятельство с предлогом («к новым
                # задачам») не подлежащее свойства.
                for child in adjective.children:
                    if child.has_preposition or child.deprel in {
                        "obl",
                        "nmod",
                        "iobj",
                        "parataxis",
                    }:
                        continue
                    if self._subject_mention(child) is not None:
                        subject_token = child
                        break
            subject = self._subject_mention(subject_token)
            obj = self._mention(adjective)
            if subject is None or obj is None:
                continue

            adjective_polarity = (
                Polarity.NEGATED
                if self._adjective_negated(adjective, markers)
                else polarity
            )
            statements.append(
                self._statement(
                    subject,
                    RelationType.HAS_PROPERTY,
                    obj,
                    "свойство",
                    polarity=adjective_polarity,
                    is_question=is_question,
                    sentence=sentence,
                )
            )

        # 3. Именное сказуемое: «Трава это растение», в т.ч. в придаточном
        #    «Вася сказал, что трава это растение».
        for noun in tree.nouns:
            subject_token = tree.subject_of(noun)
            if subject_token is None or not subject_token.is_noun:
                continue

            has_copula = any(
                child.deprel == "cop" for child in noun.children
            ) or self._has_demonstrative_copula(tree, subject_token, noun)
            if not has_copula:
                continue

            subject = self._mention(subject_token)
            obj = self._mention(noun)
            if subject is None or obj is None:
                continue
            statements.append(
                self._statement(
                    subject,
                    RelationType.IS_A,
                    obj,
                    "это",
                    polarity=polarity,
                    is_question=is_question,
                    sentence=sentence,
                )
            )

        # 4. Притяжательные: «Ульяна моя девушка» (M26).
        possessive_mentions, possessive_statements = (
            self._possessive_statements(
                tree, sentence, markers, is_question
            )
        )
        mentions.extend(possessive_mentions)
        statements.extend(possessive_statements)

        # 5. Имя-приложение: «Твоя девушка Ульяна» (M29).
        appositive_mentions, appositive_statements = (
            self._appositive_possessive_statements(
                tree, sentence, markers, is_question
            )
        )
        mentions.extend(appositive_mentions)
        statements.extend(appositive_statements)

        return mentions, statements, events

    def _profession_statements(
        self,
        tree: SyntaxTree,
        sentence: str,
        polarity: Polarity,
        is_question: bool,
    ) -> list[Statement]:
        """«Я преподаватель в колледже» → works_as + works_in (M24).

        Профессия — именной корень в именительном падеже с подлежащим
        «я». Место работы — зависимое существительное с предлогом
        «в»/«на».
        """
        if is_question:
            return []

        statements: list[Statement] = []
        for root in tree.tokens:
            if not root.is_noun:
                continue
            # M45: «…, я твой создатель» после вводного слова даёт
            # deprel=conj, а не root. Субъект всё равно «я».
            if root.deprel not in {"root", "conj"}:
                continue
            if root.upos == "PROPN":
                continue
            case = str(root.feats.get("Case") or "").casefold()
            subject = tree.subject_of(root)
            if subject is None or not self._is_first_person(subject):
                continue

            profession = self._mention(root)
            if profession is None:
                continue
            user = self._user_mention()

            # «Я саша» — имя, а не профессия (M45).
            if self.morph.is_name_word(root.form):
                statements.append(
                    self._statement(
                        user,
                        RelationType.RELATED_TO,
                        profession,
                        USER_NAME_LABEL,
                        polarity=polarity,
                        is_question=is_question,
                        sentence=sentence,
                        retraction=polarity is Polarity.NEGATED,
                    )
                )
                continue

            lemma = profession.lemma
            # «Я — обзор / ночь»: существительное без глагольной
            # связи не делает пользователя обзором (M45).
            is_human = lemma in _HUMAN_NOUNS or lemma.endswith(
                _HUMAN_SUFFIXES
            )
            if case and case not in {"nom", "nominative"}:
                # M47.2: неодушевлённое «я не обзор» UDPipe помечает
                # винительным, хотя это именная реплика об отмене роли.
                # M48: «я неодушевлённое / обзор» UDPipe метит творительным или
                # винительным; это всё та же именная связка, которую
                # type check пометит strange.
                if not (
                    (
                        polarity is Polarity.NEGATED
                        and case in {"acc", "accusative"}
                    )
                    or not is_human
                ):
                    continue
            if not is_human:
                # M47.2 (ADR-047): «я не обзор» — это ретракция
                # собственного утверждения/роли, даже если
                # существительное не человек. Мир по-прежнему гасится
                # negate_edge, пользовательская идентичность —
                # retract_edge в materialize.
                if polarity is Polarity.NEGATED:
                    statements.append(
                        self._statement(
                            user,
                            RelationType.IS_A,
                            profession,
                            "это",
                            polarity=polarity,
                            is_question=is_question,
                            sentence=sentence,
                            retraction=True,
                        )
                    )
                else:
                    # M48 (ADR-048): «я — ночь / обзор» разбираем
                    # как is_a; type check в materialize пометит такое
                    # ребро strange, и оно не попадёт в вывод.
                    statements.append(
                        self._statement(
                            user,
                            RelationType.IS_A,
                            profession,
                            "это",
                            polarity=polarity,
                            is_question=is_question,
                            sentence=sentence,
                        )
                    )
                continue

            # M48: «я человек» — это тип (is_a), а не профессия (works_as).
            # Базовые типы берём из азбуки, чтобы не дублировать список.
            if normalize_word(lemma) in azbuka_type_words():
                statements.append(
                    self._statement(
                        user,
                        RelationType.IS_A,
                        profession,
                        "это",
                        polarity=polarity,
                        is_question=is_question,
                        sentence=sentence,
                        retraction=polarity is Polarity.NEGATED,
                    )
                )
                continue

            if lemma in _ROLE_NOUNS:
                statements.append(
                    self._statement(
                        user,
                        RelationType.RELATED_TO,
                        profession,
                        lemma,
                        polarity=polarity,
                        is_question=is_question,
                        sentence=sentence,
                        retraction=polarity is Polarity.NEGATED,
                    )
                )
                continue

            statements.append(
                self._statement(
                    user,
                    RelationType.WORKS_AS,
                    profession,
                    RelationType.WORKS_AS.label_ru,
                    polarity=polarity,
                    is_question=is_question,
                    sentence=sentence,
                    retraction=polarity is Polarity.NEGATED,
                )
            )
            for child in root.children:
                if (
                    child.deprel not in {"nmod", "obl"}
                    or not child.is_noun
                    or child.preposition not in {"в", "на"}
                ):
                    continue
                place = self._mention(child)
                if place is None:
                    continue
                statements.append(
                    self._statement(
                        user,
                        RelationType.WORKS_IN,
                        place,
                        RelationType.WORKS_IN.label_ru,
                        polarity=polarity,
                        is_question=is_question,
                        sentence=sentence,
                    )
                )
                break
        return statements

    def _possession_statements(
        self,
        tree: SyntaxTree,
        sentence: str,
        polarity: Polarity,
        is_question: bool,
    ) -> list[Statement]:
        """«У тебя есть создатель», «Марс имеет спутников» (M45).

        В чат-режиме DeepParser не участвует, поэтому базовое владение
        разбираем здесь. Направление — предмет → владелец, как в M33.
        """
        if is_question:
            return []
        statements: list[Statement] = []
        for verb in tree.verbs:
            form = normalize_word(verb.form)
            lemma = self.morph.normal_form(verb.form)
            if form not in {"есть", "имеется", "имеются"} and lemma not in {
                "иметь",
                "владеть",
            }:
                continue
            item_token = tree.subject_of(verb)
            if item_token is None or not item_token.is_noun:
                continue
            owner: Mention | None = None
            for child in verb.children:
                if child.deprel not in {"obl", "nmod"}:
                    continue
                if normalize_word(child.preposition or "") != "у":
                    continue
                if child.is_noun:
                    owner = self._mention(child)
                elif child.is_pronoun:
                    owner = self._pronoun_owner_mention(child)
                break
            if owner is None:
                continue
            item = self._mention(item_token)
            if item is None:
                continue
            statements.append(
                self._statement(
                    item,
                    RelationType.RELATED_TO,
                    owner,
                    "есть_у" if form in {"есть", "имеется", "имеются"} else lemma,
                    polarity=polarity,
                    is_question=False,
                    sentence=sentence,
                    metadata={
                        "rule": "possession",
                        "kind": _ONTOLOGY_KIND_HAVE,
                        "weak": False,
                    },
                )
            )
            if (
                owner.node_type is NodeType.SELF
                and re.search(r"\bэто\s+я\b", normalize_word(sentence))
            ):
                statements.append(
                    self._statement(
                        self._user_mention(),
                        RelationType.RELATED_TO,
                        item,
                        item.lemma,
                        polarity=polarity,
                        is_question=False,
                        sentence=sentence,
                        metadata={"rule": "possession_identity"},
                    )
                )
        return statements

    def _pronoun_owner_mention(self, token: SyntaxToken) -> Mention | None:
        form = normalize_word(token.form)
        if form in {"я", "меня", "мне", "мной"}:
            return self._user_mention()
        if form in {"ты", "тебя", "тебе", "тобой"}:
            return self._self_mention()
        return None

    @staticmethod
    def _has_demonstrative_copula(
        tree: SyntaxTree, subject: SyntaxToken, noun: SyntaxToken
    ) -> bool:
        """«это» между подлежащим и именной частью = связка."""
        low = min(subject.id, noun.id)
        high = max(subject.id, noun.id)
        for token in tree.tokens:
            if low <= token.id <= high and token.form.lower() in {
                "это",
                "этот",
            }:
                return True
        return False

    def _nominal_copula_left_forms(self, sentence: str) -> set[str]:
        """Слова слева от «это/является» в именной связке (M27).

        «Узел это сущность»: UDPipe может принять «Узел» за глагол
        прошедшего времени. Если pymorphy2 видит слева существительное,
        а справа — существительное, это связка ``is_a``, а не событие.
        """
        match = _COPULA_RE.match(_strip_terminal(sentence))
        if match is None:
            return set()
        left_words = _WORD_RE.findall(match.group("left"))
        right_words = _WORD_RE.findall(match.group("right"))
        if not left_words or not right_words:
            return set()
        if any(
            self.morph.pos(word) in {"VERB", "INFN"} for word in left_words
        ):
            return set()
        if not any(
            self.morph.pos(word) in _NOMINAL_POS for word in left_words
        ):
            return set()
        if not any(
            self.morph.pos(word) in _NOMINAL_POS for word in right_words
        ):
            return set()
        return {normalize_word(word) for word in left_words}

    def _modal_property_chains(
        self, tree: SyntaxTree
    ) -> list[tuple[SyntaxToken, SyntaxToken, str]]:
        """Модальные цепочки «X должен/может/хочет быть ADJ» (M27).

        Возвращает ``(модальный_токен, прилагательное, модальность)``.
        Требуется инфинитив «быть»: без него это не конструкция свойства.
        """
        be_tokens = [
            token
            for token in tree.tokens
            if normalize_word(token.form) == "быть"
            or self.morph.normal_form(token.form) == "быть"
        ]
        if not be_tokens:
            return []

        chains: list[tuple[SyntaxToken, SyntaxToken, str]] = []
        used: set[int] = set()
        for token in [*tree.adjectives, *tree.verbs]:
            modality = _MODAL_PROPERTY_LEMMAS.get(
                self.morph.normal_form(token.form)
            )
            if modality is None or token.id in used:
                continue
            property_token = self._modal_property(token, tree, be_tokens)
            if property_token is None:
                continue
            chains.append((token, property_token, modality))
            used.update({token.id, property_token.id})
        return chains

    def _modal_property(
        self,
        modal: SyntaxToken,
        tree: SyntaxTree,
        be_tokens: list[SyntaxToken],
    ) -> SyntaxToken | None:
        """Прилагательное, которое является свойством модальной цепочки."""
        candidates = []
        for adjective in tree.adjectives:
            if adjective.id == modal.id:
                continue
            if self.morph.normal_form(adjective.form) in (
                _MODAL_PROPERTY_LEMMAS
            ):
                continue
            linked_to_be = any(
                be.head == adjective.id for be in be_tokens
            )
            dependent = (
                adjective.head == modal.id
                and adjective.deprel in {"xcomp", "obl", "acomp"}
            )
            if linked_to_be or dependent:
                candidates.append(adjective)
        if not candidates:
            return None
        candidates.sort(
            key=lambda item: (item.head != modal.id, item.id)
        )
        return candidates[0]

    # --- именная часть сказуемого: составные термины (M12 фаза 5) ------

    def _is_genitive(self, mention: Mention) -> bool:
        case = str(mention.features.get("Case") or "").casefold()
        if case:
            return case in {"gen", "gent", "genitive"}
        return self.morph.case(mention.form) == "gent"

    def _nominal_predicate(
        self,
        right: list[Mention],
        right_text: str,
        *,
        sentence: str,
        polarity: Polarity,
        is_question: bool,
        merge_adjectives: bool = False,
    ) -> tuple[Mention | None, list[Statement], list[Mention]]:
        """Собирает именную часть сказуемого из цепочки слов.

        Возвращает ``(главный_объект, дополнительные_факты, упоминания)``.
        Правила структурные:

        - прилагательное перед существительным — свойство;
        - в определении «работа — это оплачиваемое занятие» прилагательное
          входит в концепт, но остаётся и отдельным свойством (M24);
        - родительный падеж после существительного — ``part_of``;
        - если прилагательных нет, существительное + родительный падеж
          склеиваются в составной термин («промежуток времени»);
        - остальные зависимые слова попадают в описание узла.
        """
        concepts = [
            (index, mention)
            for index, mention in enumerate(right)
            if mention.is_concept
        ]
        if not concepts:
            prop = next((item for item in right if item.is_property), None)
            return prop, [], []

        head_index, head = concepts[0]
        properties = [
            item for item in right[:head_index] if item.is_property
        ]
        after = right[head_index + 1 :]
        extra: list[Statement] = []
        extra_mentions: list[Mention] = []

        for prop in properties:
            extra.append(
                self._statement(
                    head,
                    RelationType.HAS_PROPERTY,
                    prop,
                    "свойство",
                    polarity=polarity,
                    is_question=is_question,
                    sentence=sentence,
                )
            )

        has_dependents = bool(properties or after)
        description = right_text.strip() if has_dependents else None

        # «Работа — это оплачиваемое занятие»: прилагательное входит в
        # концепт, а has_property остаётся отдельным фактом (M24).
        # Составной термин с родительным падежом («конкретный промежуток
        # времени») по-прежнему раскладывается на свойство и part_of.
        participle_properties = [
            prop
            for prop in properties
            if self.morph.pos(prop.form) in {"PRTF", "PRTS"}
        ]
        if merge_adjectives and participle_properties and not after:
            adjective_forms = [
                normalize_word(prop.form) for prop in properties
            ]
            features = dict(head.features)
            if description:
                features["description"] = description
            merged = Mention(
                lemma=f"{' '.join(adjective_forms)} {head.lemma}",
                form=f"{' '.join(prop.form for prop in properties)} {head.form}",
                pos="NOUN",
                node_type=NodeType.CONCEPT,
                features=features,
            )
            return merged, extra, [merged]

        # «Промежуток времени» — устойчивый составной термин: склеиваем
        # существительное с зависимым родительным падежом. Если перед
        # существительным есть прилагательное, термин не склеиваем:
        # «конкретный промежуток времени» — это свойство + part_of.
        if (
            not properties
            and after
            and after[0].is_concept
            and self._is_genitive(after[0])
        ):
            dependent = after[0]
            features = dict(head.features)
            if description:
                features["description"] = description
            merged = Mention(
                lemma=f"{head.lemma} {dependent.form}",
                form=f"{head.form} {dependent.form}",
                pos="NOUN",
                node_type=NodeType.CONCEPT,
                features=features,
            )
            return merged, extra, [merged]

        for dependent in after:
            if dependent.is_concept and self._is_genitive(dependent):
                extra.append(
                    self._statement(
                        head,
                        RelationType.PART_OF,
                        dependent,
                        "часть",
                        polarity=polarity,
                        is_question=is_question,
                        sentence=sentence,
                    )
                )

        if description:
            head = replace(
                head, features={**head.features, "description": description}
            )
            extra_mentions.append(head)
        return head, extra, extra_mentions

    # --- связки через тире --------------------------------------------

    def _parse_dash(
        self,
        sentence: str,
        markers: Markers,
        is_question: bool,
    ) -> tuple[list[Mention], list[Statement]]:
        body = _strip_terminal(sentence)
        match = _DASH_RE.match(body)
        if match is None:
            return [], []

        left = self._merge_terms(
            self._phrase_mentions(match.group("left"), allow_service=True)
        )
        right_text = match.group("right")
        long_definition = len(_WORD_RE.findall(body)) > 5
        right_mentions = self._phrase_mentions(right_text)
        # M32: в длинном определении порядковое числительное не склеиваем
        # с существительным — иначе «четвёртая планета» станет узлом.
        right = (
            right_mentions
            if long_definition
            else self._merge_ordinals(right_mentions)
        )
        subject = next(
            (
                item
                for item in left
                if item.is_concept
                or item.features.get("abbreviation") == "true"
            ),
            None,
        )
        if subject is None:
            # M48: «я — ночь / обзор» — тире после первого лица. Это
            # именная связка, а не оборванный фрагмент: type check затем
            # пометит несовместимое ребро strange.
            user = next(
                (
                    item
                    for item in left
                    if item.node_type is NodeType.USER
                ),
                None,
            )
            if user is not None and len(left) == 1:
                subject = user
        if subject is not None and subject.features.get("service_word"):
            # «на это ушёл весь вечер» — предлог, а не подлежащее связки.
            classes = azbuka_service_classes() | _LINGUISTIC_TERMS
            if not any(item.lemma in classes for item in right):
                subject = None
        if subject is None or not right:
            syn_mentions, syn_statements = self._synonym_copula(
                match.group("left"),
                match.group("right"),
                sentence,
                markers,
                is_question,
            )
            if syn_statements:
                return left + right + syn_mentions, syn_statements
            return left + right, []

        polarity = self._sentence_polarity(body, markers)
        statements: list[Statement] = []

        if any(item.lemma in _PART_LEMMAS for item in right):
            whole = [
                item
                for item in right
                if item.is_concept and item.lemma not in _PART_LEMMAS
            ]
            if whole:
                statements.append(
                    self._statement(
                        subject,
                        RelationType.PART_OF,
                        whole[-1],
                        "часть",
                        polarity=polarity,
                        is_question=is_question,
                        sentence=sentence,
                    )
                )
            return left + right, statements

        obj, extra, extra_mentions = self._nominal_predicate(
            right,
            right_text,
            sentence=sentence,
            polarity=polarity,
            is_question=is_question,
            merge_adjectives=not long_definition,
        )
        if obj is not None:
            relation = (
                RelationType.IS_A
                if obj.is_concept
                else RelationType.HAS_PROPERTY
            )
            statements.append(
                self._statement(
                    subject,
                    relation,
                    obj,
                    "это" if obj.is_concept else "свойство",
                    polarity=polarity,
                    is_question=is_question,
                    sentence=sentence,
                )
            )
            # M32: у длинного определения оставляем только главный факт.
            if not long_definition:
                statements.extend(extra)

        mentions_out = left + right
        if long_definition:
            if obj is not None:
                mentions_out.append(obj)
        else:
            mentions_out.extend(extra_mentions)
        return mentions_out, statements

    # --- именное сказуемое без тире -----------------------------------

    def _parse_copula(
        self,
        sentence: str,
        markers: Markers,
        is_question: bool,
    ) -> tuple[list[Mention], list[Statement]]:
        """«X это Y» / «X является Y» — структура, а не список слов.

        Требуем ровно один концепт слева и отсутствие глагола: иначе это
        сложное предложение, и им занимается синтаксис.
        """
        match = _COPULA_RE.match(_strip_terminal(sentence))
        if match is None:
            return [], []

        left_words = _WORD_RE.findall(match.group("left"))
        if any(
            self.morph.pos(word) in {"VERB", "INFN"} for word in left_words
        ):
            return [], []

        left = self._merge_terms(
            self._phrase_mentions(match.group("left"), allow_service=True)
        )
        right_text = match.group("right")
        long_definition = (
            len(_WORD_RE.findall(_strip_terminal(sentence))) > 5
        )
        right_mentions = self._phrase_mentions(right_text)
        right = (
            right_mentions
            if long_definition
            else self._merge_ordinals(right_mentions)
        )
        subjects = [
            item
            for item in left
            if item.is_concept
            or item.features.get("abbreviation") == "true"
        ]
        if (
            len(subjects) == 1
            and subjects[0].features.get("service_word")
        ):
            classes = azbuka_service_classes() | _LINGUISTIC_TERMS
            if not any(item.lemma in classes for item in right):
                service_lemma = subjects[0].lemma
                left = [
                    item
                    for item in left
                    if item.lemma != service_lemma
                    or not item.features.get("service_word")
                ]
                subjects = []
        if len(subjects) != 1 or not right:
            syn_mentions, syn_statements = self._synonym_copula(
                match.group("left"),
                match.group("right"),
                sentence,
                markers,
                is_question,
            )
            if syn_statements:
                return left + right + syn_mentions, syn_statements
            return left + right, []

        polarity = self._sentence_polarity(sentence, markers)
        if any(item.lemma in _PART_LEMMAS for item in right):
            whole = [
                item
                for item in right
                if item.is_concept and item.lemma not in _PART_LEMMAS
            ]
            if not whole:
                return left + right, []
            statement = self._statement(
                subjects[0],
                RelationType.PART_OF,
                whole[-1],
                "часть",
                polarity=polarity,
                is_question=is_question,
                sentence=sentence,
            )
            return left + right, [statement]

        obj, extra, extra_mentions = self._nominal_predicate(
            right,
            right_text,
            sentence=sentence,
            polarity=polarity,
            is_question=is_question,
            merge_adjectives=not long_definition,
        )
        if obj is None:
            return left + right, []

        relation = (
            RelationType.IS_A
            if obj.is_concept
            else RelationType.HAS_PROPERTY
        )
        statement = self._statement(
            subjects[0],
            relation,
            obj,
            "это" if obj.is_concept else "свойство",
            polarity=polarity,
            is_question=is_question,
            sentence=sentence,
        )
        if long_definition:
            return left + right + [obj], [statement]
        return left + extra_mentions + right, [statement, *extra]

    # --- синонимы наречий и прилагательных (M14) -----------------------

    def _synonym_mention(
        self, form: str, pos: str
    ) -> Mention | None:
        """Узел для наречия/прилагательного в объяснении слова."""
        lemma = self.morph.normal_form(form)
        if not self._is_node_word(lemma):
            return None
        return Mention(
            lemma=lemma,
            form=form,
            pos=pos,
            node_type=NodeType.CONCEPT,
            features={"synonym": "true"},
        )

    def _synonym_copula(
        self,
        left_text: str,
        right_text: str,
        sentence: str,
        markers: Markers,
        is_question: bool,
    ) -> tuple[list[Mention], list[Statement]]:
        """«X это Y» для не-глагольных пар → synonym_of.

        Правило структурное: по одному слову с каждой стороны, обе части
        не являются глаголами. Существительное + существительное — это
        обычное ``is_a``, его разбирают ``_parse_copula``/``_parse_dash``.
        Смешанная пара («опять — повторение») — синоним (M15).
        """
        left_words = [
            word
            for word in _WORD_RE.findall(left_text)
            if normalize_word(word) not in _SYNONYM_COPULA_WORDS
        ]
        right_words = [
            word
            for word in _WORD_RE.findall(right_text)
            if normalize_word(word) not in _SYNONYM_COPULA_WORDS
        ]
        if len(left_words) != 1 or len(right_words) != 1:
            return [], []

        left_form, right_form = left_words[0], right_words[0]
        left_pos = self.morph.pos(left_form)
        right_pos = self.morph.pos(right_form)
        # Глаголы — не синонимы: «Забыть — перестать помнить» это
        # объяснение, а не synonym_of (M14).
        if left_pos in {"VERB", "INFN"} or right_pos in {"VERB", "INFN"}:
            return [], []
        # Два существительных — обычное is_a («Трава — это растение»),
        # его разбирает _parse_copula/_parse_dash.
        if left_pos in _NOMINAL_POS and right_pos in _NOMINAL_POS:
            return [], []
        if (
            left_pos not in _SYNONYM_POS
            and left_pos not in _NOMINAL_POS
        ):
            return [], []
        if (
            right_pos not in _SYNONYM_POS
            and right_pos not in _NOMINAL_POS
        ):
            return [], []

        subject = self._synonym_mention(left_form, left_pos)
        obj = self._synonym_mention(right_form, right_pos)
        if subject is None or obj is None or subject.lemma == obj.lemma:
            return [], []

        polarity = self._sentence_polarity(sentence, markers)
        statement = self._statement(
            subject,
            RelationType.SYNONYM,
            obj,
            "синоним",
            polarity=polarity,
            is_question=is_question,
            sentence=sentence,
        )
        return [subject, obj], [statement]

    # --- мета-глаголы: «X обозначает Y» (M15) --------------------------

    def _meta_meaning_statement(
        self,
        verb: SyntaxToken,
        tree: SyntaxTree,
        markers: Markers,
        is_question: bool,
        sentence: str,
        polarity: Polarity,
    ) -> Statement | None:
        """«Слово опять обозначает повторение» → опять is_a повторение.

        Если подлежащее — служебное «слово/термин/понятие», настоящий
        субъект берём из его приложения или из зависимого наречия.
        """
        lemma = self.morph.normal_form(verb.form)
        if (
            normalize_word(verb.form) not in _META_MEANING_FORMS
            and lemma not in _META_MEANING_LEMMAS
        ):
            return None

        object_token = tree.object_of(verb)
        if object_token is None:
            objects = tree.objects_of(verb)
            object_token = objects[0] if objects else None
        if object_token is None or not object_token.is_noun:
            return None

        subject_token = tree.subject_of(verb)
        if subject_token is None:
            # «опять обозначает повторение»: UDPipe видит наречие как
            # advmod, а не nsubj; субъект всё равно стоит перед глаголом.
            subject_token = next(
                (
                    child
                    for child in verb.children
                    if child.deprel
                    in {"advmod", "nsubj", "nsubj:pass", "nmod"}
                    and child is not object_token
                ),
                None,
            )
        if subject_token is None:
            return None

        actual: SyntaxToken | None = None
        if subject_token.lemma in _META_WORD_LEMMAS:
            actual = next(
                (
                    child
                    for child in subject_token.children
                    if child.deprel in {"appos", "nmod", "amod"}
                ),
                None,
            )
            if actual is None:
                actual = next(
                    (
                        child
                        for child in verb.children
                        if child.deprel in {"appos", "advmod"}
                        and child is not subject_token
                        and child is not object_token
                    ),
                    None,
                )
        else:
            actual = subject_token

        if actual is None:
            return None

        subject = self._text_mention(actual.form)
        if subject is None:
            return None
        obj = self._mention(object_token)
        if obj is None:
            return None

        return self._statement(
            subject,
            RelationType.IS_A,
            obj,
            "это",
            polarity=polarity,
            is_question=is_question,
            sentence=sentence,
        )

    def _text_mention(self, text: str) -> Mention | None:
        """Упоминание из короткого текста: слово, наречие или термин."""
        words = [
            word
            for word in _WORD_RE.findall(text)
            if normalize_word(word) not in _SYNONYM_COPULA_WORDS
        ]
        if not words:
            return None
        if len(words) == 1:
            word = words[0]
            pos = self.morph.pos(word)
            mention = self._mention_from_form(word, pos)
            if mention is None:
                mention = self._service_word_mention(word)
            if mention is None and pos in _SYNONYM_POS:
                mention = self._synonym_mention(word, pos)
            return mention
        merged = self._merge_terms(self._phrase_mentions(text))
        return next(
            (item for item in merged if item.is_concept),
            next(iter(merged), None),
        )

    # --- эвристический fallback (UDPipe недоступен) --------------------

    def _heuristic_event_mention(
        self,
        text: str,
        markers: Markers,
    ) -> tuple[Mention, list[Mention], list[Statement]] | None:
        """Событие из клаузы без синтаксиса (M20)."""
        words = _WORD_RE.findall(text)
        analyzed = [
            (word, self.morph.pos(word), self._mention_from_form(word))
            for word in words
        ]
        verb_index = next(
            (
                index
                for index, (_, pos, _) in enumerate(analyzed)
                if pos in {"VERB", "INFN"}
            ),
            None,
        )
        if verb_index is None:
            return None
        verb_word = analyzed[verb_index][0]
        subject = next(
            (
                mention
                for _, pos, mention in reversed(analyzed[:verb_index])
                if pos == "NOUN" and mention is not None
            ),
            None,
        )
        if subject is None and any(
            self._is_first_person_word(analyzed[index][0])
            for index in range(verb_index)
        ):
            subject = self._user_mention()
        if subject is None:
            return None
        object_items = [
            (index, mention)
            for index, (_, pos, mention) in enumerate(analyzed)
            if index > verb_index and pos == "NOUN" and mention is not None
        ]
        pair = self._best_event_object_pair(
            [
                (mention, self._preposition_before(analyzed, index))
                for index, mention in object_items
            ]
        )
        obj = pair[0] if pair is not None else None
        time = self._event_time_words(words, verb_index, text)
        date, date_label = event_date(time, self.clock())
        event = EventInfo(
            action=self.morph.normal_form(verb_word),
            action_form=normalize_word(verb_word),
            object=obj.lemma if obj is not None else None,
            object_form=obj.form if obj is not None else None,
            preposition=pair[1] if pair is not None else None,
            time=time,
            date=date,
            date_label=date_label,
        )
        event_mentions, event_statements = self._event_statements(
            subject,
            event,
            obj,
            polarity=Polarity.ASSERTED,
            sentence=text,
        )
        return event_mentions[0], event_mentions, event_statements

    def _parse_causal_heuristic(
        self,
        sentence: str,
        match: re.Match[str],
        markers: Markers,
    ) -> tuple[list[Mention], list[Statement], list[EventInfo]]:
        """Причина и следствие без UDPipe: «…, потому что …» (M20)."""
        effect_text = match.group("effect").strip(" ,;")
        cause_text = match.group("cause").strip(" ,;")
        if not effect_text or not cause_text:
            return [], [], []

        (
            effect_mentions,
            effect_statements,
            effect_events,
        ) = self._parse_heuristic(
            effect_text, markers, False, allow_causal=False
        )
        effect_mention = next(
            (
                mention
                for mention in effect_mentions
                if mention.node_type is NodeType.EVENT
            ),
            None,
        )
        if effect_mention is None:
            built = self._heuristic_event_mention(effect_text, markers)
            if built is not None:
                effect_mention, extra_mentions, extra_statements = built
                effect_mentions = list(effect_mentions) + list(extra_mentions)
                effect_statements = list(effect_statements) + list(
                    extra_statements
                )
        if effect_mention is None:
            return effect_mentions, effect_statements, effect_events

        cause_words = _WORD_RE.findall(cause_text)
        marker = normalize_word(match.group("marker"))
        has_verb = any(
            self.morph.pos(word) in {"VERB", "INFN"} for word in cause_words
        )
        if marker.startswith("из-за") and not has_verb:
            # «из-за дождя» → причина «дождь», а не «дождя».
            phrase = " ".join(
                self.morph.normal_form(word) for word in cause_words
            )
        else:
            phrase = " ".join(
                self._second_person_word(word)
                for word in cause_words
                if normalize_word(word) not in _CAUSAL_MARKER_WORDS
            )
        if not phrase:
            return effect_mentions, effect_statements, effect_events

        date, date_label = event_date(cause_text, self.clock())
        action_form = next(
            (
                word
                for word in cause_words
                if self.morph.pos(word) in {"VERB", "INFN"}
                or self.morph.pos(word) in _PROPERTY_POS
            ),
            phrase.split()[0],
        )
        cause = EventInfo(
            action=self.morph.normal_form(action_form),
            action_form=normalize_word(action_form),
            date=date,
            date_label=date_label,
            phrase=phrase,
            name=self._clause_event_name(phrase, date),
        )
        cause_mention = self._event_mention(cause)
        statements = list(effect_statements) + [
            self._statement(
                cause_mention,
                RelationType.CAUSES,
                effect_mention,
                RelationType.CAUSES.label_ru,
                polarity=Polarity.ASSERTED,
                is_question=False,
                sentence=sentence,
            )
        ]
        return (
            list(effect_mentions) + [cause_mention],
            statements,
            effect_events,
        )

    def _profession_heuristic(
        self,
        analyzed: list[tuple[str, str | None, Mention | None]],
        sentence: str,
        polarity: Polarity,
        is_question: bool,
    ) -> list[Statement]:
        """Эвристический аналог правила «я + профессия + в + место» (M24)."""
        if is_question:
            return []
        if any(pos in {"VERB", "INFN"} for _, pos, _ in analyzed):
            return []
        # Только явное «я/мы»: «это моя фамилия» — не профессия.
        first = next(
            (
                index
                for index, (word, _, _) in enumerate(analyzed)
                if normalize_word(word) in {"я", "мы"}
            ),
            None,
        )
        if first is None:
            return []

        profession_index: int | None = None
        place_index: int | None = None
        preposition: str | None = None
        for index, (word, pos, mention) in enumerate(analyzed):
            if index <= first:
                continue
            normalized = normalize_word(word)
            if normalized in {"в", "на"}:
                preposition = normalized
                continue
            if pos != "NOUN" or mention is None:
                continue
            if profession_index is None and preposition is None:
                profession_index = index
            elif (
                profession_index is not None
                and place_index is None
                and preposition in {"в", "на"}
            ):
                place_index = index
                break

        if profession_index is None:
            return []
        profession = analyzed[profession_index][2]
        if profession is None:
            return []

        user = self._user_mention()
        if self.morph.is_name_word(profession.form or profession.lemma):
            return [
                self._statement(
                    user,
                    RelationType.RELATED_TO,
                    profession,
                    USER_NAME_LABEL,
                    polarity=polarity,
                    is_question=is_question,
                    sentence=sentence,
                    retraction=polarity is Polarity.NEGATED,
                )
            ]
        # M48: «я человек» — это тип из азбуки → is_a, а не works_as.
        if normalize_word(profession.lemma) in azbuka_type_words():
            return [
                self._statement(
                    user,
                    RelationType.IS_A,
                    profession,
                    "это",
                    polarity=polarity,
                    is_question=is_question,
                    sentence=sentence,
                    retraction=polarity is Polarity.NEGATED,
                )
            ]
        # M48: не-человек после «я» — это is_a; type check в materialize
        # пометит несовместимое («я ночь») как strange.
        if (
            profession.lemma not in _HUMAN_NOUNS
            and not profession.lemma.endswith(_HUMAN_SUFFIXES)
            and polarity is Polarity.ASSERTED
        ):
            return [
                self._statement(
                    user,
                    RelationType.IS_A,
                    profession,
                    "это",
                    polarity=polarity,
                    is_question=is_question,
                    sentence=sentence,
                )
            ]
        statements = [
            self._statement(
                user,
                RelationType.WORKS_AS,
                profession,
                RelationType.WORKS_AS.label_ru,
                polarity=polarity,
                is_question=is_question,
                sentence=sentence,
            )
        ]
        if place_index is not None:
            place = analyzed[place_index][2]
            if place is not None:
                statements.append(
                    self._statement(
                        user,
                        RelationType.WORKS_IN,
                        place,
                        RelationType.WORKS_IN.label_ru,
                        polarity=polarity,
                        is_question=is_question,
                        sentence=sentence,
                    )
                )
        return statements

    def _parse_heuristic(
        self,
        sentence: str,
        markers: Markers,
        is_question: bool,
        *,
        allow_causal: bool = True,
    ) -> tuple[list[Mention], list[Statement], list[EventInfo]]:
        if allow_causal and not is_question:
            stripped = _strip_terminal(sentence)
            causal = _CAUSAL_CLAUSE_RE.match(
                stripped
            ) or _CAUSAL_NOUN_RE.match(stripped)
            if causal is not None:
                return self._parse_causal_heuristic(
                    sentence, causal, markers
                )
        words = _WORD_RE.findall(sentence)
        mentions = [
            item
            for word in words
            if (item := self._mention_from_form(word)) is not None
        ]
        first_person = any(
            self._is_first_person_word(word) for word in words
        )
        if first_person:
            mentions.append(self._user_mention())
        second_person = any(
            self._is_second_person_word(word) for word in words
        )
        if second_person:
            mentions.append(self._self_mention())

        polarity = self._sentence_polarity(sentence, markers)
        statements: list[Statement] = []
        events: list[EventInfo] = []

        analyzed: list[tuple[str, str | None, Mention | None]] = []
        for word in words:
            pos = self.morph.pos(word)
            analyzed.append((word, pos, self._mention_from_form(word)))

        # «Что такое …?» — вопрос об определении, а не проверка свойства
        # (DEBT-211): прилагательное входит в термин.
        if is_question and markers.definition:
            return mentions, [], []

        # «Слово опять обозначает повторение» — модель-независимый
        # аналог обработки мета-глагола (M15).
        meta = _META_MEANING_SENTENCE_RE.match(sentence)
        if meta is not None:
            subject = self._text_mention(meta.group("subject"))
            obj = self._text_mention(meta.group("object"))
            if subject is not None and obj is not None:
                mentions.extend([subject, obj])
                return (
                    mentions,
                    [
                        self._statement(
                            subject,
                            RelationType.IS_A,
                            obj,
                            "это",
                            polarity=polarity,
                            is_question=is_question,
                            sentence=sentence,
                        )
                    ],
                    [],
                )

        # Именную связку «X это Y» разбирает _parse_copula. Эвристика
        # не должна добавлять второй, неверный факт (M12 фаза 5):
        # иначе «день это промежуток времени от … солнца» даст
        # «день — это солнце».
        copula = _COPULA_RE.match(_strip_terminal(sentence))
        if copula is not None and not any(
            self.morph.pos(word) in {"VERB", "INFN"}
            for word in _WORD_RE.findall(copula.group("left"))
        ):
            return mentions, [], []

        # «Я преподаватель в колледже» — профессия и место (M24).
        profession = self._profession_heuristic(
            analyzed, sentence, polarity, is_question
        )
        if profession:
            return mentions, profession, []

        verb_index = next(
            (i for i, (_, pos, _) in enumerate(analyzed) if pos in {"VERB", "INFN"}),
            None,
        )

        if verb_index is not None:
            verb_word, _, _ = analyzed[verb_index]
            lemma = self.morph.normal_form(verb_word)

            if lemma in _NAME_VERBS and first_person:
                name_mentions = [
                    mention
                    for index, (_, pos, mention) in enumerate(analyzed)
                    if index != verb_index
                    and pos == "NOUN"
                    and mention is not None
                ]
                # «Васильев Александр Ильич» — один узел имени (M22).
                # Берём непрерывную цепочку имён после глагола, чтобы не
                # склеить имя с другим собственным словом в предложении.
                proper_words: list[str] = []
                for index, (word, _, _) in enumerate(analyzed):
                    if index <= verb_index:
                        continue
                    if self.morph.is_proper_word(word):
                        proper_words.append(word)
                    elif proper_words:
                        break
                if proper_words:
                    obj = self._combined_name_mention(proper_words)
                elif name_mentions:
                    obj = name_mentions[-1]
                elif is_question and markers.question_word is not None:
                    obj = self._open_mention(markers.question_word)
                else:
                    obj = None
                if obj is not None:
                    statements.append(
                        self._statement(
                            self._user_mention(),
                            RelationType.RELATED_TO,
                            obj,
                            USER_NAME_LABEL,
                            polarity=polarity,
                            is_question=is_question,
                            sentence=sentence,
                        )
                    )
                    mentions[:] = self._drop_name_components(mentions, obj)
                    mentions.append(obj)
                return mentions, statements, events

            subject = next(
                (
                    mention
                    for _, pos, mention in reversed(analyzed[:verb_index])
                    if pos == "NOUN" and mention is not None
                ),
                None,
            )
            if subject is None and any(
                self._is_first_person_word(analyzed[i][0])
                for i in range(verb_index)
            ):
                subject = self._user_mention()
            if subject is None and any(
                self._is_second_person_word(analyzed[i][0])
                and (
                    normalize_word(analyzed[i][0]) == "ты"
                    or self.morph.case(analyzed[i][0]) == "nomn"
                )
                for i in range(verb_index)
            ):
                subject = self._self_mention()

            # «Собираюсь устроить уборку»: действие — инфинитив, а не
            # вспомогательный модальный глагол (M13).
            action_lemma = lemma
            for word, following_pos, _ in analyzed[verb_index + 1 :]:
                if following_pos == "INFN":
                    action_lemma = self.morph.normal_form(word)
                    break

            object_items = [
                (i, mention)
                for i, (_, pos, mention) in enumerate(analyzed)
                if i > verb_index and pos == "NOUN" and mention is not None
            ]
            if subject is not None:
                if object_items:
                    for index, obj in object_items:
                        preposition = None
                        if index > 0 and self.morph.is_preposition(
                            analyzed[index - 1][0]
                        ):
                            preposition = normalize_word(
                                analyzed[index - 1][0]
                            )
                        obj_case = self.morph.case(analyzed[index][0])
                        relation, label, swap, relation_metadata = (
                            self._verb_relation(
                                action_lemma, preposition, obj_case
                            )
                        )
                        statements.append(
                            self._statement(
                                obj if swap else subject,
                                relation,
                                subject if swap else obj,
                                label,
                                polarity=polarity,
                                is_question=is_question,
                                sentence=sentence,
                                metadata=relation_metadata,
                            )
                        )
                        break
                elif is_question and markers.question_word is not None:
                    relation, label, swap, relation_metadata = (
                        self._verb_relation(action_lemma, None)
                    )
                    obj = self._open_mention(markers.question_word)
                    statements.append(
                        self._statement(
                            obj if swap else subject,
                            relation,
                            subject if swap else obj,
                            label,
                            polarity=polarity,
                            is_question=True,
                            sentence=sentence,
                            metadata=relation_metadata,
                        )
                    )

            # Событие (M13): прошедшее время от первого лица.
            if (
                not is_question
                and subject is not None
                and subject.lemma in {USER_LEMMA, SELF_LEMMA}
                and self.morph.feature(verb_word, "tense") == "past"
                and action_lemma not in _EVENT_EXCLUDED_LEMMAS
            ):
                event_pair = self._best_event_object_pair(
                    [
                        (
                            mention,
                            self._preposition_before(analyzed, index),
                        )
                        for index, mention in object_items
                    ]
                )
                event_object = (
                    event_pair[0] if event_pair is not None else None
                )
                event_time = self._event_time_words(
                    words, verb_index, sentence
                )
                event_day, event_day_label = event_date(
                    event_time, self.clock()
                )
                event = EventInfo(
                    action=action_lemma,
                    action_form=normalize_word(verb_word),
                    object=event_object.lemma if event_object else None,
                    object_form=event_object.form if event_object else None,
                    preposition=(
                        event_pair[1] if event_pair is not None else None
                    ),
                    time=event_time,
                    date=event_day,
                    date_label=event_day_label,
                )
                event_mentions, event_statements = self._event_statements(
                    subject,
                    event,
                    event_object,
                    polarity=polarity,
                    sentence=sentence,
                )
                mentions.extend(event_mentions)
                statements.extend(event_statements)
                events.append(event)

            # M16: «я сегодня и поспал и поел» — сочинительные глаголы
            # делят общее подлежащее. Каждый такой глагол даёт своё
            # событие, а не только первый.
            for index in range(verb_index + 1, len(analyzed)):
                word, pos, _ = analyzed[index]
                if pos != "VERB":
                    continue
                if self.morph.feature(word, "tense") != "past":
                    continue
                action = self.morph.normal_form(word)
                if action in _EVENT_EXCLUDED_LEMMAS:
                    continue
                # Сочинение должно связывать именно глаголы: между «и/а/но»
                # и кандидатом не должно быть другого подлежащего, иначе
                # «я поел, и мама пришла» припишет событие пользователю.
                coordinated = False
                for j in range(verb_index + 1, index):
                    if normalize_word(analyzed[j][0]) not in {"и", "а", "но"}:
                        continue
                    if any(
                        token_pos in {"NOUN", "PRON", "PROPN"}
                        for _, token_pos, _ in analyzed[j + 1 : index]
                    ):
                        continue
                    coordinated = True
                    break
                if not coordinated:
                    continue
                if is_question or subject is None:
                    continue
                next_verb = next(
                    (
                        j
                        for j in range(index + 1, len(analyzed))
                        if analyzed[j][1] in {"VERB", "INFN"}
                    ),
                    len(analyzed),
                )
                extra_objects = [
                    (j, mention)
                    for j, (_, token_pos, mention) in enumerate(
                        analyzed[index + 1 : next_verb],
                        start=index + 1,
                    )
                    if token_pos == "NOUN" and mention is not None
                ]
                event_pair = self._best_event_object_pair(
                    [
                        (
                            mention,
                            self._preposition_before(analyzed, index),
                        )
                        for index, mention in extra_objects
                    ]
                )
                event_object = (
                    event_pair[0] if event_pair is not None else None
                )
                if event_object is not None:
                    statement_index = extra_objects[0][0]
                    preposition = None
                    if statement_index > 0 and self.morph.is_preposition(
                        analyzed[statement_index - 1][0]
                    ):
                        preposition = normalize_word(
                            analyzed[statement_index - 1][0]
                        )
                    obj_case = self.morph.case(analyzed[statement_index][0])
                    relation, label, swap, relation_metadata = (
                        self._verb_relation(action, preposition, obj_case)
                    )
                    statements.append(
                        self._statement(
                            event_object if swap else subject,
                            relation,
                            subject if swap else event_object,
                            label,
                            polarity=polarity,
                            is_question=False,
                            sentence=sentence,
                            metadata=relation_metadata,
                        )
                    )
                event_time = self._event_time_words(words, index, sentence)
                event_day, event_day_label = event_date(
                    event_time, self.clock()
                )
                event = EventInfo(
                    action=action,
                    action_form=normalize_word(word),
                    object=event_object.lemma if event_object else None,
                    object_form=event_object.form if event_object else None,
                    preposition=(
                        event_pair[1] if event_pair is not None else None
                    ),
                    time=event_time,
                    date=event_day,
                    date_label=event_day_label,
                )
                event_mentions, event_statements = self._event_statements(
                    subject,
                    event,
                    event_object,
                    polarity=polarity,
                    sentence=sentence,
                )
                mentions.extend(event_mentions)
                statements.extend(event_statements)
                events.append(event)
        else:
            # Именное сказуемое: «X это Y», «X является Y».
            concepts = [
                mention
                for _, pos, mention in analyzed
                if pos == "NOUN" and mention is not None
            ]
            has_copula = any(
                normalize_word(word) in {"это", "является", "есть", "называется"}
                for word in words
            )
            if has_copula and len(concepts) >= 2:
                statements.append(
                    self._statement(
                        concepts[0],
                        RelationType.IS_A,
                        concepts[-1],
                        "это",
                        polarity=polarity,
                        is_question=is_question,
                        sentence=sentence,
                    )
                )

            properties = [
                mention
                for _, pos, mention in analyzed
                if pos in _PROPERTY_POS and mention is not None
            ]
            if concepts and properties:
                statements.append(
                    self._statement(
                        concepts[0],
                        RelationType.HAS_PROPERTY,
                        properties[0],
                        "свойство",
                        polarity=polarity,
                        is_question=is_question,
                        sentence=sentence,
                    )
                )
            elif first_person and properties:
                statements.append(
                    self._statement(
                        self._user_mention(),
                        RelationType.HAS_PROPERTY,
                        properties[0],
                        "свойство",
                        polarity=polarity,
                        is_question=is_question,
                        sentence=sentence,
                    )
                )

        return mentions, statements, events

    # --- упоминания ----------------------------------------------------

    def _is_abbreviation_form(self, form: str) -> bool:
        text = form.strip()
        if len(text) < 2:
            return False
        match = _ABBREVIATION_RE.match(text)
        return text in azbuka_abbreviations() or bool(
            match is not None and match.end() == len(text)
        )

    def _is_service_lexicon_word(self, word: str) -> bool:
        return self._is_abbreviation_form(word) or is_azbuka_service_term(
            word
        )

    def _abbreviation_mention(self, form: str) -> Mention | None:
        """M48: «ПО», «МГУ» — сокращение, не лемматизируется в «по»."""
        if not self._is_abbreviation_form(form):
            return None
        text = form.strip()
        return Mention(
            lemma=text,
            form=form,
            pos="PROPN",
            node_type=NodeType.PROPERTY,
            features={
                "abbreviation": "true",
                "case_sensitive": "true",
            },
        )

    def _service_word_mention(self, form: str) -> Mention | None:
        """M48: служебное слово как термин («по» в «по — предлог»)."""
        text = form.strip()
        if not text:
            return None
        abbreviation = self._abbreviation_mention(text)
        if abbreviation is not None:
            return abbreviation
        word_class = azbuka_service_class(text)
        if word_class is None:
            return None
        return Mention(
            lemma=normalize_word(text),
            form=form,
            pos=self.morph.pos(text) or "NOUN",
            node_type=NodeType.CONCEPT,
            features={"service_word": word_class},
        )

    def _mention(self, token: SyntaxToken) -> Mention | None:
        abbreviation = self._abbreviation_mention(token.form)
        if abbreviation is not None:
            return abbreviation
        if token.is_noun:
            mention = self._concept(token.form, token.upos, token.feats)
            if mention is not None and token.is_proper_noun:
                # «про Ульяну» → узел «ульяна», а не «ульян» (M26).
                # Лемма UDPipe точнее pymorphy2 для редких имён:
                # «Фобос» pymorphy2 принимает за прилагательное «фобосой»
                # (M33). Если pymorphy2 видит обычное существительное,
                # доверяем его начальной форме (иначе «Ульян»).
                lemma = self.morph.proper_name_lemma(token.form)
                if self.morph.pos(token.form) not in {"NOUN"}:
                    udpipe_lemma = normalize_word(token.lemma or "")
                    if udpipe_lemma and self._is_node_word(udpipe_lemma):
                        lemma = udpipe_lemma
                if lemma and self._is_node_word(lemma):
                    mention = replace(mention, lemma=lemma)
            return mention
        if token.is_adjective:
            return self._property(token.form, token.upos, token.feats)
        return None

    def _phrase_mentions(
        self, phrase: str, *, allow_service: bool = False
    ) -> list[Mention]:
        result: list[Mention] = []
        words = _WORD_RE.findall(phrase)
        single = len(words) == 1
        for word in words:
            normalized = normalize_word(word)
            if normalized in _FIRST_PERSON_FORMS:
                result.append(self._user_mention())
                continue
            if normalized in _SECOND_PERSON_FORMS:
                result.append(self._self_mention())
                continue
            if single and allow_service:
                service = self._service_word_mention(word)
                if service is not None:
                    result.append(service)
                    continue
            if self.morph.is_ordinal(word):
                item = self._ordinal_mention(word)
            else:
                item = self._mention_from_form(word)
            if item is not None:
                result.append(item)
        return result

    def _ordinal_mention(self, form: str) -> Mention | None:
        """Порядковое числительное как часть составного термина (M22).

        «Второе имя» — это узел «второе имя», а не свойство «имя второе».
        """
        lemma = normalize_word(form)
        if not self._is_node_word(lemma):
            return None
        return Mention(
            lemma=lemma,
            form=form,
            pos="ADJF",
            node_type=NodeType.PROPERTY,
            features={"ordinal": "true"},
        )

    def _merge_ordinals(self, mentions: list[Mention]) -> list[Mention]:
        """Склеивает только «порядковое числительное + существительное» (M22)."""
        merged: list[Mention] = []
        index = 0
        while index < len(mentions):
            mention = mentions[index]
            if (
                mention.is_property
                and mention.features.get("ordinal")
                and index + 1 < len(mentions)
                and mentions[index + 1].is_concept
            ):
                noun = mentions[index + 1]
                merged.append(
                    Mention(
                        lemma=f"{normalize_word(mention.form)} {noun.lemma}",
                        form=f"{mention.form} {noun.form}",
                        pos="NOUN",
                        node_type=NodeType.CONCEPT,
                        features=dict(noun.features),
                    )
                )
                index += 2
                continue
            merged.append(mention)
            index += 1
        return merged

    def _context_object_mention(
        self,
        mention: Mention,
        token: SyntaxToken,
    ) -> Mention:
        """Собирает объект контекстного глагола с его amod-термином.

        «ЕГЭ включает профильную математику» — объект ``профильный
        математика`` (как его строит ``_merge_terms``), а не отдельное
        свойство «математика профильная» (M50).
        """
        modifiers: list[Mention] = []
        for child in sorted(token.children, key=lambda item: item.id):
            if child.deprel != "amod" or not child.is_adjective:
                continue
            item = self._mention(child)
            if item is not None:
                modifiers.append(item)
        if not modifiers:
            return mention
        merged = self._merge_terms([*modifiers, mention])
        return merged[-1] if merged else mention

    def _merge_terms(self, mentions: list[Mention]) -> list[Mention]:
        """Склеивает «прилагательное + существительное» в один концепт.

        «чёрная дыра» — это термин, а не свойство «дыра чёрная»
        (DEBT-211). Слияние делается только для имени/подлежащего, не для
        именной части сказуемого.
        """
        merged: list[Mention] = []
        adjectives: list[Mention] = []
        for mention in mentions:
            if mention.is_property:
                adjectives.append(mention)
                continue
            if mention.is_concept and adjectives:
                gender = self.morph.gender(mention.lemma)
                adjective_lemmas = [
                    normalize_word(item.form)
                    if item.features.get("ordinal")
                    else normalize_word(
                        self.morph.inflect_adjective(
                            item.lemma,
                            case="nominative",
                            gender=gender,
                        )
                    )
                    for item in adjectives
                ]
                merged.append(
                    Mention(
                        lemma=" ".join(adjective_lemmas + [mention.lemma]),
                        form=" ".join(
                            [item.form for item in adjectives]
                            + [mention.form]
                        ),
                        pos="NOUN",
                        node_type=NodeType.CONCEPT,
                        features=dict(mention.features),
                    )
                )
                adjectives = []
                continue
            if adjectives:
                merged.extend(adjectives)
                adjectives = []
            merged.append(mention)
        merged.extend(adjectives)
        return merged

    def _definition_term(self, sentence: str) -> Mention | None:
        """Термин из вопроса «Что такое …?» (DEBT-211, M14).

        Возвращает упоминание даже для одного наречия/прилагательного,
        чтобы честно ответить «не знаю, что такое X», а не терять тему.
        """
        match = _DEFINITION_RE.match(sentence.strip())
        term_text: str | None = None
        if match is not None:
            term_text = match.group("term")
        else:
            meta = _META_DEFINITION_RE.match(sentence.strip())
            if meta is not None:
                verb_word = normalize_word(meta.group("verb"))
                if (
                    verb_word in _META_MEANING_FORMS
                    or self.morph.normal_form(verb_word)
                    in _META_MEANING_LEMMAS
                ):
                    rest = meta.group("rest").strip(" ?!.,;:")
                    rest_words = _WORD_RE.findall(rest)
                    if rest_words and all(
                        self.morph.pos(word) in _META_TERM_POS
                        for word in rest_words
                    ):
                        term_text = rest
            if term_text is None and (
                sentence.rstrip().endswith("?")
                or self._is_command((sentence,))
            ):
                cue = _DEFINITION_CUE_RE.search(sentence)
                if cue is not None:
                    term_text = cue.group("term")
        if term_text is None:
            return None
        words = _WORD_RE.findall(term_text)
        if not words:
            return None

        merged = self._merge_terms(self._phrase_mentions(term_text))
        termish = (NodeType.CONCEPT, NodeType.SELF, NodeType.USER)
        term = next(
            (
                item
                for item in merged
                if item.node_type in termish and " " in item.lemma
            ),
            None,
        )
        if term is None:
            term = next(
                (item for item in merged if item.node_type in termish), None
            )
        if term is None and len(words) == 1:
            word = words[0]
            term = self._service_word_mention(word)
            pos = self.morph.pos(word)
            if term is None and pos in _SYNONYM_POS:
                term = self._synonym_mention(word, pos)
            elif term is None and pos in {"INFN", "VERB", "PRTF", "PRTS"}:
                lemma = self.morph.normal_form(word)
                if self._is_node_word(lemma):
                    term = Mention(
                        lemma=lemma,
                        form=word,
                        pos=pos,
                        node_type=NodeType.CONCEPT,
                        features={"definition_term": "true"},
                    )
        if term is None:
            return None
        features = dict(term.features)
        features["definition_term"] = "true"
        return replace(term, features=features)

    def _mention_from_form(
        self, form: str, pos: str | None = None
    ) -> Mention | None:
        abbreviation = self._abbreviation_mention(form)
        if abbreviation is not None:
            return abbreviation
        pos = pos or self.morph.pos(form)
        if pos == "NOUN":
            return self._concept(form, pos, {})
        if pos in _PROPERTY_POS:
            return self._property(form, pos, {})
        latin_match = _LATIN_WORD_RE.match(form)
        if (
            latin_match is not None
            and latin_match.end() == len(form)
            and len(form) >= 3
        ):
            # M45: латиница без лемматизации. «Bioshock» — термин, а не
            # опечатка и не повод искать похожее русское слово.
            lemma = normalize_word(form)
            if self._is_node_word(lemma):
                return Mention(
                    lemma=lemma,
                    form=form,
                    pos="NOUN",
                    node_type=NodeType.CONCEPT,
                    features={"latin": "true"},
                )
        return None

    def _concept(
        self, form: str, pos: str, features: dict[str, str]
    ) -> Mention | None:
        lemma = self.morph.normal_form(form, pos)
        if not self._is_node_word(lemma):
            return None
        return Mention(
            lemma=lemma,
            form=form,
            pos=pos,
            node_type=NodeType.CONCEPT,
            features=dict(features),
        )

    def _property(
        self, form: str, pos: str, features: dict[str, str]
    ) -> Mention | None:
        lemma = self.morph.normal_form(form, pos)
        if not self._is_node_word(lemma):
            return None
        return Mention(
            lemma=lemma,
            form=form,
            pos=pos,
            node_type=NodeType.PROPERTY,
            features=dict(features),
        )

    def _is_node_word(self, lemma: str) -> bool:
        if len(lemma) < 2:
            return False
        if lemma in _GREETING_LEMMAS or lemma in _EMOTION_LEMMAS:
            return False
        if lemma in _QUESTION_WORDS or lemma in _UNCERTAINTY_WORDS:
            return False
        if lemma in {"это", "этот", "который", "весь", "свой", "мой", "твой"}:
            return False
        # M48: служебные слова, междометия и мета-лексика — не сущности мира.
        folded = normalize_word(lemma)
        if (
            is_azbuka_meta(folded)
            or folded in azbuka_meta_single_words()
            or folded in azbuka_service_words()
            or folded in azbuka_interjections()
        ):
            return False
        return True

    # --- дедупликация --------------------------------------------------

    def _dedupe_mentions(self, mentions: list[Mention]) -> list[Mention]:
        seen: dict[tuple[str, NodeType], Mention] = {}
        for mention in mentions:
            # «часть» — служебное слово отношения, не самостоятельный концепт.
            if mention.lemma in _PART_LEMMAS:
                continue
            key = (mention.lemma.casefold(), mention.node_type)
            existing = seen.get(key)
            if existing is None:
                seen[key] = mention
            elif (
                "description" in mention.features
                and "description" not in existing.features
            ):
                # Описание собирается в именной части сказуемого, но
                # синтаксис мог встретить тот же узел раньше (M12 фаза 5).
                seen[key] = replace(
                    existing,
                    features={
                        **existing.features,
                        "description": mention.features["description"],
                    },
                )
            elif (
                "definition_term" in mention.features
                and "definition_term" not in existing.features
            ):
                # «Что такое наречие?»: пометка термина приходит позже
                # обычного упоминания (M14).
                seen[key] = replace(
                    existing,
                    features={
                        **existing.features,
                        "definition_term": "true",
                    },
                )
        return list(seen.values())

    def _dedupe_statements(
        self, statements: list[Statement]
    ) -> list[Statement]:
        seen: dict[tuple[str, RelationType, str, str], Statement] = {}
        for statement in statements:
            key = (
                statement.subject.lemma.casefold(),
                statement.relation,
                statement.object.lemma.casefold(),
                statement.label,
            )
            seen.setdefault(key, statement)
        return list(seen.values())
