from openai import OpenAI
import json

client = OpenAI(base_url="http://127.0.0.1:11434/v1", api_key="ollama")
MODEL = "qwen2.5:7b"

# Мини-база статей внутреннего техрадара: id, заголовок и текст
SOURCES = {
    "S1": {"title": "Выбор векторной базы для RAG",
           "text": ("Для прототипа команда взяла pgvector: он живёт в том же "
                    "Postgres, что и остальные данные. После роста нагрузки "
                    "индекс перенесли в Qdrant — латентность поиска упала "
                    "с 90 до 25 миллисекунд.")},
    "S2": {"title": "Кеширование ответов LLM",
           "text": ("Семантический кеш сокращает счёт за генерацию на 30%. "
                    "Ключ кеша — эмбеддинг запроса, порог близости задаётся "
                    "в конфиге кеша.")},
    "S3": {"title": "Индексы HNSW на практике",
           "text": ("HNSW ускоряет поиск соседей в векторной базе на порядок "
                    "по сравнению с полным перебором. Плата — память: граф "
                    "занимает заметно больше места, чем сами векторы. Баланс "
                    "скорости и полноты задаёт параметр efSearch.")},
    "S4": {"title": "Мониторинг GPU-кластера",
           "text": ("Загрузку видеокарт снимаем экспортёром DCGM, алерты "
                    "настроены на утилизацию выше 90% дольше десяти минут.")},
    "S5": {"title": "Гибридный поиск: BM25 плюс векторы",
           "text": ("Гибридная схема повышает полноту на редких запросах: "
                    "BM25 ловит точные термины, векторная часть — "
                    "перефразировки. Лексической части дают вес 30%.")},
}

def search(query: str) -> str:
    """Ищет статьи по ключевым словам, возвращает до трёх id с заголовками."""
    words = [w for w in query.lower().split() if len(w) > 3]
    scored = []
    for sid, doc in SOURCES.items():
        haystack = (doc["title"] + " " + doc["text"]).lower()
        # Усечение слова до шести символов — грубая замена стемминга
        hits = sum(1 for w in words if w[:6] in haystack)
        if hits:
            scored.append((hits, sid, doc["title"]))
    scored.sort(reverse=True)
    if not scored:
        return "По запросу ничего не найдено."
    return "; ".join(f"{sid} — {t}" for _, sid, t in scored[:3])

def fetch(source_id: str) -> str:
    """Возвращает полный текст статьи по её id вида S1."""
    doc = SOURCES.get(source_id.strip().upper())
    if not doc:
        return f"Статья {source_id} не найдена."
    return f"{doc['title']}. {doc['text']}"

def render_report(topic: str, facts: list, sources: list) -> str:
    """Собирает структурированный отчёт из темы, фактов и списка источников."""
    lines = [f"Отчёт: {topic}", "Ключевые факты:"]
    lines += [f"  {i}. {fact}" for i, fact in enumerate(facts, 1)]
    lines.append("Источники: " + ", ".join(sources))
    return "\n".join(lines)

tools = [
    {"type": "function", "function": {
        "name": "search",
        "description": ("Ищет статьи в базе по ключевым словам. Возвращает "
                        "до трёх id с заголовками, но не тексты статей."),
        "parameters": {"type": "object", "properties": {
            "thought": {"type": "string",
                        "description": "Что уже собрано и что нужно сейчас"},
            "query": {"type": "string", "description": "Ключевые слова"},
        }, "required": ["thought", "query"]}}},
    {"type": "function", "function": {
        "name": "fetch",
        "description": ("Возвращает полный текст статьи по точному id вида "
                        "S1. Id сначала узнайте через search."),
        "parameters": {"type": "object", "properties": {
            "thought": {"type": "string",
                        "description": "Зачем нужна статья и какой id"},
            "source_id": {"type": "string", "description": "Id вида S1"},
        }, "required": ["thought", "source_id"]}}},
    {"type": "function", "function": {
        "name": "format_report",
        "description": ("Завершает работу: собирает итоговый отчёт. Вызывай, "
                        "когда факты из всех нужных статей собраны."),
        "parameters": {"type": "object", "properties": {
            "thought": {"type": "string",
                        "description": "Почему собранного достаточно"},
            "topic": {"type": "string", "description": "Тема отчёта"},
            "facts": {"type": "array", "items": {"type": "string"},
                      "description": "Ключевые факты, по одному на источник"},
            "sources": {"type": "array", "items": {"type": "string"},
                        "description": "Id использованных статей"},
        }, "required": ["thought", "topic", "facts", "sources"]}}},
]

SYSTEM = (
    "Ты — ReAct-агент, который готовит отчёты по внутренней базе статей. "
    "Факты бери только из инструментов — своих знаний о базе у тебя нет. "
    "Перед каждым вызовом заполняй thought на русском: что собрано и чего "
    "не хватает. Сначала найди статьи через search, затем прочитай каждую "
    "нужную через fetch — по одному вызову на статью, не читай статью "
    "дважды. Когда факты собраны, вызови format_report: сформулируй факты "
    "кратко своими словами и укажи id использованных статей."
)

available = {"search": search, "fetch": fetch}

TASK = ("Подготовь отчёт по теме «векторный поиск»: найди три статьи по "
        "теме, из каждой извлеки один ключевой факт.")

def run_agent(task, max_steps=10):
    """Крутит ReAct-цикл до готового отчёта, ведёт лог и считает токены."""
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": task}]
    log, tokens = [], 0
    for step in range(1, max_steps + 1):
        print('>>> msg\n', messages)
        response = client.chat.completions.create(
            max_tokens=4096,
            model=MODEL, messages=messages,
            tools=tools, tool_choice="required")
        tokens += response.usage.total_tokens
        message = response.choices[0].message
        if not message.tool_calls:
            continue  # Редкий пустой ответ модели — повторяем шаг
        call = message.tool_calls[0]
        args = json.loads(call.function.arguments)
        name = call.function.name
        thought = args.get("thought", "")

        # Терминальный инструмент: отчёт собирает наш код, цикл окончен
        if name == "format_report":
            report = render_report(args.get("topic", ""),
                                   args.get("facts", []),
                                   args.get("sources", []))
            log.append({"thought": thought, "action": "format_report",
                        "observation": None})
            print(f"[шаг {step}] Thought: {thought}")
            print("Action: format_report")
            return report, log, tokens

        # Обычный инструмент: выполняем и возвращаем наблюдение модели
        tool_args = {k: v for k, v in args.items() if k != "thought"}
        observation = available[name](**tool_args)
        action = f"{name}({tool_args})"
        log.append({"thought": thought, "action": action,
                    "observation": observation})

        if name == 'search_regulations':
          o
            
        print(f"[шаг {step}] Thought: {thought}")
        print(f"Action: {action}")
        print(f"Observation: {observation}")
        messages.append(message)
        messages.append({"role": "tool", "tool_call_id": call.id,
                         "content": observation})
    return "Не удалось собрать отчёт за отведённые шаги.", log, tokens

report, log, tokens = run_agent(TASK)
print("\n" + report)
print(f"\nШагов: {len(log)}, потрачено токенов: {tokens}")
