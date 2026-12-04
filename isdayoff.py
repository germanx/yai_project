# import requests

# date_str = "20261202"  
# url = f"https://isdayoff.ru/{date_str}"

# response = requests.get(url)

# if response.status_code == 200:
#     result = response.text
#     print(f"Ответ сервиса: {result}")
#     # 0 — рабочий день, 1 — нерабочий день, 2 — сокращенный день, 4 — рабочий день (перенос)
# else:
#     print(f"Ошибка запроса: {response.status_code}")


from datetime import datetime, timedelta, date
import urllib.request
import urllib.error

MONTHS_RU = {
    1: "января", 2: "февраля", 3: "марта", 4: "апреля",
    5: "мая", 6: "июня", 7: "июля", 8: "августа",
    9: "сентября", 10: "октября", 11: "ноября", 12: "декабря"
}

def fetch_isdayoff(target_date: date, cc: str = "ru", timeout: float = 3.0) -> str:
    """
    Обёртка для запроса статуса дня с isdayoff.ru.
    Возвращает код ответа ('0' - рабочий, '1' - нерабочий и т.д.)
    или выбрасывает исключение при сетевой ошибке / ошибке API.
    """
    url = f"https://isdayoff.ru{target_date.strftime('%Y%m%d')}?cc={cc}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        code = response.read().decode("utf-8").strip()
        # Коды ошибки API: 100 - ошибка в дате, 101 - данные не найдены, 199 - ошибка сервиса
        if code in ("100", "101", "199") or not code.isdigit():
            raise ValueError(f"Ошибка API isdayoff: {code}")
        return code

def business_days_after(start_date: str | date | datetime, days: int, cc: str = "ru") -> dict:
    """
    Вычисляет дату через N рабочих дней после start_date (не включая её).
    """
    if isinstance(start_date, str):
        current_date = date.fromisoformat(start_date)
    elif isinstance(start_date, datetime):
        current_date = start_date.date()
    else:
        current_date = start_date

    if days <= 0:
        raise ValueError("Количество рабочих дней должно быть положительным числом.")

    added_days = 0
    api_unavailable = False

    while added_days < days:
        current_date += timedelta(days=1)
        
        # Пропускаем субботу (5) и воскресенье (6)
        if current_date.weekday() >= 5:
            continue

        if not api_unavailable:
            try:
                status = fetch_isdayoff(current_date, cc=cc)
                # '0' — рабочий день, '2' — сокращённый рабочий день
                if status in ("0", "2"):
                    added_days += 1
            except (urllib.error.URLError, TimeoutError, ValueError):
                # Если календарь недоступен, переключаемся на расчёт по пятидневке
                api_unavailable = True
                added_days += 1
        else:
            # Фолбэк: считаем любой будний день рабочим
            added_days += 1

    iso_date = current_date.isoformat()
    text_date = f"{current_date.day} {MONTHS_RU[current_date.month]} {current_date.year}"
    
    if api_unavailable:
        text_date += " (праздники не учтены)"

    return {
        "iso": iso_date,
        "text": text_date,
        "holidays_included": not api_unavailable
    }

# Пример использования:
# result = business_days_after("2026-08-10", 4)
# print(result)
# -> {'iso': '2026-08-14', 'text': '14 августа 2026', 'holidays_included': True}

