
from datetime import datetime, timedelta, date
import time

import os
from dotenv import load_dotenv


from call_with_retry import read_with_retry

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

MAX_ATTEMPTS = 3
BASE_DELAY = 0.5
TIMEOUT = 5

RETRIABLE = {429, 500, 502, 503, "no_response"}

MONTHS_RU = {
    1: "января", 2: "февраля", 3: "марта", 4: "апреля",
    5: "мая", 6: "июня", 7: "июля", 8: "августа",
    9: "сентября", 10: "октября", 11: "ноября", 12: "декабря"
}


def get_payment_status(order_id: str) -> dict | None:
  ''' 
  Статус платежа у партнёра - возвращает словарь шлюза со статусом, 
  а после исчерпания попыток — словарь с полем error.
  '''
  params = {"order_id": order_id}

  response = read_with_retry(
        f"{PARTNER_URL}", 
        headers=partner_headers, 
        params=params, 
    )
  if response:
    return response.json()
  return None


def business_days_after(start_date, days) -> str:
    '''
    Дата через N рабочих дней после start_date (не включая её).
    Возвращает дату в формате ISO и в текстовом виде, например «14 августа 2026».
    '''
    if isinstance(start_date, str):
        current_date = date.fromisoformat(start_date)
    elif isinstance(start_date, datetime):
        current_date = start_date.date()
    else:
        current_date = start_date
    if days <= 0:
        raise ValueError("Количество рабочих дней должно быть положительным числом.")
    
    added_days = 0
    api_available = True
    while added_days < days:
        current_date += timedelta(days=1)
        
        # Пропускаем субботу (5) и воскресенье (6)
        if current_date.weekday() >= 5:
            continue

        if api_available:
            response = read_with_retry(f'{DAY_URL}/{current_date.strftime('%Y%m%d')}')

            if not response:
                api_available = False
                added_days += 1
            elif int(response.text) == 0:
                added_days += 1
        else:
            # Fallback
            added_days += 1

    return f"{current_date.day} {MONTHS_RU[current_date.month]} {current_date.year}"


# print('>>> get_payment_status')
# run_start = time.monotonic()
# success = 0
# r = range(4101, 4160)
# for order_id in r:
#     if get_payment_status(order_id):
#         success += 1
# print(f"\nУспешных чтений: {success} / {len(r)}")
# print(f"Время прогона: {time.monotonic() - run_start:.1f} с")


print('>>> business_days_after')
d = business_days_after('20261203', 5)
print("Date:", d)