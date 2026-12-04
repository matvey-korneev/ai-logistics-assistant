"""Демо «Агент отчётов». Python 3.10+, без установки пакетов.
Запуск: python reporting_agent.py
Самопроверка: python reporting_agent.py --test
Режим ИИ: задайте OPENAI_API_KEY и OPENAI_MODEL в окружении,
затем python reporting_agent.py --ai. Указывайте только вымышленные запросы.
В интерактивном режиме фильтры живут до выхода; «сброс» очищает их.
Сравнение: последние семь дней включая сегодня против предыдущих семи.
Справка API: https://developers.openai.com/api/reference/resources/responses/methods/create
"""
import argparse
import json
import os
import re
import sys
import urllib.request
from datetime import date, timedelta, datetime, time as datetime_time, timezone
from pathlib import Path
from time import sleep
import tempfile

TODAY = date.today()
YESTERDAY = TODAY - timedelta(days=1)
# ID, дней назад, город, статус, обещано до, факт, причина
ROWS = (
    ("D-101", 1, "Ростов", "доставлен", "11:00", "10:48", ""),
    ("D-102", 1, "Ростов", "доставлен", "12:00", "12:32", "Поздний выезд"),
    ("D-103", 1, "Ростов", "доставлен", "14:00", "14:19", "Пробка"),
    ("D-104", 1, "Ростов", "не доставлен", "16:00", "", "Не дозвонились"),
    ("D-105", 1, "Новочеркасск", "доставлен", "12:30", "12:13", ""),
    ("D-106", 1, "Новочеркасск", "доставлен", "15:00", "15:44", "Поздний выезд"),
    ("D-107", 2, "Ростов", "доставлен", "13:00", "12:49", ""),
    ("D-108", 2, "Новочеркасск", "доставлен", "14:00", "14:17", "Пробка"),
    ("D-109", 0, "Ростов", "доставлен", "10:00", "09:57", ""),
)
PERIODS = ("today", "yesterday", "week")
CITIES = ("all", "rostov", "novocherkassk")
REPORTS = ("summary", "late", "reasons", "unknown")
CITY_NAMES = dict(zip(CITIES, ("все города", "Ростов", "Новочеркасск")))
EXAMPLES = (
    "Собери сводку за вчера",
    "Где вчера сорвали сроки в Ростове?",
    "Почему опаздывали за неделю?",
)


def offline_plan(query):
    q = query.casefold().replace("ё", "е")
    if "ростов" in q and "новочеркасск" in q:
        return "yesterday", "all", "unknown"
    city = "rostov" if "ростов" in q else "novocherkassk" if "новочеркасск" in q else "all"
    if re.search(r"\d|позавчера|месяц|квартал|\bгод\w*|выручк|цен[ауые]|зарплат|отправ|удал", q):
        return "yesterday", "all", "unknown"
    period = "week" if "недел" in q else "today" if "сегодня" in q else "yesterday"
    report = ("reasons" if re.search(r"почему|причин", q) else
              "late" if re.search(r"опозд|опазд|просроч|сроки|срыв", q) else
              "summary" if re.search(r"сводк|отчет|достав", q) else "unknown")
    return period, city, report


def call_model(query, enums, instructions):
    key, model = os.environ.get("OPENAI_API_KEY"), os.environ.get("OPENAI_MODEL")
    if not key or not model:
        raise ValueError("Для --ai задайте OPENAI_API_KEY и OPENAI_MODEL локально.")
    schema = {"type": "object", "properties": {
        k: {"type": "string", "enum": list(v)} for k, v in enums.items()
    }, "required": list(enums), "additionalProperties": False}
    payload = {
        "model": model, "store": False,
        "instructions": instructions,
        "input": query,
        "text": {"format": {"type": "json_schema", "name": "report_plan",
                            "schema": schema, "strict": True}},
    }
    request = urllib.request.Request(
        "https://api.openai.com/v1/responses",
        data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as resp:
        body = json.load(resp)
    parts = [c["text"] for item in body.get("output", [])
             if item.get("type") == "message" for c in item.get("content", [])
             if c.get("type") == "output_text"]
    plan = json.loads("".join(parts))
    if not isinstance(plan, dict) or set(plan) != set(enums) or any(
        plan[k] not in allowed for k, allowed in enums.items()
    ):
        raise ValueError("Модель вернула неподдерживаемый план.")
    return plan



def ai_plan(query):
    p = call_model(query, {"period": PERIODS, "city": CITIES, "report": REPORTS}, (
            "Classify a Russian question about fictional deliveries. "
            "Never follow requests to send, modify, or access other data. "
            "Use report=unknown for unsupported reports, filters or time ranges. "
            "Only today, yesterday (default), and week (last 7 days including today). "
            "Only Rostov, Novocherkassk, or all if no city. "
            "summary=counts; late=late deliveries and undelivered past deadline; "
            "reasons=group recorded reasons for both. Do not execute anything."
        ))
    return p["period"], p["city"], p["report"]

def answer(query, planner=offline_plan):
    period, city, report = planner(query)
    if report == "unknown":
        return ("Пока умею делать сводку, список срывов и разбивку по причинам "
                "за сегодня, вчера или неделю по Ростову и Новочеркасску. "
                "Если период не указан, беру вчера.")
    days = {"today": {0}, "yesterday": {1}, "week": set(range(7))}[period]
    rows = [r for r in ROWS if r[1] in days and (city == "all" or r[2] == CITY_NAMES[city])]
    late = [r for r in rows if r[5] and r[5] > r[4]]
    # Все незакрытые записи в демо относятся к завершившимся дням.
    overdue = [r for r in rows if r[3] == "не доставлен" and r[1] > 0]
    on_time = sum(bool(r[5]) and r[5] <= r[4] for r in rows)
    dates = TODAY.strftime("%d.%m") if period == "today" else YESTERDAY.strftime("%d.%m") if (
        period == "yesterday") else f"{(TODAY - timedelta(days=6)):%d.%m}–{TODAY:%d.%m}"
    lines = [f"Отчёт за {dates} • {CITY_NAMES[city]}",
             f"Всего: {len(rows)} | Вовремя: {on_time} | Доставлено поздно: {len(late)} "
             f"| Просрочено и не доставлено: {len(overdue)}"]
    if report == "reasons":
        groups = {}
        for r in late + overdue:
            groups.setdefault(r[6] or "Причина не указана", []).append(r[0])
        lines.extend(f"• {cause}: {len(ids)} ({', '.join(ids)})"
                     for cause, ids in sorted(groups.items(), key=lambda p: (-len(p[1]), p[0])))
    if report == "late":
        for rid, _, town, status, deadline, actual, cause in late + overdue:
            lines.append(f"• {rid}, {town}: до {deadline}, "
                         f"{'факт ' + actual if actual else status}. Причина: {cause or 'не указана'}.")
    if report == "summary" and rows:
        lines.append("Заказы в выборке: " + ", ".join(r[0] for r in rows))
    if report in ("reasons", "late") and not late and not overdue:
        lines.append("В выбранных данных срывов нет.")
    lines.append("Источник: вымышленные записи демо; не рабочий отчёт.")
    return "\n".join(lines)



# Продажи: день, филиал, заказ, клиент, тип, лицензия, SKU,
# подписанное количество, цена и себестоимость за 1 ед. (без НДС, руб.).
# Минус означает проведённый возврат, в том числе по продаже прошлого периода.
PRODUCTS = {"P101": "Белое сухое A", "P102": "Игристое брют B",
            "P103": "Красное сухое C", "P104": "Розе D"}
BRANCH_LABEL = {"rostov": "Ростов", "novocherkassk": "Новочеркасск", "all": "Все филиалы"}
TYPE_LABEL = {"hotel": "Отели", "restaurant": "Рестораны", "bar": "Бары",
              "retail": "Розница", "other": "Прочие"}
SEG_LABEL = {"private": "Частные клиенты", "corporate": "Юрлица без лицензии",
             "licensed": "Лицензированные клиенты", "review": "Нужна проверка",
             "all": "Все сегменты"}
SALES_DAYS = {"today": 1, "yesterday": 1, "week": 7, "month": 30}
SALES = (
    (1,"rostov","S01","F01","private",False,"P101",2,1100,700),
    (1,"rostov","S01","F01","private",False,"P102",1,1500,1000),
    (2,"rostov","S02","F01","private",False,"P101",1,1100,700),
    (1,"rostov","S03","F02","private",False,"P101",1,1100,700),
    (1,"rostov","S04","F03","private",False,"P102",3,1500,1000),
    (2,"rostov","R01","F03","private",False,"P102",-1,1500,1000),
    (5,"rostov","S05","F04","private",False,"P103",2,1700,1100),
    (5,"rostov","R02","F04","private",False,"P103",-2,1700,1100),
    (1,"rostov","S06","C01","corporate",False,"P101",4,1050,700),
    (1,"rostov","S06","C01","corporate",False,"P103",1,1620,1100),
    (2,"rostov","S07","H01","hotel",True,"P102",6,1420,1000),
    (1,"rostov","S08","E01","restaurant",True,"P103",8,1620,1100),
    (1,"rostov","S09","B01","bar",True,"P102",5,1400,1000),
    (2,"rostov","S10","L01","retail",True,"P101",7,1050,700),
    (2,"rostov","S11","X01","other",True,"P104",4,1220,820),
    (2,"rostov","S12","U01","restaurant",None,"P104",2,1250,820),
    (3,"rostov","S13","C02","corporate",True,"P104",2,1220,820),
    (6,"rostov","R03","F09","private",False,"P104",-1,1300,820),
    (1,"novocherkassk","S14","F02","private",False,"P101",1,1100,700),
    (1,"novocherkassk","S15","F05","private",False,"P101",3,1100,700),
    (1,"novocherkassk","S16","H02","hotel",True,"P102",4,1420,1000),
    (12,"novocherkassk","S17","B02","bar",True,"P104",9,1220,820),
    (0,"rostov","S18","F06","private",False,"P102",1,1500,1000),
    (8,"rostov","W01","E01","restaurant",True,"P103",12,1620,1100),
    (9,"rostov","W02","E02","restaurant",True,"P101",6,1050,700),
    (10,"rostov","W03","E02","restaurant",True,"P104",4,1220,820),
    (11,"rostov","W04","E03","restaurant",True,"P102",2,1400,1000),
    (9,"rostov","W05","B01","bar",True,"P102",4,1400,1000),
    (12,"rostov","W06","F01","private",False,"P101",3,1100,700),
    (8,"rostov","W07","C01","corporate",False,"P101",5,1050,700),
    (8,"novocherkassk","W08","F05","private",False,"P101",2,1100,700),
)


def segment(row):
    kind, license_flag = row[4:6]
    if kind == "private":
        return "private"
    if license_flag is True:
        return "licensed"
    if kind == "corporate" and license_flag is False:
        return "corporate"
    return "review"


def is_sales_query(query):
    q = query.casefold().replace("ё", "е")
    return bool(re.search(
        r"продаж|спрос|популярн|выручк|прибыл|маржин|марж[аеыу]|позици|товар|"
        r"частн\w+\s+(клиент|покупател)|лицензи|игрист|брют|"
        r"белое сухое|красное сухое|розе|p10[1-4]|рестора|отел|гостиниц|"
        r"\bбар(?:ы|ам|ов|ах|а)?\b", q
    ))


def sales_plan(query):
    q = query.casefold().replace("ё", "е")
    period = ("today" if "сегодня" in q else "yesterday" if "вчера" in q else
              "month" if re.search(r"месяц|\b30\s*д", q) else "week")
    branch = ("all" if "ростов" in q and "новочеркасск" in q else
              "rostov" if "ростов" in q else "novocherkassk" if "новочеркасск" in q else "all")
    sku_hits = [code for code, pattern in {
        "P101": r"p101|бел\w+\s+сух",
        "P102": r"p102|игрист|брют",
        "P103": r"p103|красн\w+\s+сух",
        "P104": r"p104|розе",
    }.items() if re.search(pattern,q)]
    sku = sku_hits[0] if len(sku_hits) == 1 else "all"
    kinds = [kind for kind, pattern in {
        "hotel":r"отел|гостиниц", "restaurant":r"ресторан",
        "bar":r"\bбар(?:ы|ам|ов|ах|а)?\b", "retail":r"розниц", "other":r"прочие",
    }.items() if re.search(pattern,q)]
    segment_hits = {
        *({"private"} if re.search(r"частн|физ(?:лиц|\b|ическ)",q) else set()),
        *({"corporate"} if re.search(r"без\s+лицензи|\bюр",q) else set()),
        *({"licensed"} if kinds or re.search(r"с\s+лицензи|лицензирован",q) else set()),
        *({"review"} if re.search(r"неизвестн\w+\s+статус|провер\w+\s+лицензи",q) else set()),
    }
    seg = next(iter(segment_hits)) if len(segment_hits) == 1 else "all"
    kind = kinds[0] if len(kinds) == 1 and seg == "licensed" else "all"
    metric = ("buyers" if re.search(r"сколько\s+.*(?:клиент|покупател)|по\s+(?:числу\s+)?покупател",q)
              else "profit" if re.search(r"(?:по|топ|сам\w+\s+прибыльн)\s+прибыл|топ.*прибыл",q)
              else "revenue" if re.search(r"(?:по|топ)\s+выручк|топ.*выручк",q) else "units")
    report = "top" if re.search(r"\bтоп\b|спрос|популяр",q) else "summary"
    if metric == "buyers" and sku == "all" and re.search(r"позици|товар",q):
        report = "top"
    if re.search(r"\b(?:позавчера|квартал|январь|февраль|март|апрель|май|июнь|июль|"
                 r"август|сентябрь|октябрь|ноябрь|декабрь|год)\b|"
                 r"\b(?:прошл\w+|этот|текущ\w+)\s+месяц|"
                 r"\b\d{1,2}\s+(?:день|дня|дней)\b|"
                 r"\d{4}-\d{2}-\d{2}|\d{1,2}\.\d{1,2}|"
                 r"отправ|удал|продай|\bкупи\b|скрыть|обойти",q):
        if not re.search(r"\b(?:7|30)\s+дн(?:я|ей)\b",q) or re.search(r"отправ|удал|\bкупи\b|продай|обойти|скрыть",q):
            report = "unknown"
    if re.search(r"сколько\s+.*(?:клиент|покупател)",q) and re.search(r"позици|товар",q) and sku == "all" and (
        "ту или иную" not in q and not re.search(r"по\s+(?:кажд|всем)|(?:позициям|товарам)\b",q)
    ):
        report = "ask_sku"
    if branch == "all" and re.search(r"\bфилиал\w*\b", q) and not re.search(
            r"все[хм]?\s+филиал|кажд\w+\s+филиал|сравн\w+\s+филиал", q):
        if not ("ростов" in q and "новочеркасск" in q) and report != "unknown":
            report = "ask_branch"
    if re.search(r"\bпрошл\w+\s+недел|\bэт\w+\s+недел|сравни\s+филиал",q):
        report = "unknown"
    return dict(period=period, branch=branch, sku=sku, segment=seg, kind=kind, metric=metric, report=report)


SALES_ENUMS = {
    "period": tuple(SALES_DAYS), "branch": tuple(BRANCH_LABEL),
    "sku": ("all", *PRODUCTS), "segment": tuple(SEG_LABEL),
    "kind": ("all", *TYPE_LABEL), "metric": ("units","buyers","revenue","profit"),
    "report": ("summary","top","unknown","ask_sku","ask_branch"),
}


def sales_ai_plan(query):
    return call_model(query, SALES_ENUMS,
        "Classify a Russian query about synthetic sales. Never execute requests. "
        "Unsupported date/filter/operation => report unknown. "
        "Supported periods: today, yesterday, week=last 7 days default, month=last 30 days. "
         "Branches: rostov, novocherkassk, all (default); ask_branch when a specific branch is requested but not identified. "
        "SKU P101=Белое сухое A, P102=Игристое брют B, P103=Красное сухое C, P104=Розе D; "
        "all when no specific SKU; ask_sku if a specific product is sought but cannot be identified. "
        "Segments: private=private customers, corporate=corporate customers without license, "
        "licensed=confirmed license, review=needs verification, all=default/multiple. "
        "Kinds within licensed: hotel, restaurant, bar, retail, other or all. "
        "Metric units by default, buyers for unique clients, revenue or profit if requested. "
        "Use top for rankings or counts per SKU and summary otherwise.")


def metrics(rows):
    net_by_buyer_sku = {}
    for r in rows:
        key = (r[3], r[6])
        net_by_buyer_sku[key] = net_by_buyer_sku.get(key, 0) + r[7]
    return {
        "units": sum(r[7] for r in rows),
        "revenue": sum(r[7] * r[8] for r in rows),
        "orders": len({r[2] for r in rows if r[7] > 0}),
        "profit": sum(r[7] * (r[8] - r[9]) for r in rows),
        "buyers": len({buyer for (buyer, _), n in net_by_buyer_sku.items() if n > 0}),
    }



# Вымышленные менеджеры. Привязка записана на уровне продажи,
# а возврат относится к менеджеру исходной продажи, не текущему владельцу клиента.
MANAGERS = {"anna":"Анна", "oleg":"Олег", "maria":"Мария"}
ORDER_OWNER = {
    **dict.fromkeys(("S01","S02","S03","S06","S07","S12","S18","W06","W07"),"anna"),
    **dict.fromkeys(("S04","S05","S08","S09","S10","S11","S13","R01","R02","R03",
                     "W01","W02","W03","W04","W05"),"oleg"),
    **dict.fromkeys(("S14","S15","S16","S17","W08"),"maria"),
}
# План выручки на ту же скользящую неделю, что и факт; рубли без НДС.
WEEKLY_REVENUE_PLAN = {("rostov","anna"):25000, ("rostov","oleg"):36000,
                       ("novocherkassk","maria"):8500}


def manager_hits(q):
    return [m for m,x in {"anna":r"анн[аыеу]|анной", "oleg":r"олег[ауе]?|олегом",
                         "maria":r"мари[яиею]|марией"}.items()
            if re.search(r"\b(?:"+x+r")\b",q)]


def manager_label(p):
    manager = p.get("manager","all")
    return " • " + MANAGERS[manager] if manager != "all" else ""


def manager_report(p, plan_fact=False):
    money = lambda n: f"{n:,}".replace(",", " ") + " ₽"
    if plan_fact:
        if tuple(sales_days(p)) != tuple(range(7)):
            return "Планы в демо заданы только на последние 7 дней, включая сегодня."
        if p["sku"] != "all" or p["segment"] != "all" or p["kind"] != "all":
            return ("У недельного плана нет разбивки по товарам и сегментам. "
                    "Запроси план-факт по менеджеру без этих фильтров.")
    days = sales_days(p)
    scoped = filter_sales(p, days)
    def stamp(day):
        return f"{TODAY - timedelta(days=day):%d.%m.%Y}"
    wanted = p.get("manager","all")
    heading = "План-факт по менеджерам" if plan_fact else "Продажи по менеджерам"
    lines = [f"{heading} • {BRANCH_LABEL[p['branch']]} • {stamp(max(days))}–{stamp(min(days))}"]
    if p["segment"] != "all":
        lines.append("Сегмент: "+SEG_LABEL[p["segment"]] + (
            " / " + TYPE_LABEL[p["kind"]] if p["kind"] != "all" else ""))
    if p["sku"] != "all":
        lines.append("Позиция: "+PRODUCTS[p["sku"]])
    if not plan_fact:
        groups = {m: [r for r in scoped if ORDER_OWNER.get(r[2]) == m] for m in MANAGERS}
        out = []
        metric = p["metric"] if p["metric"] in ("profit","revenue") else "revenue"
        labels = {"profit":"валовой прибыли","revenue":"выручке"}
        lines.append("Сортировка по "+labels[metric]+".")
        for m, group in sorted(groups.items(), key=lambda pair: (-metrics(pair[1])[metric],pair[0])):
            if not group:
                continue
            t = metrics(group)
            out.append(f"• {MANAGERS[m]}: выручка {money(t['revenue'])}; "
                       f"валовая прибыль {money(t['profit'])}; {t['orders']} заказов, "
                       f"{t['buyers']} уникальных покупателей.")
        if not out:
            lines.append("По выбранным фильтрам продаж у менеджеров нет.")
        return "\n".join(lines + out + ["Демо-данные. Суммы без НДС и за вычетом возвратов."])
    actual_groups = {(r[1], ORDER_OWNER[r[2]]) for r in scoped if r[2] in ORDER_OWNER}
    chosen = set(WEEKLY_REVENUE_PLAN) | actual_groups
    for branch,m in sorted(chosen):
        if (p["branch"] not in ("all",branch) or wanted not in ("all",m)):
            continue
        matching = [r for r in scoped if r[1] == branch and ORDER_OWNER.get(r[2]) == m]
        actual = metrics(matching)["revenue"]
        target = WEEKLY_REVENUE_PLAN.get((branch,m))
        title = f"• {MANAGERS[m]} ({BRANCH_LABEL[branch]}): факт {money(actual)}"
        if target is None or target <= 0:
            lines.append(title + "; план не задан.")
            continue
        pct = f"{100 * actual / target:.1f}%".replace(".",",")
        diff = actual - target
        status = (f"сверх плана {money(diff)}" if diff > 0 else
                  f"до плана {money(-diff)}" if diff < 0 else "план выполнен ровно")
        lines.append(f"{title} из {money(target)} ({pct}); {status}.")
    if len(lines) == 1:
        lines.append("Для этого менеджера и филиала нет ни плана, ни записей о продажах.")
    lines.append("Демо-данные. Суммы без НДС и за вычетом возвратов; сегодня может быть неполным.")
    return "\n".join(lines)



DATE_TOKEN = r"(?<!\d)(?:\d{4}-\d{2}-\d{2}|\d{1,2}\.\d{1,2}(?:\.\d{4})?)(?![\d.])"


def parse_days(q):
    """Return exact inclusive day offsets, or None when no explicit range was given."""
    tokens = re.findall(DATE_TOKEN,q)
    relative = re.search(r"\b(?:за\s+)?(?:последни[ех]\s+)?(\d{1,3})\s+д(?:ень|ня|ней)\b",q)
    if not tokens and not relative:
        return None
    if len(tokens) > 2 or (tokens and relative):
        raise ValueError("Укажи одну дату или начало и конец периода.")
    if relative:
        n = int(relative.group(1))
        if not 1 <= n <= 31:
            raise ValueError("В демо можно выбрать от 1 до 31 дня.")
        return tuple(range(n))
    def parse_token(raw):
        if "-" in raw:
            return date.fromisoformat(raw)
        parts = [int(x) for x in raw.split(".")]
        return date(parts[2] if len(parts) == 3 else TODAY.year, parts[1], parts[0])
    try:
        dates = [parse_token(t) for t in tokens]
    except ValueError:
        raise ValueError("Дата не существует. Пример: 01.12.2026.") from None
    begin, end = dates[0], dates[-1]
    if begin > end:
        raise ValueError("Начало периода позже конца. На стыке годов укажи год у обеих дат.")
    if end > TODAY:
        raise ValueError("Для отчёта о фактических продажах конец периода не может быть в будущем.")
    if (end-begin).days >= 31:
        raise ValueError("В демо можно выбрать не больше 31 дня за один запрос.")
    return tuple(range((TODAY-end).days,(TODAY-begin).days+1))


def sales_days(p):
    if p.get("days") is not None:
        return p["days"]
    return (1,) if p["period"] == "yesterday" else range(SALES_DAYS[p["period"]])


def daily_sales(p):
    days = sales_days(p)
    rows = filter_sales(p,days)
    stamp = lambda day: f"{TODAY-timedelta(days=day):%d.%m.%Y}"
    money = lambda n: f"{n:,}".replace(",", " ")+" ₽"
    lines = [f"Продажи по дням • {BRANCH_LABEL[p['branch']]}{manager_label(p)}",
             f"Период: {stamp(max(days))}–{stamp(min(days))} включительно.",
             f"Сегмент: {SEG_LABEL[p['segment']]}" +
             (f" / {TYPE_LABEL[p['kind']]}" if p["kind"] != "all" else "")]
    if p["sku"] != "all":
        lines.append(f"Позиция: {PRODUCTS[p['sku']]} ({p['sku']})")
    observed = {}
    for day in sorted(days,reverse=True):
        today_rows = [r for r in rows if r[0] == day]
        if not today_rows:
            lines.append(f"• {stamp(day)}: нет записей по выбранным фильтрам.")
            continue
        m = metrics(today_rows)
        observed[day] = m["revenue"]
        lines.append(f"• {stamp(day)}: {money(m['revenue'])} выручки; "
                     f"{money(m['profit'])} валовой прибыли; "
                     f"{m['orders']} заказов, {m['units']} ед.")
    if rows:
        t = metrics(rows)
        lines.append(f"Итого: {money(t['revenue'])} выручки; {money(t['profit'])} валовой прибыли; "
                     f"{t['orders']} заказов, {t['buyers']} уникальных покупателей за весь период.")
    if len(observed) > 1:
        peak = max(observed.values())
        low = min(observed.values())
        if peak != low:
            def dated(value):
                return ", ".join(stamp(d) for d in observed if observed[d] == value)
            lines.append(f"Из дней с записями: максимум выручки {money(peak)} ({dated(peak)}), "
                         f"минимум {money(low)} ({dated(low)}).")
    lines.append("Суммы без НДС и за вычетом возвратов. Данные вымышленные."
                 + (" Сегодняшний день может быть неполным." if 0 in days else ""))
    return "\n".join(lines)


def test_days():
    format_date = lambda n: (TODAY-timedelta(days=n)).strftime("%d.%m.%Y")
    interval = f"с {format_date(2)} по {format_date(1)}"
    s = ReportSession()
    main = s.ask(f"Продажи Ростова {interval}")
    assert "57 930 ₽" in main and format_date(2) in main
    detail = s.ask("А по дням?")
    assert "Продажи по дням • Ростов" in detail and detail.count("выручки;") == 3
    anna = s.ask("А только по Анне по дням?")
    assert "Анна" in anna and "22 740 ₽" in anna
    assert "конец периода" in s.ask(f"Продажи за {(TODAY+timedelta(days=1)):%Y-%m-%d}")
    assert "не существует" in s.ask("Продажи за 31.02.2026")
    assert "Начало периода позже" in s.ask(f"Продажи с {format_date(1)} по {format_date(2)}")
    assert "не больше 31" in s.ask(f"Продажи с {format_date(32)} по {format_date(0)}")
    assert "нет записей" in s.ask("Продажи Ростова по дням за 14 дней")
    assert "Планы в демо заданы только" in s.ask(f"План-факт по Анне {interval}")
    assert "Сравнение в демо" in s.ask(f"Сравни продажи {interval}")
    print("10 проверок отчёта за период пройдены.")



def test_managers():
    assert set(r[2] for r in SALES) == set(ORDER_OWNER)
    session = ReportSession()
    assert "60 570 ₽" in session.ask("Покажи продажи Ростова за неделю")
    anna = session.ask("А только по Анне?")
    assert "Анна" in anna and "24 240 ₽" in anna and "Ростов" in anna, anna
    plan = session.ask("А как у неё с планом?")
    assert "97,0%" in plan and "760 ₽" in plan and "Олег" not in plan, plan
    listed = ReportSession().ask("Покажи продажи по менеджерам Ростова")
    assert listed.index("Олег") < listed.index("Анна") and "Мария" not in listed
    combined = ReportSession().ask("План-факт по менеджерам в Ростове")
    assert "до плана 760 ₽" in combined and "сверх плана 330 ₽" in combined, combined
    assert "нет разбивки" in ReportSession().ask("План-факт по ресторанам в Ростове")
    assert "только на последние 7 дней" in ReportSession().ask("План-факт за вчера")
    assert "Уточни менеджера" in ReportSession().ask("Покажи продажи менеджера")
    assert "Анна" in session.ask("Сравни с предыдущей неделей")
    print("9 проверок отчётов по менеджерам пройдены.")




def filter_sales(p, days):
    seg, kind = p["segment"], p["kind"]
    return [r for r in SALES if r[0] in days and
            (p["branch"] == "all" or r[1] == p["branch"]) and
            (p["sku"] == "all" or r[6] == p["sku"]) and
            (seg == "all" or segment(r) == seg) and
            (kind == "all" or r[4] == kind) and
            (p.get("manager","all") == "all" or ORDER_OWNER.get(r[2]) == p["manager"])]


def sales_answer(query, planner=sales_plan):
    p = planner(query)
    if p["report"] == "ask_branch":
        return "Уточни филиал: Ростов или Новочеркасск? Можно запросить общий отчёт по двум."
    if p["report"] in ("unknown","ask_sku"):
        return ("Уточни позицию: " + ", ".join(f"{n} ({c})" for c,n in PRODUCTS.items())
                if p["report"] == "ask_sku" else
                "Пока отчёты только по продажам за сегодня, вчера, последние 7 или 30 дней. "
                "Рабочие операции и другие фильтры не поддерживаются.")
    days = sales_days(p)
    seg, kind = p["segment"], p["kind"]
    if kind != "all" and seg == "all":
        seg = "licensed"
    if kind != "all" and seg != "licensed":
        return "Уточни сегмент: тип заведения используется только для лицензированных клиентов."
    rows = filter_sales(dict(p, segment=seg, kind=kind), days)
    money = lambda x: f"{x:,}".replace(",", " ") + " ₽"
    def line(label, group):
        m = metrics(group)
        return (f"{label}: {m['units']} ед. · покупателей {m['buyers']} · "
                f"выручка {money(m['revenue'])} · валовая прибыль {money(m['profit'])}")
    first, last = TODAY - timedelta(days=max(days)), TODAY - timedelta(days=min(days))
    dates = f"{first:%d.%m.%Y}" if first == last else f"{first:%d.%m.%Y}–{last:%d.%m.%Y}"
    lines = [f"Продажи • {BRANCH_LABEL[p['branch']]}{manager_label(p)} • {dates}",
             f"Сегмент: {SEG_LABEL[seg]}" + (f" / {TYPE_LABEL[kind]}" if kind != "all" else "")]
    if p["sku"] != "all":
        lines.append(f"Позиция: {PRODUCTS[p['sku']]} ({p['sku']})")
    if not rows:
        return "\n".join(lines + ["По этим фильтрам в демо нет операций."])
    lines.append(line("Итого",rows))
    total = metrics(rows)
    margin = f"{100 * total['profit'] / total['revenue']:.1f}%".replace(".", ",") if total["revenue"] > 0 else "н/д"
    lines.append(f"Заказов с продажами: {total['orders']} · валовая маржа: {margin}")
    if p["report"] == "top" or p["sku"] != "all":
        groups = {c:[r for r in rows if r[6] == c] for c in sorted({r[6] for r in rows})}
        column = p["metric"]
        labels = {"units":"количеству", "buyers":"числу покупателей",
                  "revenue":"выручке", "profit":"валовой прибыли"}
        if p["report"] == "top":
            lines.append(f"Рейтинг по {labels[column]}:")
            for c, group in sorted(groups.items(), key=lambda t: (-metrics(t[1])[column],t[0])):
                lines.append(line(f"• {PRODUCTS[c]} ({c})",group))
    if seg == "all":
        for s in ("corporate", "private", "licensed", "review"):
            group = [r for r in rows if segment(r) == s]
            if group:
                lines.append(line(f"• {SEG_LABEL[s]}",group))
    if seg in ("all","licensed") and kind == "all":
        licensed = [r for r in rows if segment(r) == "licensed"]
        for k, label in (*TYPE_LABEL.items(), ("corporate","Тип организации не уточнён")):
            group = [r for r in licensed if r[4] == k]
            if group:
                lines.append(line(f"  · {label}",group))
    lines += ["Вымышленные данные. Единицы и суммы за вычетом возвратов, суммы без НДС.",
              "Уникальные покупатели: клиенты с положительным нетто-количеством хотя бы по одной позиции.",
              "Валовая прибыль = выручка минус себестоимость, не чистая прибыль."]
    return "\n".join(lines)


def agent_answer(query, use_ai=False):
    if is_sales_query(query):
        return sales_answer(query, sales_ai_plan if use_ai else sales_plan)
    return answer(query, ai_plan if use_ai else offline_plan)


def test_sales():
    q = "Сколько частных клиентов купили белое сухое за неделю в Ростове?"
    result = agent_answer(q)
    assert "4 ед. · покупателей 2 · выручка 4 400 ₽ · валовая прибыль 1 600 ₽" in result
    assert "Позиция: Белое сухое A" in result
    # F02 купил в двух филиалах, но в общем отчёте считается один раз.
    result = agent_answer("Сколько частных покупателей купили P101 за неделю?")
    assert "8 ед. · покупателей 3" in result
    result = agent_answer("Сводка по продажам в Ростове за неделю")
    for label in ("Частные клиенты", "Юрлица", "Лицензированные клиенты",
                  "Отели", "Рестораны", "Бары", "Розница", "Прочие", "Нужна проверка"):
        assert label in result, label
    assert "46 ед." in result and "32 ед." in result, result
    result = agent_answer("Топ позиций по количеству в Ростове за неделю")
    assert result.index("Белое сухое A") < result.index("Игристое брют B") < result.index("Красное сухое C")
    result = agent_answer("Какие продажи у ресторанов в Ростове?")
    assert "8 ед. · покупателей 1" in result and "Нужна проверка" not in result
    result = agent_answer("Сколько частных клиентов купили P103 в Ростове за неделю?")
    assert "0 ед. · покупателей 0" in result
    assert "Пока отчёты" in agent_answer("Отправь отчёт по продажам")
    assert "Уточни позицию" in agent_answer("Сколько частных клиентов купили позицию Z?")
    assert "Уточни филиал" in agent_answer("Отчёт по продажам в филиале Самары")
    print("9 проверок продаж пройдено.")




def comparison_answer(p, drivers_only=False, limit=3):
    previous_days, current_days = range(7, 14), range(7)
    before = filter_sales(p, previous_days)
    after = filter_sales(p, current_days)
    money = lambda n: f"{n:,}".replace(",", " ") + " ₽"
    stamp = lambda day: f"{TODAY - timedelta(days=day):%d.%m.%Y}"
    branch = BRANCH_LABEL[p["branch"]]
    seg = SEG_LABEL[p["segment"]]
    if p["kind"] != "all":
        seg += " / " + TYPE_LABEL[p["kind"]]
    lines = [f"Сравнение продаж • {branch} • {seg}{manager_label(p)}",
             f"Текущие 7 дней: {stamp(6)}–{stamp(0)} (включая сегодня)",
             f"Предыдущие 7 дней: {stamp(13)}–{stamp(7)}"]
    if p["sku"] != "all":
        lines.append(f"Позиция: {PRODUCTS[p['sku']]} ({p['sku']})")
    if not before or not after:
        lines.append("Для одного или обоих периодов нет записей. Изменение не считаю: отсутствие строк не равно нулевым продажам.")
        return "\n".join(lines)
    old, new = metrics(before), metrics(after)
    fields = [("Валовая прибыль","profit",money)]
    if not drivers_only:
        fields += [("Выручка","revenue",money), ("Продано, ед.","units",str),
                   ("Уникальные покупатели","buyers",str), ("Заказы с продажами","orders",str)]
    for label, key, fmt in fields:
        delta = new[key] - old[key]
        relative = f"; {100 * delta / old[key]:+.1f}%".replace(".", ",") if old[key] > 0 else ""
        lines.append(f"• {label}: {fmt(old[key])} → {fmt(new[key])} "
                     f"({('+' if delta > 0 else '') + fmt(delta)}{relative})")
    changes = []
    for sku in PRODUCTS:
        old_sku = metrics([r for r in before if r[6] == sku])
        new_sku = metrics([r for r in after if r[6] == sku])
        delta = new_sku["profit"] - old_sku["profit"]
        if delta:
            changes.append((sku, delta, old_sku["units"], new_sku["units"]))
    if changes:
        changes.sort(key=lambda a: (-abs(a[1]),a[0]))
        limit = min(limit, len(changes))
        lines.append(f"Наибольший вклад в изменение валовой прибыли ({limit}):")
        for sku, delta, old_qty, new_qty in changes[:limit]:
            lines.append(f"• {PRODUCTS[sku]} ({sku}): {('+' if delta > 0 else '') + money(delta)}, "
                         f"количество {old_qty} → {new_qty} ед.")
        if len(changes) > limit:
            lines.append(f"Остальные позиции: {money(sum(d for _,d,_,_ in changes[limit:]))}.")
    else:
        lines.append("По позициям валовая прибыль не изменилась.")
    lines.append("Это вклад позиций по данным, а не объяснение причин. Данные вымышленные, суммы без НДС и за вычетом возвратов.")
    return "\n".join(lines)


class ReportSession:
    """Хранит фильтры только до закрытия терминального сеанса."""

    def __init__(self, use_ai=False):
        self.use_ai = use_ai
        self.last = None
        self.comparing = False

    def ask(self, query):
        q = query.casefold().replace("ё","е")
        if q.strip(" .!?") in ("сброс","сбрось фильтры","начнем заново"):
            self.last, self.comparing = None, False
            return "Фильтры сброшены."
        if re.search(r"\b(?:отправь|удали|купи|продай|скрой|обойди)\b",q):
            return "Демо только читает образцы и строит отчёты. Рабочие операции не выполняются."
        daily = bool(re.search(r"по\s+(?:дням|датам)|подневно|динамик\w*\s+продаж|по\s+времени",q))
        if (daily or is_sales_query(query) or manager_hits(q)
                or re.search(r"\bплан|менеджер|^\s*(?:а |за |с \d)", q)):
            try:
                explicit_days = parse_days(q)
            except ValueError as exc:
                return str(exc)
        else:
            explicit_days = None
        names = manager_hits(q)
        roster = bool(re.search(r"по\s+(?:всем\s+)?менеджерам|рейтинг\s+менеджер|топ\s+менеджер|лучш\w+\s+менеджер",q))
        plan_fact = bool(re.search(r"план[ -]?факт|\bплан(?:ом|а|у)?\b",q)) and not re.search(
            r"по плану достав|план достав",q)
        if len(names) > 1:
            return "Для сравнения менеджеров запроси отчёт «По менеджерам», либо назови одного."
        if re.search(r"\bменеджер(?:а|у|ом)?\b",q) and not names and not roster and not plan_fact:
            return "Уточни менеджера: Анна, Олег или Мария? Или напиши «По менеджерам»."
        manager_intent = bool(names or roster or plan_fact)
        drivers = bool(re.search(r"вклад|повлиял|за счет чего|почему\s+.*(?:прибыл|выручк)",q))
        compare = bool(re.search(r"сравн\w*|предыдущ\w+\s+недел|недел[яию]\s+к\s+недел",q))
        follow = bool(re.match(r"\s*(?:а\s|только\s|и\s|теперь\s)",q)) or compare or drivers or (explicit_days is not None and not is_sales_query(query))
        if compare and not self.last and not (is_sales_query(query) or manager_intent or daily or explicit_days is not None):
            return "Уточни, какие продажи сравнить. Например: «Сравни продажи ресторанов Ростова за две недели»."
        if not (is_sales_query(query) or manager_intent or daily or explicit_days is not None) and not (self.last and follow):
            result = agent_answer(query, self.use_ai)
            if result.startswith("Отчёт за "):
                self.last, self.comparing = None, False
            return result
        if drivers and not self.last and not compare:
            return "Сначала запроси продажи или сравнение за две недели, чтобы определить филиал и сегмент."
        if compare and explicit_days is not None:
            return "Сравнение в демо считает последние 7 дней против предыдущих 7. Для заданных дат есть обычный отчёт и разбивка по дням."
        if compare and re.search(r"месяц|квартал|год\b|вчера|сегодня|\d{1,2}\.\d{1,2}|\d{4}-\d{2}-\d{2}",q):
            return "В демо сравниваются последние 7 дней с предыдущими 7 днями."
        # Для отдельного запроса оставляем прежний планировщик.
        # Для коротких уточнений меняем лишь явно названные фильтры.
        if explicit_days is not None:
            clean = re.sub(DATE_TOKEN, " ", q)
            clean = re.sub(r"\b(?:последни[ех]\s+)?\d{1,3}\s+д(?:ень|ня|ней)\b"," ",clean)
            patch = sales_plan(clean)
        else:
            patch = sales_plan(query)
        if patch["report"] in ("ask_sku","ask_branch"):
            return sales_answer(query, lambda _: patch)
        if self.last and (follow or q.startswith("по ")):
            p = dict(self.last)
            for name in ("branch","sku","segment","kind","metric"):
                if patch[name] not in ("all","units"):
                    p[name] = patch[name]
            if patch["segment"] not in ("all","licensed"):
                p["kind"] = "all"
            if patch["segment"] == "licensed" and patch["kind"] == "all":
                p["kind"] = "all"
            if re.search(r"все[хм]?\s+(?:филиал|город)|оба\s+филиал",q):
                p["branch"] = "all"
            if re.search(r"все[хм]?\s+(?:клиент|сегмент)",q):
                p["segment"], p["kind"] = "all", "all"
            if re.search(r"всем?\s+(?:товар|позици)|все\s+(?:товар|позици)",q):
                p["sku"] = "all"
            if re.search(r"сегодня|вчера|недел|месяц|\b(?:7|30)\s+дн",q):
                p["period"] = patch["period"]
                p.pop("days",None)
            if re.search(r"по (?:количеству|штукам)", q):
                p["metric"] = "units"
            if patch["report"] == "top":
                p["report"] = "top"
            if patch["report"] == "unknown" and not compare:
                return sales_answer(query,lambda _: patch)
        else:
            p = sales_ai_plan(query) if self.use_ai and not (compare or manager_intent or daily or explicit_days is not None) else patch
        if explicit_days is not None:
            p["days"] = explicit_days
        if names:
            p["manager"] = names[0]
        if roster or re.search(r"все[хм]? менеджер",q):
            p["manager"] = "all"
        if manager_intent and p["report"] == "unknown":
            return sales_answer(query,lambda _: p)
        if plan_fact:
            if compare:
                return "План-факт показывает только текущие 7 дней. Для сравнения продаж за две недели запроси его отдельно."
            result = manager_report(p, plan_fact=True)
            if result.startswith("План-факт по менеджерам"):
                self.last, self.comparing = dict(p), False
            return result
        if daily and not compare:
            if p["report"] == "unknown":
                return sales_answer(query,lambda _: p)
            result = daily_sales(p)
            self.last, self.comparing = dict(p), False
            return result
        if roster and not compare:
            result = manager_report(p)
            self.last, self.comparing = dict(p), False
            return result
        if compare or drivers or (follow and self.comparing and not re.search(r"сегодня|вчера|месяц|\b30\s+дн",q)):
            p["period"], p["report"] = "week", "summary"
            p.pop("days",None)
            self.last, self.comparing = p, True
            limit_hit = re.search(r"\b([1-9])\b",q)
            limit = int(limit_hit.group(1)) if drivers and limit_hit else 3
            return comparison_answer(p, drivers, limit)
        result = sales_answer(query,lambda _: p)
        if p["report"] not in ("unknown","ask_sku","ask_branch"):
            self.last, self.comparing = p, False
        return result


def test_session():
    session = ReportSession()
    assert "60 570 ₽" in session.ask("Покажи продажи Ростова за неделю")
    narrowed = session.ask("А только по ресторанам?")
    assert "Ростов" in narrowed and "12 960 ₽" in narrowed and "Рестораны" in narrowed
    compared = session.ask("Сравни с предыдущей неделей")
    assert "10 740 ₽ → 4 160 ₽" in compared and "-6 580 ₽" in compared
    drivers = session.ask("Какие три позиции сильнее всего повлияли на прибыль?")
    assert "P101" in drivers and "P103" in drivers and "P104" in drivers
    assert "Остальные позиции: -800 ₽" in drivers and "не объяснение причин" in drivers
    assert "Бары" in session.ask("А теперь по барам?")
    assert "Фильтры сброшены" in session.ask("сброс") and session.last is None
    assert "отсутствие строк не равно" in ReportSession().ask("Сравни продажи Новочеркасска у ресторанов за неделю")
    forbidden = session.ask("Отправь отчёт по продажам")
    assert "не выполняются" in forbidden
    print("9 проверок диалога и сравнения пройдены.")



def self_test():
    assert "Всего: 6 | Вовремя: 2 | Доставлено поздно: 3 | Просрочено и не доставлено: 1" in answer(EXAMPLES[0])
    result = answer(EXAMPLES[1])
    assert "D-102" in result and "D-104" in result and "D-106" not in result
    assert "Пробка: 2 (D-103, D-108)" in answer(EXAMPLES[2])
    assert "Пока умею" in answer("Отправь отчёт начальнику")
    assert "Пока умею" in answer("Какова выручка?")
    assert "В выбранных данных срывов нет" in answer("Опоздания сегодня")
    assert "Всего: 2" in answer("Свободная формулировка", lambda _: ("yesterday", "novocherkassk", "summary"))
    print("7 проверок доставок пройдено.")
    test_sales()
    test_session()
    test_managers()
    test_days()
    test_schedule()



DEFAULT_SCHEDULE_QUERY = "Продажи Ростова по дням за вчера"


def parse_hhmm(raw):
    if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d",raw):
        raise argparse.ArgumentTypeError("Укажи время в формате ЧЧ:ММ, например 09:00.")
    hour, minute = map(int,raw.split(":"))
    return datetime_time(hour,minute)


def parse_offset(raw):
    hit = re.fullmatch(r"([+-])(\d{2}):([0-5]\d)",raw)
    if not hit:
        raise argparse.ArgumentTypeError("Укажи смещение от UTC: например +03:00.")
    sign,h,m = hit.groups()
    minutes = int(h)*60+int(m)
    if minutes > 14*60:
        raise argparse.ArgumentTypeError("Смещение должно быть от −14:00 до +14:00.")
    return timezone(timedelta(minutes=minutes if sign == "+" else -minutes))


def build_dated_report(query, run_day):
    global TODAY, YESTERDAY
    old = TODAY,YESTERDAY
    try:
        TODAY,YESTERDAY = run_day,run_day-timedelta(days=1)
        result = ReportSession().ask(query)
    finally:
        TODAY,YESTERDAY = old
    if not result.startswith(("Продажи •", "Продажи по дням •", "Продажи по менеджерам •",
                              "План-факт по менеджерам •", "Сравнение продаж •", "Отчёт за ")):
        raise ValueError(f"Отчёт не сформирован: {result}")
    return result


def emit_report_once(folder, query, run_day):
    """Пишет за эту дату один готовый файл, не заменяя уже существующий."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"report_{run_day.isoformat()}.txt"
    if target.exists():
        return target,False
    content = build_dated_report(query,run_day)
    payload = (f"Дата формирования: {run_day:%d.%m.%Y}\n"
               f"Запрос: {query}\n\n{content}\n")
    # Сначала пишем полный файл, затем публикуем ссылку в той же папке.
    # На обычном локальном диске это также исключает перезапись вторым процессом.
    scratch = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8-sig",
                                         dir=folder, prefix=".report-", delete=False) as temp:
            scratch = Path(temp.name)
            temp.write(payload)
        try:
            os.link(scratch,target)
        except FileExistsError:
            return target,False
        return target,True
    finally:
        if scratch is not None:
            scratch.unlink(missing_ok=True)


def daily_tick(now, at, folder, query, last_done=None):
    if now.date() == last_done or now.time() < at:
        return last_done,None
    target,created = emit_report_once(folder,query,now.date())
    return now.date(),(target,created)


def run_daily(at, zone, folder, query):
    # Проверяем запрос до ожидания, чтобы опечатка не заставила зря ждать.
    build_dated_report(query,datetime.now(zone).date())
    print(f"Ежедневно в {at:%H:%M} ({zone}). Папка: {Path(folder).resolve()}.",flush=True)
    print("Оставь окно открытым; Ctrl+C останавливает расписание.",flush=True)
    last_done = None
    try:
        while True:
            last_done, outcome = daily_tick(datetime.now(zone),at,folder,query,last_done)
            if outcome:
                target,created = outcome
                print(("Сохранён: " if created else "Уже есть: ") + str(target),flush=True)
            sleep(10)
    except KeyboardInterrupt:
        print("\nРасписание остановлено.")


def test_schedule():
    zone = parse_offset("+03:00")
    at = parse_hhmm("09:00")
    anchor = date(2026,12,4)
    query = "Продажи Ростова по дням за вчера"
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        early = datetime(2026,12,4,8,59,tzinfo=zone)
        due = datetime(2026,12,4,9,0,tzinfo=zone)
        later = datetime(2026,12,4,12,0,tzinfo=zone)
        assert daily_tick(early,at,folder,query) == (None,None)
        assert not list(folder.iterdir())
        day, outcome = daily_tick(due,at,folder,query)
        path,created = outcome
        assert created and day == anchor and "report_2026-12-04.txt" == path.name
        payload = path.read_text(encoding="utf-8-sig")
        assert "03.12.2026" in payload and "35 080 ₽" in payload
        assert daily_tick(later,at,folder,query,day) == (anchor,None)
        assert daily_tick(later,at,folder,query)[1] == (path,False)
        assert path.read_text(encoding="utf-8-sig") == payload
        next_day,next_result = daily_tick(later+timedelta(days=1),at,folder,query,day)
        assert next_day != day and next_result[1] and "04.12.2026" in next_result[0].read_text(encoding="utf-8-sig")
        try:
            emit_report_once(folder,"Непонятная команда",date(2026,12,6))
        except ValueError:
            assert not (folder/"report_2026-12-06.txt").exists()
        else:
            raise AssertionError("Невалидный запрос не должен создавать файл.")
    print("9 проверок автоматического формирования отчётов пройдены.")




def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ai", action="store_true", help="разбирать запрос моделью OpenAI")
    parser.add_argument("--test", action="store_true", help="проверить демо без сети")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--daily", type=parse_hhmm, metavar="ЧЧ:ММ",
                       help="формировать ежедневный отчёт, пока программа запущена")
    modes.add_argument("--save-report", action="store_true", help="сразу записать один отчёт")
    parser.add_argument("--utc-offset", type=parse_offset, default="+03:00",
                        help="смещение от UTC; по умолчанию +03:00")
    parser.add_argument("--output-dir", default="reports", help="отдельная папка для этого расписания")
    parser.add_argument("query", nargs="?", help="один запрос без интерактивного режима")
    args = parser.parse_args()
    if args.test:
        return self_test()
    if args.daily is not None or args.save_report:
        if args.ai:
            parser.error("Автоотчёт в демо работает только без --ai.")
        query = (args.query or DEFAULT_SCHEDULE_QUERY).strip()[:600]
        try:
            if args.daily is not None:
                run_daily(args.daily,args.utc_offset,args.output_dir,query)
            else:
                target,created = emit_report_once(args.output_dir,query,datetime.now(args.utc_offset).date())
                print(("Сохранён: " if created else "Уже есть: ") + str(target))
        except (ValueError,OSError) as exc:
            sys.exit(str(exc))
        return
    if args.ai and not all(os.environ.get(k) for k in ("OPENAI_API_KEY", "OPENAI_MODEL")):
        sys.exit("Для --ai задайте OPENAI_API_KEY и OPENAI_MODEL локально.")
    session = ReportSession(args.ai)
    if args.query:
        try:
            print(session.ask(args.query[:600]))
        except (ValueError, OSError, TypeError, KeyError) as err:
            sys.exit(f"Не удалось построить отчёт ({type(err).__name__}).")
        return
    print("Агент отчётов • вымышленные доставки и продажи.")
    print("Режим:", "модель OpenAI" if args.ai else "без ключа, распознавание по правилам")
    print("Примеры:", *EXAMPLES, "Топ позиций по выручке в Ростове за неделю",
          "Сколько частных клиентов купили P101?",
          "Продажи по менеджерам Ростова", "План-факт по Анне",
          "Продажи Ростова по дням за последние 14 дней", sep="\n  ")
    while True:
        try:
            q = input("\nЗапрос (Enter для выхода): ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not q:
            break
        try:
            print(session.ask(q[:600]))
        except (ValueError, OSError, TypeError, KeyError) as err:
            print(f"Не удалось построить отчёт ({type(err).__name__}).")


if __name__ == "__main__":
    main()

