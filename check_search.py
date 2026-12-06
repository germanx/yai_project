from support.data import search_regulations, get_order, ORDERS

ret = search_regulations("сколько дней возврат после отмены")
print('>>> search_regulations', ret)
# {"found": [{"code": "Р-07", "title": ..., "text": ...}, ...]}
ret = get_order("4106")
print('>>> get_order', ret)
# {"order_id": 4106, "shop": ..., "amount": 3990, "status": "cancelled",
#  "cancel_confirmed_date": "2026-08-07", "refund_created": False, ...}