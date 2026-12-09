from support.llm import LLMClient
from support.schemas import TOOL_SCHEMAS

llm = LLMClient()
messages = [{"role": "user", "content": "Какая сумма у заказа 4125?"}]
calls, usage = llm.chat(messages, TOOL_SCHEMAS)
print(calls)
# [{"id": ..., "name": "get_order", "arguments": {..., "order_id": "4125"}}]
# usage["content"] - текст, если модель ответила словами, а не вызовом
print('>>> usage:', usage)
