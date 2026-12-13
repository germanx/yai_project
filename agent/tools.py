import os
from datetime import timedelta, date
from dotenv import load_dotenv

from .reliability import read_with_retry, write_with_check


PARTNER_URL = "http://127.0.0.1:8010"
DAY_URL = "https://isdayoff.ru"

load_dotenv()
PARTNER_API_KEY = os.getenv("PARTNER_API_KEY")
if not PARTNER_API_KEY:
    raise ValueError("Не найдена переменная PARTNER_API_KEY в файле .env")

PARTNER_HEADERS = {
    "X-Api-Key": PARTNER_API_KEY,
    "Accept": "application/json",
}

MONTHS_RU = {
    1: "января", 2: "февраля", 3: "марта", 4: "апреля",
    5: "мая", 6: "июня", 7: "июля", 8: "августа",
    9: "сентября", 10: "октября", 11: "ноября", 12: "декабря"
}


def get_payment_status(order_id: str) -> dict | None:
  ''' 
  Ищет статус платежа у партнёра. Возвращает словарь шлюза со статусом, 
  а после исчерпания попыток — словарь с полем error.
  '''
  params = {"order_id": order_id}

  response = read_with_retry(
        f"{PARTNER_URL}/payment_status", 
        headers=PARTNER_HEADERS, 
        params=params, 
    )
  if response:
    return response.json()
  return None


def create_refund(order_id, amount):
    ''' Оформляет возврат по заказу '''
    payload = {
        "order_id": order_id,
        "amount": amount,
    }
    response = write_with_check(f"{PARTNER_URL}/refund", 
                          headers=PARTNER_HEADERS, 
                          payload=payload,
                          request_id=f"refund-{order_id}")
    if response:
        # print('>>> create_refund', response)
        return response
    return None


def business_days_after(start_date: str, days: int) -> str:
    '''
    Возвращает дату через N рабочих дней после start_date (не включая её) в формате ISO и в текстовом виде, например «14 августа 2026».
    '''
    current_date = date.fromisoformat(start_date)
    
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

    date_text = f"{current_date.day} {MONTHS_RU[current_date.month]} {current_date.year}"  
    if not api_available:
        date_text += ' (без учета праздничных дней)'
    return {
        "iso": current_date.isoformat(),
        "text": date_text,
    }
