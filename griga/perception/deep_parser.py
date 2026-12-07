"""Символьный Deep Parser: длинный текст → факты без LLM (M31).

Парсер не использует нейросети: только UDPipe, pymorphy2 и детерминированные
правила. Каждый факт сохраняет ``source_text`` — предложение, из которого он
извлечён, поэтому результат можно проверить вручную.

Три сложные конструкции, которые разбирает модуль поверх
:class:`~griga.perception.parser.PerceptionParser`:

- относительные придаточные (``acl:relcl``): «специалист, который передаёт
  знания» → ``специалист --передавать--> знание``;
- причинно-следственные связи (``advcl`` + ``mark``): «я промок, потому что
  шёл дождь» → ``дождь --CAUSES--> промокнуть``;
- кореференция местоимений: «Я увидел кота. Он был чёрным» → факт о коте.

Простые предложения делегируются родительскому парсеру, поэтому DeepParser
не дублирует уже написанные правила.
"""

from __future__ import annotations

import re

from griga.config import Config
from griga.graph.node import NodeType
from griga.graph.relations import RelationType
from griga.perception.models import (
    Markers,
    Mention,
    ParseResult,
    Polarity,
    SpeechAct,
    Statement,
)
from griga.perception.morphology import Morphology, normalize_word
from griga.perception.parser import PerceptionParser
from griga.perception.syntax import (
    DependencyParser,
    SyntaxToken,
    SyntaxTree,
)

# Точка/вопрос/восклицание + пробел + заглавная буква. Сокращения
# («т.е.», «г.», «ул.») склеиваются обратно в _split_sentences.
_SENTENCE_BOUNDARY_RE = re.compile(
    r"(?<=[.!?…])\s+(?=[A-ZА-ЯЁ«\"„(])"
)
_ABBREVIATIONS = frozenset(
    {
        "т.е.",
        "т.д.",
        "т.п.",
        "т.к.",
        "др.",
        "напр.",
        "рис.",
        "см.",
        "г.",
        "ул.",
        "д.",
        "стр.",
        "им.",
        "проф.",
        "акад.",
        "доц.",
    }
)
_THIRD_PERSON_PRONOUNS = frozenset({"он", "она", "оно", "они"})
_CAUSE_MARKERS = frozenset({"потому", "поскольку", "так"})
_VERB_POS = frozenset({"VERB", "INFN", "PRTF", "PRTS", "GRND"})
# Дата в имени события: «поел_2026-12-07». В документе дата разбора не
# имеет смысла, поэтому такие узлы не попадают в граф (M31).
_DATE_STAMPED_EVENT_RE = re.compile(r"_\d{4}-\d{2}-\d{2}(?:_\d{2}:\d{2})?$")
# Служебные части речи, которые не должны становиться узлами графа.
_FUNCTION_POS = frozenset({"ADP", "CCONJ", "SCONJ", "PART", "INTJ"})


class _CachingSyntax:
    """Кэш деревьев UDPipe на время одного ingest.

    Родительский ``PerceptionParser.parse`` и DeepParser просят дерево
    одного и того же предложения. Без кэша UDPipe разбирал бы текст дважды.
    """

    def __init__(self, inner: DependencyParser) -> None:
        self._inner = inner
        self._cache: dict[str, SyntaxTree | None] = {}

    def parse(self, text: str) -> SyntaxTree | None:
        if text not in self._cache:
            self._cache[text] = self._inner.parse(text)
        return self._cache[text]


class DeepParser(PerceptionParser):
    """Детерминированный парсер длинных текстов (M31)."""

    def __init__(
        self,
        config: Config | None = None,
        *,
        morph: Morphology | None = None,
        syntax: DependencyParser | None = None,
        clock=None,
    ) -> None:
        super().__init__(
            config,
            morph=morph,
            syntax=syntax,
            clock=clock,
        )
        if self.syntax is not None:
            self.syntax = _CachingSyntax(self.syntax)

    # --- публичный вход ------------------------------------------------

    def parse_deep(self, text: str) -> ParseResult:
        """Разбирает длинный текст и возвращает только проверенные факты.

        Нейросети не вызываются: метод работает только с UDPipe и
        pymorphy2. Каждый факт хранит исходное предложение в
        ``source_text``.
        """
        raw = " ".join(text.replace("\u00a0", " ").split())
        if not raw:
            return ParseResult(
                text=text,
                markers=Markers(speech_act=SpeechAct.UNKNOWN),
            )

        sentences = self._split_sentences(raw)
        mentions: list[Mention] = []
        statements: list[Statement] = []
        unknown_words: list[str] = []
        seen_unknown: set[str] = set()
        previous_tree: SyntaxTree | None = None

        for sentence in sentences:
            resolved = self._resolve_coreference(sentence, previous_tree)
            parsed = super().parse(resolved)
            mentions.extend(parsed.nodes)
            for word in parsed.unknown_words:
                key = normalize_word(word)
                if key and key not in seen_unknown:
                    seen_unknown.add(key)
                    unknown_words.append(word)

            tree = (
                self.syntax.parse(resolved)
                if self.syntax is not None
                else None
            )
            extra_statements: list[Statement] = []
            if tree is not None:
                extra_mentions, extra_statements = (
                    self._extract_complex_relations(tree, resolved)
                )
                mentions.extend(extra_mentions)

            # Правила Deep Parser идут первыми: при дедупликации у факта
            # остаётся полное исходное предложение, а не обрывок, который
            # собрал родительский парсер (M31).
            statements.extend(extra_statements)
            statements.extend(parsed.statements)

            previous_tree = tree

        facts = [
            statement
            for statement in statements
            if statement.is_fact
            and not self._is_noise_statement(statement)
        ]
        return ParseResult(
            text=raw,
            nodes=tuple(self._dedupe_mentions(mentions)),
            statements=tuple(self._dedupe_statements(facts)),
            unknown_words=tuple(unknown_words),
            markers=Markers(speech_act=SpeechAct.STATEMENT),
            sentences=sentences,
        )

    # --- сегментация ----------------------------------------------------

    def _split_sentences(self, text: str) -> tuple[str, ...]:
        """Делит текст на предложения, не разрывая сокращения."""
        normalized = " ".join(text.split())
        if not normalized:
            return ()
        parts = _SENTENCE_BOUNDARY_RE.split(normalized)
        merged: list[str] = []
        for part in parts:
            part = part.strip()
            if not part:
                continue
            if merged and self._ends_with_abbreviation(merged[-1]):
                merged[-1] = f"{merged[-1]} {part}"
            else:
                merged.append(part)
        return tuple(merged)

    @staticmethod
    def _ends_with_abbreviation(text: str) -> bool:
        last = text.rsplit(" ", 1)[-1].casefold()
        return last in _ABBREVIATIONS

    # --- кореференция ---------------------------------------------------

    def _resolve_coreference(
        self,
        sentence: str,
        previous_tree: SyntaxTree | None,
    ) -> str:
        """«Он был чёрным» → «Кот был чёрным» по предыдущему предложению."""
        if previous_tree is None:
            return sentence
        match = re.match(r"^([«\"„(]*)([А-Яа-яЁё]+)", sentence)
        if match is None:
            return sentence
        word = match.group(2)
        if normalize_word(word) not in _THIRD_PERSON_PRONOUNS:
            return sentence

        number = self.morph.number(word)
        gender = self.morph.gender(word)
        antecedent = self._find_antecedent(
            previous_tree,
            gender=gender,
            number=number,
        )
        if antecedent is None:
            return sentence

        replacement = self.morph.inflect_noun(antecedent.form)
        if not replacement:
            return sentence
        if word[0].isupper():
            replacement = replacement.capitalize()
        start, end = match.span(2)
        return f"{sentence[:start]}{replacement}{sentence[end:]}"

    def _find_antecedent(
        self,
        tree: SyntaxTree,
        *,
        gender: str | None,
        number: str | None,
    ) -> SyntaxToken | None:
        for token in reversed(tree.nouns):
            if number and self.morph.number(token.form) != number:
                continue
            if (
                number != "plur"
                and gender
                and self.morph.gender(token.form) != gender
            ):
                continue
            if not self._is_node_word(normalize_word(token.form)):
                continue
            return token
        return None

    # --- сложные связи --------------------------------------------------

    def _extract_complex_relations(
        self,
        tree: SyntaxTree,
        sentence: str,
    ) -> tuple[list[Mention], list[Statement]]:
        mentions: list[Mention] = []
        statements: list[Statement] = []
        self._relative_clause_relations(
            tree, sentence, mentions, statements
        )
        self._causal_relations(tree, sentence, mentions, statements)
        return mentions, statements

    def _relative_clause_relations(
        self,
        tree: SyntaxTree,
        sentence: str,
        mentions: list[Mention],
        statements: list[Statement],
    ) -> None:
        """``acl:relcl``: «специалист, который передаёт знания»."""
        for token in tree.tokens:
            if token.deprel != "acl:relcl":
                continue
            if not self._is_verb(token):
                continue
            head = tree.token(token.head)
            if head is None or not head.is_noun:
                continue
            obj = tree.object_of(token)
            if obj is None:
                continue

            subject = self._nominal_mention(head)
            obj_mention = self._mention(obj)
            if subject is None or obj_mention is None:
                continue

            label = self._verb_lemma(token)
            preposition = obj.preposition
            if preposition:
                label = f"{label}_{normalize_word(preposition)}"
            statement = self._statement(
                subject,
                RelationType.RELATED_TO,
                obj_mention,
                label,
                polarity=Polarity.ASSERTED,
                is_question=False,
                sentence=sentence,
                metadata={"rule": "acl:relcl"},
            )
            mentions.extend((subject, obj_mention))
            statements.append(statement)

    def _causal_relations(
        self,
        tree: SyntaxTree,
        sentence: str,
        mentions: list[Mention],
        statements: list[Statement],
    ) -> None:
        """``advcl`` + ``mark``: причина → CAUSES → следствие."""
        cause, effect = self._causal_pair(tree)
        if cause is None or effect is None:
            return

        cause_mention = self._cause_mention(cause, tree)
        effect_mention = self._effect_mention(effect)
        if cause_mention is None or effect_mention is None:
            return
        if cause_mention.lemma.casefold() == effect_mention.lemma.casefold():
            return

        statement = self._statement(
            cause_mention,
            RelationType.CAUSES,
            effect_mention,
            RelationType.CAUSES.label_ru,
            polarity=Polarity.ASSERTED,
            is_question=False,
            sentence=sentence,
            metadata={"rule": "advcl:cause"},
        )
        mentions.extend((cause_mention, effect_mention))
        statements.append(statement)

    def _causal_pair(
        self, tree: SyntaxTree
    ) -> tuple[SyntaxToken | None, SyntaxToken | None]:
        for token in tree.tokens:
            if token.deprel != "mark":
                continue
            form = normalize_word(token.form)
            if form not in _CAUSE_MARKERS:
                continue
            if form == "так" and not any(
                child.deprel == "fixed"
                and normalize_word(child.form) == "как"
                for child in token.children
            ):
                continue
            cause = tree.token(token.head)
            if cause is None:
                continue
            effect = tree.token(cause.head)
            if effect is None:
                continue
            return cause, effect

        # «… из-за дождя»: причина — существительное при предлоге.
        for token in tree.tokens:
            if token.upos != "ADP":
                continue
            if normalize_word(token.form) != "из-за":
                continue
            cause = tree.token(token.head)
            if cause is None:
                continue
            effect = tree.token(cause.head)
            if effect is None:
                continue
            if self._is_verb(effect):
                return cause, effect
        return None, None

    def _cause_mention(
        self,
        cause: SyntaxToken,
        tree: SyntaxTree,
    ) -> Mention | None:
        if self._is_verb(cause):
            subject = tree.subject_of(cause)
            if subject is not None:
                mention = self._nominal_mention(subject)
                if mention is not None:
                    return mention
            # «в ядре идёт синтез»: синтез — obj, а не nsubj, но именно
            # он является сущностью-причиной.
            object_token = tree.object_of(cause)
            if object_token is not None:
                mention = self._nominal_mention(object_token)
                if mention is not None:
                    return mention
            return self._token_event_mention(cause)
        # «температура ядра очень высокая»: причина — подлежащее
        # прилагательного, а не само свойство «высокий».
        subject = tree.subject_of(cause)
        if subject is not None:
            mention = self._nominal_mention(subject)
            if mention is not None:
                return mention
        return self._mention(cause) or self._token_event_mention(cause)

    def _effect_mention(self, effect: SyntaxToken) -> Mention | None:
        if self._is_verb(effect):
            return self._token_event_mention(effect)
        mention = self._mention(effect)
        if mention is not None:
            return mention
        return self._token_event_mention(effect)

    def _token_event_mention(self, token: SyntaxToken) -> Mention | None:
        """Узел события из токена-глагола (не путать с ``EventInfo``)."""
        form = token.form
        lemma = self._verb_lemma(token)
        if not self._is_node_word(lemma):
            return None
        return Mention(
            lemma=lemma,
            form=form,
            pos="VERB",
            node_type=NodeType.EVENT,
            features={
                "action": lemma,
                "action_form": normalize_word(form),
            },
        )

    def _is_verb(self, token: SyntaxToken) -> bool:
        return token.is_verb or self.morph.pos(token.form) in _VERB_POS

    def _verb_lemma(self, token: SyntaxToken) -> str:
        if self._is_verb(token):
            return self.morph.normal_form(token.form)
        return normalize_word(token.lemma or token.form)

    # --- очистка --------------------------------------------------------

    def _is_noise_statement(self, statement: Statement) -> bool:
        subject = statement.subject
        obj = statement.object
        if not self._is_clean_mention(subject):
            return True
        if not self._is_clean_mention(obj):
            return True
        # Событие с датой разбора («светит_2026-12-07») — артефакт
        # диалогового парсера, а не факт из текста (M31).
        if self._is_date_stamped_event(subject) or self._is_date_stamped_event(
            obj
        ):
            return True
        if (
            subject.lemma.casefold() == obj.lemma.casefold()
            and statement.relation is not RelationType.SYNONYM
        ):
            return True
        # «Я промок» UDPipe иногда тегирует как «пользователь работает
        # промокнуть»: профессия не может быть глаголом.
        if (
            statement.relation
            in {RelationType.WORKS_AS, RelationType.WORKS_IN}
            and self.morph.pos(obj.lemma) in _VERB_POS
        ):
            return True
        return False

    @staticmethod
    def _is_date_stamped_event(mention: Mention) -> bool:
        return (
            mention.node_type is NodeType.EVENT
            and _DATE_STAMPED_EVENT_RE.search(mention.lemma) is not None
        )

    def _is_clean_mention(self, mention: Mention) -> bool:
        lemma = normalize_word(mention.lemma)
        if len(lemma) < 2:
            return False
        if mention.pos in _FUNCTION_POS:
            return False
        if (
            mention.node_type is NodeType.CONCEPT
            and self.morph.is_function(lemma)
        ):
            return False
        return True
