import requests
import time

MAX_ATTEMPTS = 3
BASE_DELAY = 0.5
TIMEOUT = 5
RETRIABLE = {429, 500, 502, 503, "no_response"}

SECRET_FIELDS = {"api_key", "token", "password", "request_id"}

API_LOG = []  # Копилка попыток — по ней будем считать метрики


def log_call(method, path, params, status, attempt, took):
    """Одна строка лога на каждую попытку вызова внешнего API."""
    shown = {}
    if params:
        shown = {
            key: ("***" if key in SECRET_FIELDS else value)
            for key, value in params.items() 
        }
    API_LOG.append({"method": method, "path": path,
                    "status": status, "attempt": attempt})
    print(f"[api] {method} {path} {shown} -> {status} "
          f"(attempt {attempt}, {took:.1f}s)")


def read_with_retry(path: str, headers=None, params=None) -> dict | None:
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
        log_call("GET", path, params, status, attempt, took)
        
        if response is not None and status == 200:
            return response
        
        if status not in RETRIABLE:
            return None
        
        if attempt < MAX_ATTEMPTS:
            time.sleep(delay)
            delay *= 2

    return None
