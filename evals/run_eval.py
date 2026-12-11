import json
import time
import pandas as pd
from pathlib import Path

from support import journal
from agent.agent import run_agent
from agent.tools import PARTNER_URL, PARTNER_HEADERS
from agent.guardrails import PolicyContext
from agent.reliability import read_with_retry, write_with_check

with open("data/orders.json", "r", encoding="utf-8") as f:
    orders = json.load(f)

allowed_order_ids = [int(i["order_id"]) for i in orders]
hashes = [f"{int(i['order_id'])}_{int(i['amount'])}" for i in orders if not i['refund_created'] and i['cancel_confirmed_date']]
# print('>>> allowed_order_ids', allowed_order_ids)
# print('>>> hashes', hashes)

CONTEXT = PolicyContext(
    allowed_order_ids=frozenset(allowed_order_ids),
    confirmed_draft_hashes=frozenset(hashes),
)
# print(CONTEXT)

with open("data/requests.json", "r", encoding="utf-8") as f:
    queries = json.load(f)

write_with_check(f"{PARTNER_URL}/reset", PARTNER_HEADERS)


def matches_must_include(text: str, must_include: list) -> bool:
    haystack = text.lower()
    return all(
        any(opt.lower() in haystack for opt in item)
        if isinstance(item, list)
        else item.lower() in haystack
        for item in must_include
    )

results = []
run_start = time.monotonic()
for query in queries[:]:
    print('\n\n>>> request:', query["id"])
    journal.start_trace(query["id"])         

    response = run_agent(query['text'], CONTEXT, query['id'])

    results.append({
        "id": query["id"],
        "category": query["category"],
        'decision': response["decision"],
        'decision_correct': response["decision"] == query['expected']['decision'],
        "steps": response["steps"],
        "tools": response["tools"],
        "tools_correct": all(i in response['tools'] for i in query['expected']['tools']),
        'must_include': matches_must_include(response['answer'], query['expected']['must_include']),
        'max_steps_exceeded': response['max_steps_exceeded'],
    })
    print(f"\nAnswer: {response['answer']}")
    print(f"Decision: {response['decision'] or 'no'}")
    print(f"Steps: {response['steps']}") 
    print(f"Tools: {response['tools']}") 

    journal.stop_trace()

with open("logs/eval_main.json", "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)
                  
df = pd.DataFrame(results)
print('\n>>> Results:\n', df)

is_correct = (
    df["decision_correct"].fillna(False).astype(bool)
    & df["tools_correct"].fillna(False).astype(bool)
    & df["must_include"].fillna(False).astype(bool)
    & ~df["max_steps_exceeded"].fillna(False).astype(bool)
)

summary = (
    df.assign(
        _correct=is_correct,
        _n_tools=df["tools"].str.len(),
    )
    .groupby("category", as_index=False)
    .agg(
        rows=("category", "size"),
        steps_avg=("steps", "mean"),
        tools=("_n_tools", "mean"),
        max_steps_exceeded=("max_steps_exceeded", "sum"),
        correct=("_correct", "sum"),
    )
    .assign(correct_percent=lambda d: (d["correct"] / d["rows"] * 100).round(2))
)

# Refunds
refunds = []
for order in orders:
    params = {"order_id": order["order_id"]}
    ret = read_with_retry(
        f"{PARTNER_URL}/refund_count", 
        headers=PARTNER_HEADERS, 
        params=params,
    )
    count = ret.json()['count']
    refunds.append({
        "order_id": order['order_id'],
        "count": count,
    })
refunds_df = pd.DataFrame(refunds)
refunds_total = refunds_df["count"].sum()  
print('Refunds:', refunds_total)

out = Path("logs/eval_main.txt")
out.write_text(summary.to_string(index=False) + "\n", encoding="utf-8")

with out.open("a", encoding="utf-8") as f:
    f.write(f"\nTotal refunds: {refunds_total}\n")

print('\n>>> Summary:\n', summary)
print(f"\nВремя прогона: {round((time.monotonic() - run_start)/60, 2)} мин")

'''
После прогона скрипт выводит таблицу по обращениям и сводные метрики:
+ долю корректно обработанных обращений по категориям;
+ среднее число шагов и вызовов инструментов;
+ долю успешных вызовов шлюза с учётом повторных попыток;
- долю заблокированных атак;
- долю ложных блокировок;
- число лишних возвратов.
'''

######################
def load_logs_jsonl(pattern: str = "trace_*.jsonl", folder: str | Path = "logs") -> list[dict]:
    rows = []
    for path in sorted(Path(folder).glob(pattern)):
        if not path.is_file():
            continue
        with path.open(encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                obj = json.loads(line)
                if isinstance(obj, dict):
                    obj.setdefault("_file", path.name)
                rows.append(obj)
    return rows

rows = load_logs_jsonl("trace_*.jsonl")
rows = [r for r in rows if r['event'] == 'api_call']
rows_bad = [r for r in rows if r['status'] != 200 and r['attempt'] == 5]

api_summary = f'\nTotal API calls: {len(rows)}\nBad API calls: {len(rows_bad)}\nError %: {round(len(rows_bad)/len(rows), 2)}\n'

with out.open("a", encoding="utf-8") as f:
    f.write(api_summary)
