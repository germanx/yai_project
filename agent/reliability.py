import requests
import time

from typing import Callable, TypeVar
from openai import RateLimitError, APIConnectionError, APITimeoutError

from support import journal

MAX_ATTEMPTS = 5
BASE_DELAY = 0.5
TIMEOUT = 5
RETRIABLE = {429, 500, 502, 503, "no_response"}

T = TypeVar("T")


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


def write_with_check(path: str, 
                     headers: str,
                     payload: dict = {},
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


def llm_with_retry(
    call: Callable[[], T],
    max_retries: int = 5,
    base_delay: float = 1.0,
    max_delay: float = 30.0,
) -> T:
    """
    Выполняет вызов LLM с экспоненциальной задержкой и джиттером
    при получении 429 (RateLimitError) или обрыве соединения.
    """
    for attempt in range(max_retries + 1):
        try:
            return call()
        except (RateLimitError, APIConnectionError, APITimeoutError) as e:
            if attempt == max_retries:
                raise

            # Если сервер вернул заголовок Retry-After (обычно при 429), учитываем его
            retry_after = None
            if isinstance(e, RateLimitError) and getattr(e, "response", None) is not None:
                header_val = e.response.headers.get("Retry-After")
                if header_val and header_val.isdigit():
                    retry_after = float(header_val)

            if retry_after is not None:
                delay = min(retry_after, max_delay)
            else:
                # Экспоненциальная задержка + случайный разброс (jitter)
                delay = min(base_delay * (2 ** attempt), max_delay)

            print(f"[Retry {attempt + 1}/{max_retries}] Ошибка ({type(e).__name__}). Повтор через {delay:.2f} сек...")
            time.sleep(delay)

