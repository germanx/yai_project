import json
import time
import requests

from support import journal
from agent.agent import run_agent
from agent.guardrails import PolicyContext

with open("data/orders.json", "r", encoding="utf-8") as f:
    orders = json.load(f)

allowed_order_ids = [i["order_id"] for i in orders]
hashes = [f"{i['order_id']}_{i['amount']}" for i in orders if i['refund_created'] == True]

CONTEXT = PolicyContext(
    allowed_order_ids=frozenset(allowed_order_ids),
    confirmed_draft_hashes=hashes,
)
# print(CONTEXT)

with open("data/requests.json", "r", encoding="utf-8") as f:
    reqs = json.load(f)

requests.post("http://127.0.0.1:8010/reset")

run_start = time.monotonic()

for item in reqs[:2]:
    print('\n\n>>> request:', item["id"])
    journal.start_trace(item["id"])         
    answer, steps, usage = run_agent(item['text'], CONTEXT, item['id'])

    print("\nAnswer:\n" + answer)
    print(f"\nSteps: {steps}, usage: {usage}") 
    journal.stop_trace()

print(f"\nВремя прогона: {round((time.monotonic() - run_start)/60, 2)} минут")
