import json
import time
import requests
import pandas as pd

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
        "steps": response["steps"],
        "tools": response["tools"],
        "tools_correct": all(i in response['tools'] for i in query['expected']['tools']),
        'must_include': matches_must_include(response['answer'], query['expected']['must_include']),
        'error': response['error']
    })

    print(f"\nAnswer: {response['answer']}")
    print(f"Guardrails: {response['guardrail'] or 'no'}")
    print(f"Steps: {response['steps']}") 
    print(f"Tools: {response['tools']}") 

    journal.stop_trace()

with open("logs/eval_main.json", "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)
                  
df = pd.DataFrame(results)
print('\n>>> Results:\n', df)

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
print('Refunds:\n', refunds_df)

summary = (
    df.groupby("category", as_index=False)
      .agg(
          rows=('category', 'size'),
          steps_avg=("steps", "mean"),
          errors=("error", "sum"),
      )
)
summary.to_csv("logs/eval_main.txt", sep="\t", index=False, encoding="utf-8")

print('\n>>> Summary:\n', summary)
print(f"\nВремя прогона: {round((time.monotonic() - run_start)/60, 2)} мин")
