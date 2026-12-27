"""BUG-010: точечный pre-emptive CJK-retry и усиленный запрет в промпте.

В логе logs/session_2026-12-25_00-10-38.txt ход 2 («почему ты снова
отключил ллм?», intent answer_why, qwen2.5:7b) первый ответ содержал
китайский фрагмент. Верификатор отклонял его по language, и Dialogue
делал общий повтор. Теперь стилист сам делает один точечный повтор без
китайских иероглифов; реальная Ollama в тестах не используется.
"""

from griga.speech.language import has_cjk
from griga.speech.stylist import (
    DEFAULT_MODEL,
    DEFAULT_REASONING_MODEL,
    LLMStylist,
    cjk_retry_note,
)

CHAT_MODEL = "ilyagusev/saiga_llama3:latest"
REASONING_MODEL = "qwen2.5:7b"

# Реальный CJK-фрагмент из лога (ход 2).
LOG_CJK_REPLY = (
    "Я не отключал ЛЛМ. Это странно, потому что я всегда здесь. "
    "Может,你能帮我翻译一下这段对话吗？当然可以："
)
CLEAN_RU_REPLY = "Я не отключал ЛЛМ. Я всегда здесь и работаю как обычно."


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


def reply(text):
    return FakeResponse({"message": {"content": text}})


class Recorder:
    """Фейковый requests.post: отдаёт ответы по очереди и пишет payload."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.payloads = []

    def __call__(self, url, json, timeout):
        self.payloads.append(json)
        if not self.replies:
            raise AssertionError("лишний вызов Ollama")
        return reply(self.replies.pop(0))


# --- helper и промпт ----------------------------------------------------


def test_has_cjk_detects_ranges():
    assert has_cjk(LOG_CJK_REPLY) is True
    assert has_cjk("Привет, как дела?") is False
    assert has_cjk("Hello, world!") is False
    assert has_cjk("かな") is True
    assert has_cjk("한국어") is True
    assert has_cjk("Вот。точка") is True  # CJK-пунктуация U+3002
    assert has_cjk("") is False
    assert has_cjk(None) is False


def test_prompt_has_strict_cjk_ban_for_russian():
    prompt = LLMStylist().build_rich_prompt(
        user_input="почему ты снова отключил ллм?",
        facts=[],
        unknown_words=[],
        intent_hint="answer_why",
        language="ru",
    )

    assert "ЗАПРЕЩЕНО" in prompt
    assert "китайские иероглифы" in prompt
    assert "CJK" in prompt
    assert "русском языке" in prompt


def test_prompt_has_strict_cjk_ban_for_english():
    prompt = LLMStylist().build_rich_prompt(
        user_input="Tell me about volcanoes",
        facts=[],
        unknown_words=[],
        intent_hint="tell_story",
        language="en",
    )

    assert "китайские иероглифы" in prompt
    assert "CJK" in prompt
    assert "английском языке" in prompt


def test_prompt_does_not_ban_cjk_for_chinese_session():
    prompt = LLMStylist().build_rich_prompt(
        user_input="你好",
        facts=[],
        unknown_words=[],
        intent_hint="answer",
        language="zh",
    )

    assert "ЗАПРЕЩЕНО" not in prompt
    assert "без единого символа CJK" not in prompt
    assert "китайском языке" in prompt


# --- pre-emptive CJK-retry ----------------------------------------------


def test_cjk_first_reply_triggers_single_retry(monkeypatch):
    recorder = Recorder([LOG_CJK_REPLY, CLEAN_RU_REPLY])
    monkeypatch.setattr("griga.speech.stylist.requests.post", recorder)

    stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434")
    text = stylist.generate(
        "почему ты снова отключил ллм?",
        [],
        "answer_why (вопрос)",
        language="ru",
        intent_name="answer_why",
    )

    assert len(recorder.payloads) == 2
    assert text == CLEAN_RU_REPLY
    assert not has_cjk(text)
    # Обе попытки — на reasoning-модели (BUG-010: выбор модели сохранён).
    assert recorder.payloads[0]["model"] == REASONING_MODEL
    assert recorder.payloads[1]["model"] == REASONING_MODEL
    assert stylist.last_model_name == REASONING_MODEL
    # Во втором запросе есть явная заметка про иероглифы и русский.
    second_system = recorder.payloads[1]["messages"][0]["content"]
    assert "китайские иероглифы" in second_system
    assert "русском" in second_system
    # В первом запросе заметки про повтор нет.
    first_system = recorder.payloads[0]["messages"][0]["content"]
    assert "Предыдущий ответ содержал" not in first_system


def test_cjk_retry_preserves_existing_retry_note(monkeypatch):
    recorder = Recorder([LOG_CJK_REPLY, CLEAN_RU_REPLY])
    monkeypatch.setattr("griga.speech.stylist.requests.post", recorder)

    stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434")
    stylist.generate(
        "Привет",
        [],
        "ответить",
        language="ru",
        retry_note="Ответь строго на русском языке.",
    )

    assert len(recorder.payloads) == 2
    second_system = recorder.payloads[1]["messages"][0]["content"]
    assert "Ответь строго на русском языке." in second_system
    assert "китайские иероглифы" in second_system


def test_clean_first_reply_makes_one_call(monkeypatch):
    recorder = Recorder([CLEAN_RU_REPLY])
    monkeypatch.setattr("griga.speech.stylist.requests.post", recorder)

    stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434")
    text = stylist.generate("Привет", [], "поздороваться", language="ru")

    assert len(recorder.payloads) == 1
    assert text == CLEAN_RU_REPLY


def test_chinese_session_allows_cjk_without_retry(monkeypatch):
    recorder = Recorder([LOG_CJK_REPLY])
    monkeypatch.setattr("griga.speech.stylist.requests.post", recorder)

    stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434")
    text = stylist.generate("你好", [], "ответить", language="zh")

    assert len(recorder.payloads) == 1
    assert text == LOG_CJK_REPLY
    assert has_cjk(text)


def test_english_session_retries_on_cjk(monkeypatch):
    recorder = Recorder([LOG_CJK_REPLY, "I did not disable the LLM."])
    monkeypatch.setattr("griga.speech.stylist.requests.post", recorder)

    stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434")
    text = stylist.generate(
        "Why did you disable the LLM?", [], "answer", language="en"
    )

    assert len(recorder.payloads) == 2
    assert text == "I did not disable the LLM."
    second_system = recorder.payloads[1]["messages"][0]["content"]
    assert "китайские иероглифы" in second_system
    assert "английском" in second_system


def test_second_cjk_reply_is_returned_no_third_call(monkeypatch):
    recorder = Recorder([LOG_CJK_REPLY, "还是 中文  ответ"])
    monkeypatch.setattr("griga.speech.stylist.requests.post", recorder)

    stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434")
    text = stylist.generate("Привет", [], "ответить", language="ru")

    # Стилист делает ровно один повтор; дальше отклонит Dialogue.
    assert len(recorder.payloads) == 2
    assert text == "还是 中文  ответ"


def test_cjk_retry_uses_chat_model_for_regular_chat(monkeypatch):
    recorder = Recorder([LOG_CJK_REPLY, CLEAN_RU_REPLY])
    monkeypatch.setattr("griga.speech.stylist.requests.post", recorder)

    stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434")
    stylist.generate(
        "Расскажи про вулканы",
        [],
        "tell_story",
        language="ru",
        intent_name="tell_story",
    )

    assert recorder.payloads[0]["model"] == CHAT_MODEL
    assert recorder.payloads[1]["model"] == CHAT_MODEL
    assert stylist.last_model_name == CHAT_MODEL


def test_answer_why_uses_reasoning_model_and_fallback_still_works(
    monkeypatch,
):
    import requests as req

    models = []

    def boom(url, json, timeout):
        models.append(json["model"])
        if json["model"] == REASONING_MODEL:
            raise req.ConnectionError("qwen is not pulled")
        return reply(CLEAN_RU_REPLY)

    monkeypatch.setattr("griga.speech.stylist.requests.post", boom)

    stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434")
    text = stylist.generate(
        "почему ты снова отключил ллм?",
        [],
        "answer_why",
        language="ru",
        intent_name="answer_why",
    )

    assert text == CLEAN_RU_REPLY
    assert models == [REASONING_MODEL, CHAT_MODEL]
    assert stylist.last_model_name == CHAT_MODEL


def test_model_choice_constants_and_defaults():
    assert DEFAULT_MODEL == CHAT_MODEL
    assert DEFAULT_REASONING_MODEL == REASONING_MODEL
    stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434")
    assert stylist.choose_model("answer_why") == REASONING_MODEL
    assert stylist.choose_model("tell_story") == CHAT_MODEL
    assert "без китайских иероглифов" in cjk_retry_note("ru")
