# Griga AGI v0.2.2

**Символьная когнитивная архитектура без LLM.**
Граф знаний, волна активации, эпизодическая память и причинно-следственные
связи. Ответы строятся только из узлов и рёбер графа.

## ✨ Ключевые особенности

- **Zero Hallucinations:** Гриша не выдумывает факты — отвечает строго по
  графу.
- **Эпизодическая память:** помнит события с привязкой к реальным датам
  («вчера», «сегодня»).
- **Causality:** понимает и объясняет причины («Почему я пошёл в
  военкомат?»).
- **Self-Model:** осознаёт себя как сущность и знает свои границы.
- **Рефлексия и эмпатия:** анализирует тему беседы и адекватно реагирует на
  длинные истории.
- **Local-first:** PostgreSQL + UDPipe + pymorphy2, полностью локальная
  работа.

## 🧪 Надёжность

Проект покрыт **360 тестами**.

- `pytest`: 360 passed
- `run_eval`: 20/20
- `run_multi_turn`: 64/64 ходов (5/5 сценариев)

## 🚀 Быстрый старт

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

Copy-Item .env.example .env   # укажите строку подключения к PostgreSQL
python -m scripts.init_db
python -m griga chat
```

Визуализатор графа (опционально):

```powershell
python -m griga visualize
```

## 📚 Документация

- [`docs/Home.md`](docs/Home.md) — точка входа (Obsidian).
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — как устроено.
- [`docs/USAGE.md`](docs/USAGE.md) — подробные сценарии запуска и демо.
- [`docs/adr/`](docs/adr/README.md) — журнал архитектурных решений.
- [`CHANGELOG.md`](CHANGELOG.md) — история релизов.
