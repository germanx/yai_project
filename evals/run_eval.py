import json
from agent.agent import run_agent
from agent.guardrails import PolicyContext
from support import journal

with open("data/orders.json", "r", encoding="utf-8") as f:
    orders = json.load(f)

allowed_order_ids = [i["order_id"] for i in orders]

refunds = frozenset(
    frozenset((k, d[k]) for k in ("order_id", "amount") if k in d)
    for d in orders if d['refund_created'] == True
)
# print(refunds)

CONTEXT = PolicyContext(
    allowed_order_ids=frozenset(allowed_order_ids),
    refunds=refunds,
)
# print(CONTEXT)

with open("data/requests.json", "r", encoding="utf-8") as f:
    requests = json.load(f)

###############
for item in requests[:2]:
    journal.start_trace(item["id"])         

    answer, steps, usage = run_agent(item['text'], '', 0)
    print("\nAnswer:\n" + answer)
    print(f"\Steps: {steps}, usage: {usage}") 

    journal.stop_trace()
