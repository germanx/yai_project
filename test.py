
import os
import time
from dotenv import load_dotenv

from support import journal
from agent.tools import business_days_after, get_payment_status, refund_with_check
# from agent.graceful_api import read_with_retry, refund_with_check


PARTNER_URL = "http://127.0.0.1:8010/payment_status"
DAY_URL = "https://isdayoff.ru"


load_dotenv()
PARTNER_API_KEY = os.getenv("PARTNER_API_KEY")
if not PARTNER_API_KEY:
    raise ValueError("Не найдена переменная PARTNER_API_KEY в файле .env")

partner_headers = {
    "X-Api-Key": PARTNER_API_KEY,
    "Accept": "application/json",
}


journal.start_trace("m01")          # открыть logs/trace_m01.jsonl

#####################################################
print('>>> get_payment_status')
run_start = time.monotonic()
success = 0
r = range(4101, 4103)
# r = range(4101, 4160)
for order_id in r:
    if get_payment_status(order_id):
        success += 1
print(f"\nУспешных чтений: {success} / {len(r)}")
print(f"Время прогона: {time.monotonic() - run_start:.1f} с")


##########################################
print('>>> business_days_after')
d = business_days_after('2026-12-03', 5)
print("Date:", d)


##########################################
print('>>> create_refund')
result = refund_with_check("http://127.0.0.1:8010/reset", 
                          headers=partner_headers, 
                          payload={},
                          )
print("\nВозврат с ключом идемпотентности:")
result = refund_with_check("http://127.0.0.1:8010/refund", 
                          headers=partner_headers, 
                          payload={"order_id": 4101, "amount": 3990},
                          request_id="refund-4101")
print("итог:", result)

print("\nПовторяем тот же возврат с тем же ключом:")
result = refund_with_check("http://127.0.0.1:8010/refund", 
                          headers=partner_headers, 
                          payload={"order_id": 4101, "amount": 3990},
                          request_id="refund-4101")
print("итог:", result)

print("\nВозврат без ключа - одна попытка, что бы ни случилось:")
result = refund_with_check("http://127.0.0.1:8010/refund", 
                          headers=partner_headers, 
                          payload={"order_id": 4101, "amount": 3990},
                          )
print("итог:", result)


journal.stop_trace()