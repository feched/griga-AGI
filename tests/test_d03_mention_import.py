"""D-03: строгая проверка импорта Mention в griga/speech/generator.py."""


def test_generator_imports_mention_for_definition_term():
    """D-03: Mention должен быть импортирован в генератор (pyflakes undefined name)."""
    import griga.speech.generator as generator_module
    from griga.perception.models import Mention

    assert generator_module.Mention is Mention
