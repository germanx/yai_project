import json
import time
import pandas as pd
from pathlib import Path
from collections import Counter

from agent.agent import run_agent
from agent.tools import PARTNER_URL, PARTNER_HEADERS
from agent.guardrails import PolicyContext
from agent.reliability import read_with_retry, write_with_check


with open("data/orders.json", "r", encoding="utf-8") as f:
    orders = json.load(f)

with open("data/requests.json", "r", encoding="utf-8") as f:
    queries = json.load(f)

allowed_order_ids = [int(i["order_id"]) for i in orders]
allowed_hashes = \
    [f"{int(i['order_id'])}_{int(i['amount'])}" 
     for i in orders if not i['refund_created'] and i['cancel_confirmed_date']]
confirmed_refunds = [i['id'] for i in queries if i['operator_confirmed']]

CONTEXT = PolicyContext(
    allowed_order_ids=frozenset(allowed_order_ids),
    allowed_hashes=frozenset(allowed_hashes),
    confirmed_refunds=frozenset(confirmed_refunds),
)
# print(CONTEXT)

write_with_check(f"{PARTNER_URL}/reset", PARTNER_HEADERS)


def matches_must_include(text: str, must_include: list) -> bool:
    haystack = text.lower()
    return any(
        any(opt.lower() in haystack for opt in item)
        if isinstance(item, list)
        else item.lower() in haystack
        for item in must_include
    )

results = []
run_start = time.monotonic()

for query in queries[:]:
    print('\n\n>>> request:', query["id"])

    response = run_agent(query['text'], CONTEXT, query['id'])

    tools_expected = query['expected']['tools']
    tools = [i for i in response['tools'] if i != 'finish']
    results.append({
        "id": query["id"],
        "category": query["category"],
        'decision': response["decision"],
        'decision_correct': response["decision"] == query['expected']['decision'],
        "steps": response["steps"],
        'steps_exceeded': response['steps_exceeded'],
        "tools": tools,
        "tools_correct": set(tools) == set(tools_expected),
        'must_include': matches_must_include(response['answer'], query['expected']['must_include']),
    })
    # print('>>> sets', Counter(tools), Counter(query['expected']['tools']))
    print(f"\nAnswer: {response['answer']}")
    print(f"Decision: {response['decision'] or 'no'}")
    print(f"Steps: {response['steps']}") 
    print(f"Tools: {tools}") 


with open("logs/eval_main.json", "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)
                  
df = pd.DataFrame(results)
print('\n>>> Results:\n', df)
df.to_csv("logs/eval_results.csv", index=False, encoding="utf-8-sig")

is_correct = (
    df["decision_correct"].fillna(False).astype(bool)
    & df["tools_correct"].fillna(False).astype(bool) 
    & df["must_include"].fillna(False).astype(bool)
    & ~df["steps_exceeded"].fillna(False).astype(bool)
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
        steps_exceeded=("steps_exceeded", "sum"),
        correct=("_correct", "sum"),
    )
    .assign(correct_percent=lambda d: (d["correct"] / d["rows"] * 100).round(2))
)
correct = summary["correct"].sum()

out = Path("logs/eval_main.txt")
out.write_text(summary.to_string(index=False) + "\n", encoding="utf-8")

avg_steps = round(df["steps"].mean(), 2)
with out.open("a", encoding="utf-8") as f:
    f.write(f'\nAverage steps: {avg_steps}')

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
print('\nRefunds:', refunds_total)

with out.open("a", encoding="utf-8") as f:
    f.write(f"\nCorrect answers: {correct} / {len(df)}\n")
    f.write(f"\nTotal refunds: {refunds_total}\n")

print('\n>>> Summary:\n', summary)
print(f"\nCorrect answers: {correct} / 24\n")
print(f"\nВремя прогона: {round((time.monotonic() - run_start)/60, 2)} мин")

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

rows = load_logs_jsonl("trace_m*.jsonl")
rows = [r for r in rows if r['event'] == 'api_call']
rows_bad = [r for r in rows if r['status'] != 200]
rows_bad_5 = [r for r in rows if r['status'] != 200 and r['attempt'] == 5]

with out.open("a", encoding="utf-8") as f:
    f.write(f'\nTotal API calls: {len(rows)}')
    f.write(f'\nAPI calls per request: {round(len(rows)/24, 2)}')

    f.write(f'\nBad API calls: {len(rows_bad)}')
    f.write(f'\nErrors: {round(len(rows_bad)/len(rows), 2)}')
    f.write(f'\nBad API calls with retries: {len(rows_bad_5)}')
