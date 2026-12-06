import os
import time
import requests
from datetime import timedelta, date
from dotenv import load_dotenv
from support import journal

MAX_ATTEMPTS = 3
BASE_DELAY = 0.5
TIMEOUT = 5
RETRIABLE = {429, 500, 502, 503, "no_response"}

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


def read_with_retry(path: str, headers:str=None, params:dict={}) -> dict | None:
    """GET с таймаутом, ретраями и экспоненциальной паузой."""
    delay = BASE_DELAY
    for attempt in range(1, MAX_ATTEMPTS + 1):
        start = time.monotonic()
        try:
            response = requests.get(
                path, 
                headers=headers,
                params=params, 
                timeout=TIMEOUT,
            )
            status = response.status_code
        except requests.exceptions.RequestException:
            response = None
            status = "no_response"  # таймаут или обрыв соединения

        took = time.monotonic() - start
        journal.log_call("GET", path, params, status, attempt, took)
        
        if response is not None and status == 200:
            return response
        if status not in RETRIABLE:
            return None
        if attempt < MAX_ATTEMPTS:
            time.sleep(delay)
            delay *= 2
    return None


def refund_with_check(path: str, 
                     headers: str,
                     payload: dict,
                     request_id: str | None = None) -> dict | None:
    """POST: повторяет только идемпотентный запрос — с ключом."""
    body = dict(payload)
    max_attempts = 1
    if request_id is not None:
        body["request_id"] = request_id
        max_attempts = MAX_ATTEMPTS
    delay = BASE_DELAY
    for attempt in range(1, max_attempts + 1):
        start = time.monotonic()
        try:
            response = requests.post(
                path, 
                headers=headers,
                json=body, 
                timeout=TIMEOUT,
            )
            status = response.status_code
        except requests.exceptions.RequestException:
            response = None
            status = "no_response"
        took = time.monotonic() - start
        journal.log_call("POST", path, body, status, attempt, took)
        if response is not None and status == 200:
            return response.json()
        if status not in RETRIABLE:
            return None
        if attempt < max_attempts:
            time.sleep(delay)
            delay *= 2
    return None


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
    response = refund_with_check(f"{PARTNER_URL}/refund", 
                          headers=partner_headers, 
                          payload=payload,
                          request_id=f"refund-{order_id}")
    if response:
        return response.json()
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
    return {
        "iso": current_date.isoformat(),
        "text": f"{current_date.day} {MONTHS_RU[current_date.month]} {current_date.year}",
    }
