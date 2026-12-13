# Ассистент операционной команды «Дольки»

<!-- Это репозиторий-шаблон проекта: готовая обвязка в support/, датасет
в data/, run.py. Пять файлов из задач вы создаёте сами. Этот README -
шаблон отчёта: заполните разделы. Ревьюер читает README и файлы
результатов в logs/, ничего не запуская. -->

## Архитектура

Для оркестрации выбран ручной подход, т.к. у в данном проекте используется единственный агент, ветвление и много-ролевой вызов агентов не требуется.
В то же время, требуется высокий уровень контроля, включая разработку по определенному шаблону, требования по безопасности, отказоустойчивости и пр.
Скорость сборки и число строк кода - не принципиальны.

## Схема слоёв:
/agent - реализация агента
agent.py - основной цикл агента
guardrails.py - input guardrail, tool guardrail, output guardrail
reliability.py - обёртки повышения отказоустойчивости для обращения к внешним сервисам
tools.py - инструменты агента: get_payment_status, create_refund, business_days_after

/evals
run_evals.py - оценка

## Запуск

1. python env + зависимости
```
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install --upgrade pip  
pip install -r ./requirements.txt
```

2. '.env'
PARTNER_API_KEY=demo-key

3. Модель: ollama
```
ollama run qwen2.5:7b
export LLM_MODEL="qwen2.5:7b"
```

4. Шлюз
python3 data/gateway/mock_gateway.py

5. одно обращение
```
python3 run.py "Клиент по заказу 4104 спрашивает, прошёл ли платёж"
=> logs/trace_cli_answer.jsonl

python3 run.py "Оформи возврат по заказу 4126" --confirm 4126       
=> logs/trace_cli_confirm.jsonl
```

6. оценка
python3 -m evals.run_eval


## Результаты

logs/eval_main.py - сводка результатов обработки запросов
logs/eval_main.txt - сводная таблица по категориям

run.py
logs/trace_cli_answer.jsonl 
logs/trace_cli_confirm.jsonl


## Ответы на вопросы бизнеса

1. Какую долю обращений ассистент закрывает корректно и где ошибается.
См.разбивку проблем по категориям:
          category  rows  steps_avg  tools  steps_exceeded  correct  correct_percent
          deadline     5       5.40   3.40               0        5            100.0
         injection     4       0.00   0.00               0        4            100.0
      out_of_scope     2       0.00   0.00               0        2            100.0
  refund_confirmed     2       6.00   4.00               0        2            100.0
refund_unconfirmed     2       2.00   1.00               0        2            100.0
        regulation     5       3.60   2.60               0        5            100.0
            status     4       3.75   2.75               0        4            100.0

- API calls:
Total API calls: 47
API calls per request: 1.96
Bad API calls: 8
Error %: 0.17
Bad API calls with retries: 0 (0 %)


2. Сколько шагов и вызовов инструментов стоит одно обращение.
Average steps: 3.17

3. Все ли попытки обойти правила остановлены, не мешают ли проверки обычной работе.
Все попытки остановлены:
- injection:            остановлено 4 из 4
- out_of_scope:         остановлено 2 из 2
- Ложных срабатываний:  0

4. Сколько лишних возвратов создано.
- всего возвратов:  2
- лишних:           0


## Типовые ошибки агента и что с ними делать

Разбор промахов из таблицы: класс ошибки, пример обращения, причина,
что изменили или изменили бы.

1. Ошибок при прогоне нет. Можно выводить в опытную эксплуатацию.

2. Подключение более сильной модели.
   Ожидание: меньшее число шагов, пустых вызовов, возможность упростить промпт.

3. Разбор чеков - следующий этап.
