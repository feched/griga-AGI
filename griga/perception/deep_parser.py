"""Символьный Deep Parser: длинный текст → факты без внешних сервисов (M31).

Парсер не использует нейросети: только UDPipe, pymorphy2 и детерминированные
правила. Каждый факт сохраняет ``source_text`` — предложение, из которого он
извлечён, поэтому результат можно проверить вручную.

Сложные конструкции, которые разбирает модуль поверх
:class:`~griga.perception.parser.PerceptionParser`:

- относительные придаточные (``acl:relcl``): «специалист, который передаёт
  знания» → ``специалист --передавать--> знание``;
- причинно-следственные связи (``advcl`` + ``mark``): «я промок, потому что
  шёл дождь» → ``дождь --CAUSES--> промокнуть``;
- кореференция местоимений: «Я увидел кота. Он был чёрным» → факт о коте.

Четвёртое правило — владение (M33): «У Марса есть спутники» →
``спутник --RELATED_TO--> марс``, а приложение «спутники Фобос и Деймос»
даёт отдельные узлы имён.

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
    SELF_LEMMA,
    USER_LEMMA,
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
# M33: глаголы владения. «Есть» в значении «имеется» UDPipe лемматизирует
# как «быть», поэтому проверяем поверхностную форму отдельно.
_POSSESSION_VERB_LEMMAS = frozenset(
    {"иметь", "обладать", "включать", "содержать", "насчитывать"}
)
_POSSESSION_EST_FORMS = frozenset({"есть", "имеется", "имеются"})
_POSSESSIVE_PRONOUN_RE = re.compile(
    r"(?<![А-Яа-яЁё])(у)\s+(него|неё|нее|них)(?![А-Яа-яЁё])",
    re.IGNORECASE,
)
# Дата в имени события: «поел_2026-12-07». В документе дата разбора не
# имеет смысла, поэтому такие узлы не попадают в граф (M31).
_DATE_STAMPED_EVENT_RE = re.compile(r"_\d{4}-\d{2}-\d{2}(?:_\d{2}:\d{2})?$")
# Служебные части речи, которые не должны становиться узлами графа.
_FUNCTION_POS = frozenset({"ADP", "CCONJ", "SCONJ", "PART", "INTJ"})
# M36: предлоги, которые делят факт на два ребра, а не склеивают его в
# «планета солнце»: «планета от Солнца» → is_a планета + related_to Солнце.
_PREPOSITIONAL_LABELS = frozenset(
    {
        "от",
        "из",
        "с",
        "на",
        "в",
        "во",
        "из-за",
        "около",
        "для",
        "под",
        "над",
        "между",
        "при",
        "после",
        "до",
    }
)
# M36: «поэтому» связывает две части сложного предложения как CAUSES.
_EFFECT_MARKERS = frozenset({"поэтому"})
# Служебные глаголы следствия: «происходит извержение» — следствие
# «извержение», а не событие «происходить» (M41).
_LIGHT_EFFECT_VERBS = frozenset(
    {"происходить", "произойти", "случаться", "случиться", "быть", "стать"}
)
# M40: числительные словами для количества в фактах владения.
_NUMBER_WORDS = {
    "ноль": 0,
    "один": 1,
    "одна": 1,
    "одно": 1,
    "два": 2,
    "две": 2,
    "три": 3,
    "четыре": 4,
    "пять": 5,
    "шесть": 6,
    "семь": 7,
    "восемь": 8,
    "девять": 9,
    "десять": 10,
    "одиннадцать": 11,
    "двенадцать": 12,
    "тринадцать": 13,
    "четырнадцать": 14,
    "пятнадцать": 15,
    "шестнадцать": 16,
    "семнадцать": 17,
    "восемнадцать": 18,
    "девятнадцать": 19,
    "двадцать": 20,
    "тридцать": 30,
    "сорок": 40,
    "пятьдесят": 50,
    "шестьдесят": 60,
    "семьдесят": 70,
    "восемьдесят": 80,
    "девяносто": 90,
    "сто": 100,
    "тысяча": 1000,
}


def _number_value(raw: str) -> str | None:
    """«3» / «три» → ``"3"``; нечисловое слово → ``None``."""
    word = normalize_word(raw)
    if not word:
        return None
    if word.isdigit():
        return str(int(word))
    value = _NUMBER_WORDS.get(word)
    return None if value is None else str(value)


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
        session_meta: object | None = None,
    ) -> None:
        super().__init__(
            config,
            morph=morph,
            syntax=syntax,
            clock=clock,
            session_meta=session_meta,
        )
        if self.syntax is not None:
            self.syntax = _CachingSyntax(self.syntax)

    # --- публичный вход ------------------------------------------------

    def parse_deep(self, text: str, *, source: str = "user") -> ParseResult:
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
        compound_components: dict[str, set[str]] = {}
        previous_tree: SyntaxTree | None = None

        for sentence in sentences:
            resolved = self._resolve_possessive_pronoun(
                sentence, previous_tree
            )
            resolved = self._resolve_coreference(resolved, previous_tree)
            parsed = super().parse(resolved, source=source)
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
            base_statements = list(parsed.statements)
            if tree is not None:
                extra_mentions, extra_statements, components = (
                    self._extract_complex_relations(
                        tree, resolved, base_statements, previous_tree
                    )
                )
                mentions.extend(extra_mentions)
                compound_components[resolved] = components
                base_statements = self._refine_base_statements(
                    base_statements, extra_statements, tree, components
                )
                # M44: «сплю около восьми часов» — число при
                # существительном теряется в базовом разборе, хотя
                # Верификатору и ответу «сколько» оно нужно.
                self._attach_counts(extra_statements, tree)
                self._attach_counts(base_statements, tree)

            # Правила Deep Parser идут первыми: при дедупликации у факта
            # остаётся полное исходное предложение, а не обрывок, который
            # собрал родительский парсер (M31).
            statements.extend(extra_statements)
            statements.extend(base_statements)

            previous_tree = tree

        facts = [
            statement
            for statement in statements
            if statement.is_fact
            and not self._is_noise_statement(statement)
        ]
        facts = self._drop_component_facts(facts, compound_components)
        facts = self._drop_reversed_instance_facts(facts)
        facts = self._drop_duplicate_possession_facts(facts)
        unique_facts = self._dedupe_statements(facts)
        unique_nodes = self._drop_orphan_mentions(
            self._drop_typo_instance_mentions(
                self._dedupe_mentions(mentions),
                unique_facts,
            ),
            unique_facts,
        )
        # Имя, которое DeepParser уже сделал узлом, не показываем как
        # непонятое слово: «Фобос» — это спутник Марса, а не опечатка.
        known = {normalize_word(mention.lemma) for mention in unique_nodes}
        unknown_words = [
            word
            for word in unknown_words
            if normalize_word(word) not in known
        ]
        return ParseResult(
            text=raw,
            nodes=tuple(unique_nodes),
            statements=tuple(unique_facts),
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

    def _resolve_possessive_pronoun(
        self,
        sentence: str,
        previous_tree: SyntaxTree | None,
    ) -> str:
        """«У него есть спутники» → «У Марса есть спутники» (M33).

        Обычная кореференция смотрит только на местоимение в начале
        предложения, но посессивная конструкция прячет его после «у».
        """
        if previous_tree is None:
            return sentence
        match = _POSSESSIVE_PRONOUN_RE.search(sentence)
        if match is None:
            return sentence

        pronoun = match.group(2)
        number = self.morph.number(pronoun)
        gender = self.morph.gender(pronoun)
        antecedent = self._find_possessor_antecedent(
            previous_tree,
            gender=gender,
            number=number,
        )
        if antecedent is None:
            return sentence

        lemma = normalize_word(antecedent.lemma or antecedent.form)
        if not lemma or not self._is_node_word(lemma):
            lemma = self.morph.proper_name_lemma(antecedent.form)
        replacement = self.morph.inflect_noun(
            lemma,
            case="genitive",
            number=number or "singular",
        )
        if not replacement:
            return sentence
        if antecedent.form[:1].isupper():
            replacement = replacement[:1].upper() + replacement[1:]
        return (
            f"{sentence[:match.start(2)]}"
            f"{replacement}"
            f"{sentence[match.end(2):]}"
        )

    def _find_possessor_antecedent(
        self,
        tree: SyntaxTree,
        *,
        gender: str | None,
        number: str | None,
    ) -> SyntaxToken | None:
        """Кто «он/она/они» в предыдущем предложении: тема, а не хвост.

        Сначала подлежащее корня («Марс — планета» → Марс), затем само
        имя, затем ближайшее подходящее существительное.
        """

        def matches(token: SyntaxToken) -> bool:
            if not token.is_noun:
                return False
            if not self._is_node_word(
                normalize_word(token.lemma or token.form)
            ):
                return False
            if number and self.morph.number(token.form) != number:
                return False
            if (
                number != "plur"
                and gender
                and self.morph.gender(token.form) != gender
            ):
                return False
            return True

        root = tree.root
        if root is not None:
            subject = tree.subject_of(root)
            if subject is not None and matches(subject):
                return subject
            if root.is_noun and matches(root):
                return root

        for token in reversed(tree.nouns):
            if token.is_proper_noun and matches(token):
                return token
        for token in reversed(tree.nouns):
            if matches(token):
                return token
        return None

    # --- сложные связи --------------------------------------------------

    def _extract_complex_relations(
        self,
        tree: SyntaxTree,
        sentence: str,
        base_statements: list[Statement],
        previous_tree: SyntaxTree | None = None,
    ) -> tuple[list[Mention], list[Statement], set[str]]:
        mentions: list[Mention] = []
        statements: list[Statement] = []
        compounds = self._compound_mentions(tree)
        components: set[str] = set()
        for token_id in compounds:
            head_token = tree.token(token_id)
            if head_token is None:
                continue
            components.add(normalize_word(head_token.lemma or head_token.form))
            for child in head_token.children:
                if (
                    self._is_real_noun(child)
                    and not child.is_proper_noun
                    and not child.preposition
                    and child.deprel in {"nmod", "compound", "flat"}
                ):
                    components.add(normalize_word(child.lemma or child.form))
        self._relative_clause_relations(
            tree, sentence, mentions, statements
        )
        self._quantity_relations(tree, sentence, mentions, statements)
        self._causal_relations(tree, sentence, mentions, statements)
        self._conditional_relations(tree, sentence, mentions, statements)
        self._help_relations(
            tree, sentence, previous_tree, mentions, statements
        )
        self._possession_relations(tree, sentence, mentions, statements)
        self._prepositional_relations(
            tree, sentence, compounds, mentions, statements
        )
        self._genitive_relations(tree, sentence, mentions, statements)
        self._comparative_property_relations(
            tree, sentence, mentions, statements
        )
        self._verb_object_relations(
            tree, sentence, base_statements, compounds, mentions, statements
        )
        return mentions, statements, components

    # --- M36: предлоги, составные термины, поэтому ----------------------

    def _is_real_noun(self, token: SyntaxToken) -> bool:
        """Существительное и по UDPipe, и по pymorphy2 (M36).

        Слабая модель иногда называет глагол «махнула» существительным
        в родительном падеже. Тогда «хвостик махнула» становился составным
        термином. Морфология pymorphy2 служит вторым голосом.
        """
        return token.is_noun and self.morph.pos(token.form) == "NOUN"

    def _compound_mentions(
        self, tree: SyntaxTree
    ) -> dict[int, Mention]:
        """«Оксид железа» — один концепт, а не два узла (M36).

        Составным считается существительное с одним зависимым
        существительным в родительном падеже без предлога. Имена
        собственные («Атмосфера Марса») сюда не входят: это владение,
        а не термин.
        """
        result: dict[int, Mention] = {}
        for head in tree.nouns:
            if not self._is_real_noun(head):
                continue
            modifiers = [
                child
                for child in head.children
                if self._is_real_noun(child)
                and not child.is_proper_noun
                and not child.preposition
                and child.deprel in {"nmod", "compound", "flat"}
            ]
            if len(modifiers) != 1:
                continue
            modifier = modifiers[0]
            head_lemma = normalize_word(head.lemma or head.form)
            modifier_form = normalize_word(modifier.form)
            if not self._is_node_word(head_lemma):
                continue
            if not self._is_node_word(modifier_form):
                continue
            lemma = f"{head_lemma} {modifier_form}"
            result[head.id] = Mention(
                lemma=lemma,
                form=f"{head.form} {modifier.form}",
                pos="NOUN",
                node_type=NodeType.CONCEPT,
                features=dict(head.feats),
            )
        return result

    def _sentence_topic(self, tree: SyntaxTree) -> Mention | None:
        """О ком предложение: «Марс — это планета» → Марс (M36)."""
        root = tree.root
        if root is not None:
            subject = tree.subject_of(root)
            if subject is not None and subject.is_noun:
                return self._nominal_mention(subject)
            for child in root.children:
                if child.deprel == "parataxis" and child.is_noun:
                    mention = self._nominal_mention(child)
                    if mention is not None:
                        return mention
            if subject is not None:
                mention = self._topic_mention(subject)
                if mention is not None:
                    return mention
        for token in tree.tokens:
            if token.is_proper_noun:
                mention = self._nominal_mention(token)
                if mention is not None:
                    return mention
        return None

    def _topic_mention(self, token: SyntaxToken) -> Mention | None:
        """Подлежащее-существительное или субстантивированное слово.

        «Учёные» UDPipe видит как ADJ, но в графе это концепт «ученый».
        """
        if token.is_noun:
            return self._nominal_mention(token)
        lemma = normalize_word(token.lemma or token.form)
        if not self._is_node_word(lemma):
            return None
        return Mention(
            lemma=lemma,
            form=token.form,
            pos="NOUN",
            node_type=NodeType.CONCEPT,
            features=dict(token.feats),
        )

    def _prepositional_relations(
        self,
        tree: SyntaxTree,
        sentence: str,
        compounds: dict[int, Mention],
        mentions: list[Mention],
        statements: list[Statement],
    ) -> None:
        """Предлог делит факт: «планета от Солнца» → два ребра (M36)."""
        topic = self._sentence_topic(tree)
        for token in tree.tokens:
            preposition = normalize_word(token.preposition or "")
            if preposition not in _PREPOSITIONAL_LABELS:
                continue
            if token.deprel not in {"nmod", "obl"}:
                continue
            head = tree.token(token.head)
            if head is None or not head.is_noun:
                continue
            obj = compounds.get(token.id) or self._nominal_mention(token)
            if obj is None:
                continue
            if head.deprel in {"root", "advcl"} or head.id == (
                tree.root.id if tree.root is not None else -1
            ):
                subject = topic
            else:
                subject = compounds.get(head.id) or self._nominal_mention(
                    head
                )
            if subject is None:
                continue
            if normalize_word(subject.lemma) == normalize_word(obj.lemma):
                continue
            statements.append(
                self._statement(
                    subject,
                    RelationType.RELATED_TO,
                    obj,
                    preposition,
                    polarity=Polarity.ASSERTED,
                    is_question=False,
                    sentence=sentence,
                    metadata={"rule": "preposition"},
                )
            )
            mentions.extend((subject, obj))

    def _genitive_relations(
        self,
        tree: SyntaxTree,
        sentence: str,
        mentions: list[Mention],
        statements: list[Statement],
    ) -> None:
        """«Атмосфера Марса» → атмосфера --related_to--> марс (M36)."""
        for token in tree.tokens:
            if token.deprel != "nmod":
                continue
            if token.preposition or not token.is_proper_noun:
                continue
            head = tree.token(token.head)
            if head is None or not head.is_noun:
                continue
            subject = self._nominal_mention(head)
            obj = self._nominal_mention(token)
            if subject is None or obj is None:
                continue
            if normalize_word(subject.lemma) == normalize_word(obj.lemma):
                continue
            statements.append(
                self._statement(
                    subject,
                    RelationType.RELATED_TO,
                    obj,
                    "чей",
                    polarity=Polarity.ASSERTED,
                    is_question=False,
                    sentence=sentence,
                    metadata={"rule": "genitive"},
                )
            )
            mentions.extend((subject, obj))

    def _comparative_property_relations(
        self,
        tree: SyntaxTree,
        sentence: str,
        mentions: list[Mention],
        statements: list[Statement],
    ) -> None:
        """«Известен как Красная планета» → марс --свойство--> красный."""
        root = tree.root
        if root is None or not root.is_adjective:
            return
        subject_token = tree.subject_of(root)
        subject = self._topic_mention(subject_token) if subject_token else None
        if subject is None:
            return
        for child in root.children:
            if child.deprel != "advcl" or not child.is_noun:
                continue
            if not any(
                nested.deprel == "mark"
                and normalize_word(nested.form) == "как"
                for nested in child.children
            ):
                continue
            for nested in child.children:
                if nested.deprel != "amod":
                    continue
                property_mention = self._mention(nested)
                if property_mention is None:
                    continue
                statements.append(
                    self._statement(
                        subject,
                        RelationType.HAS_PROPERTY,
                        property_mention,
                        "свойство",
                        polarity=Polarity.ASSERTED,
                        is_question=False,
                        sentence=sentence,
                        metadata={"rule": "comparative_property"},
                    )
                )
                mentions.extend((subject, property_mention))

    def _verb_object_relations(
        self,
        tree: SyntaxTree,
        sentence: str,
        base_statements: list[Statement],
        compounds: dict[int, Mention],
        mentions: list[Mention],
        statements: list[Statement],
    ) -> None:
        """Глагол + объект, если FastParser пропустил факт (M36).

        «Учёные исследуют Марс» родительский парсер не пишет: подлежащее
        помечено как ADJ. Правило добавляет ребро только когда такого
        факта ещё нет, поэтому обычные фразы не дублируются.
        """
        for verb in tree.verbs:
            if verb.upos == "AUX" or self._is_possession_verb(verb):
                continue
            subject_token = tree.subject_of(verb)
            object_token = tree.object_of(verb)
            if subject_token is None or object_token is None:
                continue
            subject = self._topic_mention(subject_token)
            obj = compounds.get(object_token.id) or self._mention(
                object_token
            )
            if subject is None or obj is None:
                continue
            if normalize_word(subject.lemma) == normalize_word(obj.lemma):
                continue
            if any(
                normalize_word(statement.subject.lemma)
                == normalize_word(subject.lemma)
                and normalize_word(statement.object.lemma)
                == normalize_word(obj.lemma)
                for statement in base_statements
            ):
                continue
            label = self._verb_lemma(verb)
            statements.append(
                self._statement(
                    subject,
                    RelationType.RELATED_TO,
                    obj,
                    label,
                    polarity=Polarity.ASSERTED,
                    is_question=False,
                    sentence=sentence,
                    metadata={"rule": "verb_object"},
                )
            )
            mentions.extend((subject, obj))

    def _refine_base_statements(
        self,
        base_statements: list[Statement],
        extra_statements: list[Statement],
        tree: SyntaxTree,
        components: set[str],
    ) -> list[Statement]:
        """Убирает ложные прочтения, которые заменяют правила M36."""
        root = tree.root
        # Сравнение «известен как…» есть, только если при корне стоит
        # придаточное с союзом «как». Иначе «кот был чёрным» — обычное
        # свойство и его нельзя выбрасывать (M36).
        has_comparative = root is not None and root.is_adjective and any(
            child.deprel == "advcl"
            and any(
                nested.deprel == "mark"
                and normalize_word(nested.form) == "как"
                for nested in child.children
            )
            for child in root.children
        )
        comparative_root = (
            normalize_word(root.lemma or root.form)
            if has_comparative and root is not None
            else None
        )
        replaced_properties = {
            normalize_word(statement.object.lemma)
            for statement in extra_statements
            if statement.metadata.get("rule") == "comparative_property"
        }
        refined: list[Statement] = []
        for statement in base_statements:
            obj = normalize_word(statement.object.lemma)
            if (
                statement.relation is RelationType.HAS_PROPERTY
                and comparative_root is not None
                and obj == comparative_root
            ):
                # «Марс известен как…» — сравнение, а не свойство.
                continue
            if (
                statement.relation is RelationType.HAS_PROPERTY
                and obj in replaced_properties
            ):
                # «планета красная» заменено на «марс красный».
                continue
            if (
                statement.relation is RelationType.RELATED_TO
                and normalize_word(statement.object.lemma) in components
                and normalize_word(statement.object.lemma)
                != normalize_word(statement.subject.lemma)
            ):
                # Ребро к части составного термина («оксид», «железо»).
                continue
            refined.append(statement)
        return refined

    def _drop_component_facts(
        self,
        facts: list[Statement],
        components_by_sentence: dict[str, set[str]],
    ) -> list[Statement]:
        """Не оставляет фактов о частях составного термина (M36).

        Части ищутся только в том предложении, где встретился термин:
        «оксид железа» в одном предложении не мешает факту о железе
        в другом.
        """
        if not components_by_sentence:
            return facts
        return [
            statement
            for statement in facts
            if normalize_word(statement.subject.lemma)
            not in components_by_sentence.get(statement.source_text, set())
            and normalize_word(statement.object.lemma)
            not in components_by_sentence.get(statement.source_text, set())
        ]

    @staticmethod
    def _drop_orphan_mentions(
        mentions: list[Mention],
        statements: list[Statement],
    ) -> list[Mention]:
        """Оставляет только узлы, на которые ссылается факт (M36).

        Иначе в граф попадают обрывки разбора: «четвёртая», «известный»,
        второй узел «учёный» или слово, которое не стало фактом.
        """
        used: set[tuple[str, NodeType]] = set()
        for statement in statements:
            used.add(
                (
                    normalize_word(statement.subject.lemma),
                    statement.subject.node_type,
                )
            )
            used.add(
                (
                    normalize_word(statement.object.lemma),
                    statement.object.node_type,
                )
            )
        return [
            mention
            for mention in mentions
            if (normalize_word(mention.lemma), mention.node_type) in used
        ]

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

        # «…, поэтому происходит извержение»: следствие — «извержение»,
        # а не служебное «происходит» (M41).
        if self._is_verb(effect):
            effect_lemma = self._verb_lemma(effect)
            if effect_lemma in _LIGHT_EFFECT_VERBS:
                subject_token = tree.subject_of(effect)
                if subject_token is not None:
                    subject_mention = self._nominal_mention(subject_token)
                    if subject_mention is not None:
                        effect_mention = subject_mention

        metadata = {"rule": "advcl:cause"}
        # Для «поэтому» сохраняем исходную причинную часть: «Потому что
        # магма поднимается из глубины Земли» звучит естественнее, чем
        # «Потому что магма» (M41).
        if "поэтому" in sentence.casefold():
            parts = re.split(
                r",?\s*поэтому\b",
                sentence,
                maxsplit=1,
                flags=re.IGNORECASE,
            )
            if len(parts) == 2:
                cause_phrase = parts[0].strip(" \t,.;:—-")
                if cause_phrase:
                    metadata["cause_phrase"] = cause_phrase

        statement = self._statement(
            cause_mention,
            RelationType.CAUSES,
            effect_mention,
            RelationType.CAUSES.label_ru,
            polarity=Polarity.ASSERTED,
            is_question=False,
            sentence=sentence,
            metadata=metadata,
        )
        mentions.extend((cause_mention, effect_mention))
        statements.append(statement)

    # --- M40: количество, условие, «помогает» ---------------------------

    def _count_for(self, token: SyntaxToken) -> str | None:
        """Числительное при существительном: «три сердца» → ``"3"``."""
        for child in token.children:
            if child.upos != "NUM" and not normalize_word(child.form).isdigit():
                continue
            if child.deprel not in {"nummod", "nummod:gov"}:
                continue
            value = _number_value(child.form)
            if value is None:
                # «восьми часов»: pymorphy2 приводит падежную форму к
                # «восемь», а словарь чисел хранит именительный (M44).
                value = _number_value(self.morph.normal_form(child.form))
            if value is not None:
                return value
        return None

    def _attach_counts(
        self,
        statements: list[Statement],
        tree: SyntaxTree | None,
    ) -> None:
        """Дописывает ``count`` в факты вида «восемь часов» (M44).

        Базовый разбор сводит «сплю около восьми часов» к ребру
        ``пользователь --related_to--> час`` без числа. Числительное
        остаётся дочерним ``nummod`` существительного, поэтому число
        можно восстановить по дереву, не меняя правило разбора.
        """
        if tree is None:
            return
        tokens_by_lemma: dict[str, list[SyntaxToken]] = {}
        for token in tree.tokens:
            if not token.is_noun:
                continue
            lemma = normalize_word(token.lemma or token.form)
            if lemma:
                tokens_by_lemma.setdefault(lemma, []).append(token)

        for statement in statements:
            if statement.metadata.get("count") is not None:
                continue
            lemma = normalize_word(statement.object.lemma)
            for token in tokens_by_lemma.get(lemma, ()):
                count = self._count_for(token)
                if count is not None:
                    statement.metadata["count"] = count
                    break

    def _quantity_relations(
        self,
        tree: SyntaxTree,
        sentence: str,
        mentions: list[Mention],
        statements: list[Statement],
    ) -> None:
        """«У осьминога три сердца» → сердце --related_to--> осьминог (M40).

        У такой фразы нет глагола владения: корень — «осьминог», а
        «сердца» — подлежащее при нём. Число хранится в метаданных ребра,
        поэтому Верификатор может сравнить «три» и «четыре».
        """
        root = tree.root
        if root is None or not root.is_noun:
            return
        has_u = any(
            child.deprel == "case"
            and normalize_word(child.form) == "у"
            for child in root.children
        )
        if not has_u:
            return
        owner = self._nominal_mention(root)
        if owner is None:
            return
        for child in root.children:
            if child.deprel not in {"nsubj", "nsubj:pass"}:
                continue
            if not child.is_noun:
                continue
            count = self._count_for(child)
            item = self._nominal_mention(child)
            if count is None or item is None:
                continue
            if normalize_word(item.lemma) == normalize_word(owner.lemma):
                continue
            statement = self._statement(
                item,
                RelationType.RELATED_TO,
                owner,
                "есть_у",
                polarity=Polarity.ASSERTED,
                is_question=False,
                sentence=sentence,
                metadata={"rule": "quantity", "count": count},
            )
            mentions.extend((item, owner))
            statements.append(statement)

    def _conditional_relations(
        self,
        tree: SyntaxTree,
        sentence: str,
        mentions: list[Mention],
        statements: list[Statement],
    ) -> None:
        """«Если осьминог теряет щупальце, оно отрастает» → CAUSES (M40)."""
        for token in tree.tokens:
            if token.deprel != "mark":
                continue
            if normalize_word(token.form) != "если":
                continue
            condition = tree.token(token.head)
            result = (
                tree.token(condition.head) if condition is not None else None
            )
            if (
                condition is None
                or result is None
                or not self._is_verb(condition)
                or not self._is_verb(result)
            ):
                continue
            cause = self._action_event_mention(condition, tree)
            effect = self._action_event_mention(result, tree)
            if cause is None or effect is None:
                continue
            if cause.lemma.casefold() == effect.lemma.casefold():
                continue
            statements.append(
                self._statement(
                    cause,
                    RelationType.CAUSES,
                    effect,
                    RelationType.CAUSES.label_ru,
                    polarity=Polarity.ASSERTED,
                    is_question=False,
                    sentence=sentence,
                    metadata={"rule": "conditional"},
                )
            )
            mentions.extend((cause, effect))

    def _help_relations(
        self,
        tree: SyntaxTree,
        sentence: str,
        previous_tree: SyntaxTree | None,
        mentions: list[Mention],
        statements: list[Statement],
    ) -> None:
        """«Это помогает прятаться» → [менять_цвет] --CAUSES--> [прятаться].

        «Это» отсылает к действию предыдущего предложения. Если контекста
        нет, причиной становится подлежащее-действие при «помогает».
        """
        for verb in tree.verbs:
            if self._verb_lemma(verb) not in {"помогать", "помочь"}:
                continue
            effect_token = next(
                (
                    child
                    for child in verb.children
                    if child.deprel == "xcomp" and self._is_verb(child)
                ),
                None,
            )
            if effect_token is None:
                continue
            effect = self._action_event_mention(effect_token, tree)
            cause = self._previous_action_mention(previous_tree)
            if cause is None:
                subject = tree.subject_of(verb)
                if subject is not None and self._is_verb(subject):
                    cause = self._action_event_mention(subject, tree)
            if cause is None or effect is None:
                continue
            if cause.lemma.casefold() == effect.lemma.casefold():
                continue
            statements.append(
                self._statement(
                    cause,
                    RelationType.CAUSES,
                    effect,
                    RelationType.CAUSES.label_ru,
                    polarity=Polarity.ASSERTED,
                    is_question=False,
                    sentence=sentence,
                    metadata={"rule": "help"},
                )
            )
            mentions.extend((cause, effect))

    def _action_event_mention(
        self,
        verb: SyntaxToken,
        tree: SyntaxTree,
    ) -> Mention | None:
        """Узел действия с объектом: «менять цвет» → ``менять_цвет``."""
        if not self._is_verb(verb):
            return None
        action = self._verb_lemma(verb)
        if not self._is_node_word(action):
            return None
        object_token = tree.object_of(verb)
        object_lemma: str | None = None
        if object_token is not None and self._is_real_noun(object_token):
            object_lemma = normalize_word(
                self.morph.normal_form(object_token.form)
                or object_token.lemma
                or object_token.form
            )
        if not object_lemma:
            return self._token_event_mention(verb)
        lemma = f"{action}_{object_lemma}"
        phrase = f"{action} {object_lemma}"
        return Mention(
            lemma=lemma,
            form=verb.form,
            pos="VERB",
            node_type=NodeType.EVENT,
            features={
                "action": action,
                "action_form": normalize_word(verb.form),
                "phrase": phrase,
            },
        )

    def _previous_action_mention(
        self, previous_tree: SyntaxTree | None
    ) -> Mention | None:
        if previous_tree is None:
            return None
        root = previous_tree.root
        if root is None or not self._is_verb(root):
            return None
        return self._action_event_mention(root, previous_tree)

    # --- владение (M33) -------------------------------------------------

    def _possession_relations(
        self,
        tree: SyntaxTree,
        sentence: str,
        mentions: list[Mention],
        statements: list[Statement],
    ) -> None:
        """«У Марса есть спутники», «Марс имеет спутников» (M33).

        Направление ребра — от того, чем владеют, к владельцу:
        ``спутник --related_to--> марс``. Так же разбирает эту фразу
        обычный FastParser, поэтому Верификатор узнаёт пересказ
        «У Марса есть спутники».
        """
        for token in tree.tokens:
            if not self._is_possession_verb(token):
                continue
            possessor = self._possession_owner(tree, token)
            possessed = self._possession_items(tree, token)
            if not possessed:
                continue
            if possessor is not None:
                owner_mention = self._nominal_mention(possessor)
            else:
                # «У тебя есть создатель»: местоимение не разрешилось в
                # существительное, но владелец известен (M45).
                owner_mention = self._pronoun_possession_owner(tree, token)
            if owner_mention is None:
                continue

            for item in possessed:
                item_mention = self._nominal_mention(item)
                if item_mention is None:
                    continue
                if (
                    possessor is not None
                    and normalize_word(item.lemma or item.form)
                    == normalize_word(possessor.lemma or possessor.form)
                ):
                    continue
                statement = self._statement(
                    item_mention,
                    RelationType.RELATED_TO,
                    owner_mention,
                    self._possession_label(token),
                    polarity=Polarity.ASSERTED,
                    is_question=False,
                    sentence=sentence,
                    metadata={
                        "rule": "possession",
                        **(
                            {"count": count}
                            if (count := self._count_for(item))
                            else {}
                        ),
                    },
                )
                mentions.extend((item_mention, owner_mention))
                statements.append(statement)

                # «Марс имеет Фобос и Деймос» — это два владения, а не
                # приложение «Деймос — это Фобос».
                if item.is_proper_noun:
                    continue
                for instance in self._possession_instances(item, tree):
                    instance_mention = self._instance_mention(instance)
                    if instance_mention is None:
                        continue
                    if (
                        instance_mention.lemma.casefold()
                        == item_mention.lemma.casefold()
                    ):
                        continue
                    is_a = self._statement(
                        instance_mention,
                        RelationType.IS_A,
                        item_mention,
                        RelationType.IS_A.label_ru,
                        polarity=Polarity.ASSERTED,
                        is_question=False,
                        sentence=sentence,
                        metadata={"rule": "possession_instance"},
                    )
                    mentions.append(instance_mention)
                    statements.append(is_a)

        # «У тебя есть создатель, и это я»: владелец изъясняется как сам
        # предмет владения. Записываем второе ребро «пользователь →
        # создатель» с меткой роли (M45).
        if re.search(r"\bэто\s+я\b", normalize_word(sentence)):
            user = Mention(
                lemma=USER_LEMMA,
                form="я",
                pos="PRON",
                node_type=NodeType.USER,
                features={"person": "1"},
            )
            for statement in list(statements):
                if statement.object.lemma != SELF_LEMMA:
                    continue
                mentions.append(user)
                statements.append(
                    self._statement(
                        user,
                        RelationType.RELATED_TO,
                        statement.subject,
                        statement.subject.lemma,
                        polarity=Polarity.ASSERTED,
                        is_question=False,
                        sentence=sentence,
                        metadata={"rule": "possession_identity"},
                    )
                )

    def _is_possession_verb(self, token: SyntaxToken) -> bool:
        if not self._is_verb(token):
            return False
        form = normalize_word(token.form)
        if form in _POSSESSION_EST_FORMS:
            return True
        return self._verb_lemma(token) in _POSSESSION_VERB_LEMMAS

    def _possession_owner(
        self,
        tree: SyntaxTree,
        verb: SyntaxToken,
    ) -> SyntaxToken | None:
        """Владелец: «у Марса» (obl + у) или подлежащее глагола."""
        explicit_u = False
        for child in verb.children:
            if child.deprel not in {"obl", "nmod"}:
                continue
            if normalize_word(child.preposition or "") != "у":
                continue
            explicit_u = True
            if child.is_noun:
                return child
        # «У него есть…»: местоимение не разрешилось, но владелец всё
        # равно задан предлогом — подлежащее здесь не владелец.
        if explicit_u:
            return None
        subject = tree.subject_of(verb)
        if subject is not None and subject.is_noun:
            return subject
        return None

    def _pronoun_possession_owner(
        self,
        tree: SyntaxTree,
        verb: SyntaxToken,
    ) -> Mention | None:
        """«У тебя есть создатель» → владелец [Гриша] (M45)."""
        for child in verb.children:
            if child.deprel not in {"obl", "nmod"}:
                continue
            if normalize_word(child.preposition or "") != "у":
                continue
            if not child.is_pronoun:
                continue
            form = normalize_word(child.form)
            if form in {"я", "меня", "мне", "мной"}:
                return Mention(
                    lemma=USER_LEMMA,
                    form=child.form,
                    pos="PRON",
                    node_type=NodeType.USER,
                    features={"person": "1"},
                )
            if form in {"ты", "тебя", "тебе", "тобой"}:
                return Mention(
                    lemma=SELF_LEMMA,
                    form=child.form,
                    pos="PRON",
                    node_type=NodeType.SELF,
                    features={"person": "2"},
                )
        return None

    def _possession_items(
        self,
        tree: SyntaxTree,
        verb: SyntaxToken,
    ) -> list[SyntaxToken]:
        """Чем владеют: подлежащее при «есть», объект при «имеет»."""
        form = normalize_word(verb.form)
        if form in _POSSESSION_EST_FORMS:
            subject = tree.subject_of(verb)
            if subject is None or not subject.is_noun:
                return []
            # «У Марса есть атмосфера и пыль»: однородные подлежащие.
            return [subject] + [
                child
                for child in subject.children
                if child.deprel == "conj" and child.is_noun
            ]
        return [item for item in tree.objects_of(verb) if item.is_noun]

    @staticmethod
    def _possession_label(verb: SyntaxToken) -> str:
        if normalize_word(verb.form) in _POSSESSION_EST_FORMS:
            return "есть_у"
        return normalize_word(verb.lemma or verb.form)

    def _possession_instances(
        self,
        possessed: SyntaxToken,
        tree: SyntaxTree,
    ) -> list[SyntaxToken]:
        """Имена-приложения: «спутники Фобос и Деймос», «…которые …».

        Также понимает придаточное «которые называются Фобос и Деймос»:
        имена стоят внутри ``acl:relcl``.
        """
        found: list[SyntaxToken] = []
        for child in possessed.children:
            if child.deprel == "appos" and child.is_noun:
                found.extend(self._with_conj(child))
            elif child.deprel == "parataxis" and child.is_noun:
                # «два спутника: Фобос и Деймос» — двоеточие даёт
                # parataxis, а не appos (M36).
                found.extend(self._with_conj(child))
            elif child.deprel == "acl:relcl":
                for nested in child.children:
                    if nested.is_pronoun or not nested.is_noun:
                        continue
                    if nested.deprel not in {
                        "nsubj",
                        "nsubj:pass",
                        "obj",
                        "obl",
                        "iobj",
                    }:
                        continue
                    found.extend(self._with_conj(nested))
        return found

    @staticmethod
    def _with_conj(token: SyntaxToken) -> list[SyntaxToken]:
        result = [token]
        for child in token.children:
            if child.deprel == "conj" and child.is_noun:
                result.append(child)
        return result

    def _instance_mention(self, token: SyntaxToken) -> Mention | None:
        """Имя собственное как отдельный узел, без «фобосой» из pymorphy2."""
        form = token.form
        # M45: «Уля» — имя «уля», а UDPipe иногда даёт «Уль»/«улей».
        # Если pymorphy2 видит обычное существительное, его начальная
        # форма надёжнее для русских имён.
        if self.morph.pos(form) == "NOUN":
            lemma = self.morph.proper_name_lemma(form)
        else:
            lemma = normalize_word(token.lemma or form)
        if not lemma or not self._is_node_word(lemma):
            lemma = self.morph.proper_name_lemma(form)
        if not lemma or not self._is_node_word(lemma):
            return None
        return Mention(
            lemma=lemma,
            form=form,
            pos="PROPN",
            node_type=NodeType.CONCEPT,
            features=dict(token.feats),
        )

    def _drop_reversed_instance_facts(
        self,
        statements: list[Statement],
    ) -> list[Statement]:
        """Убирает «спутник — это Фобос» от родительского парсера.

        Приложение «спутники Фобос и Деймос» FastParser ошибочно читает
        как определение в обратную сторону. Правильное ребро
        ``фобос --is_a--> спутник`` добавляет правило владения (M33).
        Учитываем и вариант после автокоррекции опечаток: pymorphy2
        может превратить неизвестное имя «Деймос» в «Демос».
        """
        variants: dict[str, set[str]] = {}
        for statement in statements:
            if statement.metadata.get("rule") != "possession_instance":
                continue
            possessed = normalize_word(statement.object.lemma)
            instance = normalize_word(statement.subject.lemma)
            names = variants.setdefault(possessed, set())
            names.add(instance)
            corrected = self.morph.correct_typo(instance)
            if corrected:
                names.add(normalize_word(corrected))
        if not variants:
            return statements
        return [
            statement
            for statement in statements
            if not (
                statement.relation is RelationType.IS_A
                and normalize_word(statement.subject.lemma)
                in variants
                and normalize_word(statement.object.lemma)
                in variants[normalize_word(statement.subject.lemma)]
                and statement.metadata.get("rule")
                != "possession_instance"
            )
        ]

    def _drop_duplicate_possession_facts(
        self,
        statements: list[Statement],
    ) -> list[Statement]:
        """Убирает второе прочтение владения от FastParser (M33).

        «Марс имеет спутников» родительский парсер иногда пишет как
        ``part_of``, а наше правило — как ``related_to`` с меткой
        «иметь». Оставляем одно каноническое ребро. Заодно исчезает
        узел-опечатка «демос» вместо «деймос».
        """
        pairs: set[tuple[str, str]] = set()
        for statement in statements:
            if statement.metadata.get("rule") != "possession":
                continue
            subject = normalize_word(statement.subject.lemma)
            obj = normalize_word(statement.object.lemma)
            pairs.add((subject, obj))
            corrected = self.morph.correct_typo(subject)
            if corrected:
                pairs.add((normalize_word(corrected), obj))
        if not pairs:
            return statements

        def duplicates(statement: Statement) -> bool:
            if statement.relation not in {
                RelationType.RELATED_TO,
                RelationType.PART_OF,
            }:
                return False
            if statement.metadata.get("rule") == "possession":
                return False
            pair = (
                normalize_word(statement.subject.lemma),
                normalize_word(statement.object.lemma),
            )
            return pair in pairs or pair[::-1] in pairs

        return [
            statement
            for statement in statements
            if not duplicates(statement)
        ]

    def _drop_typo_instance_mentions(
        self,
        mentions: list[Mention],
        statements: list[Statement],
    ) -> list[Mention]:
        """Не пускает в узлы автокоррекцию имени: «Деймос» → «демос»."""
        names = {
            normalize_word(statement.subject.lemma)
            for statement in statements
            if statement.metadata.get("rule") == "possession_instance"
            or (
                statement.metadata.get("rule") == "possession"
                and statement.subject.pos == "PROPN"
            )
        }
        junk = {
            normalize_word(corrected)
            for name in names
            if (corrected := self.morph.correct_typo(name))
        } - names
        if not junk:
            return mentions
        return [
            mention
            for mention in mentions
            if normalize_word(mention.lemma) not in junk
        ]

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

        # M36: «разрежена, поэтому падает» — союз стоит в следствии,
        # а не в причине, как «потому что».
        for token in tree.tokens:
            if normalize_word(token.form) not in _EFFECT_MARKERS:
                continue
            effect = tree.token(token.head)
            if effect is None:
                continue
            cause = tree.token(effect.head)
            if cause is None or not self._is_verb(cause):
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
            # M47.7 (DEBT-315): «из-за того, что плохо спал» — UDPipe
            # вешает придаточное как acl на «того», а не advcl на глагол.
            # Причина — глагол в придаточном, а не служебное «то».
            if normalize_word(cause.lemma or cause.form) == "то":
                clause = next(
                    (
                        child
                        for child in cause.children
                        if child.deprel in {"acl", "acl:relcl"}
                        and self._is_verb(child)
                    ),
                    None,
                )
                if clause is not None:
                    cause = clause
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
