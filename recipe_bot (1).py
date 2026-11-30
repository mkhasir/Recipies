"""Telegram-бот: случайный рецепт (≤600 ккал на порцию) по дню недели.

Пн — курица, Вт — говядина, Ср — свинина, Чт — рыба,
Пт — грибы, Сб — тофу, Вс — утка.

Нужны переменные окружения (в GitHub — Secrets):
  SPOONACULAR_API_KEY, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
"""

import html
import json
import os
import random
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

TIMEZONE = "Australia/Sydney"
MAX_CALORIES = 600

# день недели (0 = понедельник) -> (название по-русски, варианты ингредиента для поиска)
MENU = {
    0: ("Курица", ["chicken"]),
    1: ("Говядина", ["beef"]),
    2: ("Свинина", ["pork"]),
    3: ("Рыба", ["salmon", "cod", "tuna", "tilapia", "halibut", "white fish", "mackerel", "trout"]),
    4: ("Грибы", ["mushrooms"]),
    5: ("Тофу", ["tofu"]),
    6: ("Утка", ["duck"]),
}
DAY_NAMES = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"]


def get_json(url, params):
    full = url + "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(full, timeout=30) as resp:
        return json.load(resp)


def find_recipe(api_key, ingredient):
    base = {
        "apiKey": api_key,
        "maxCalories": MAX_CALORIES,
        "sort": "random",
        "number": 1,
        "addRecipeInformation": "true",
        "addRecipeNutrition": "true",
        "instructionsRequired": "true",
    }
    # сначала ищем по ингредиенту, если ничего — по названию блюда
    for extra in ({"includeIngredients": ingredient}, {"query": ingredient}):
        data = get_json("https://api.spoonacular.com/recipes/complexSearch", {**base, **extra})
        for recipe in data.get("results", []):
            if calories(recipe) <= MAX_CALORIES:
                return recipe
    return None


def nutrient(recipe, name):
    for n in recipe.get("nutrition", {}).get("nutrients", []):
        if n.get("name") == name:
            return n.get("amount", 0)
    return 0


def calories(recipe):
    return nutrient(recipe, "Calories")


def fmt_amount(x):
    x = round(x, 1)
    return str(int(x)) if x == int(x) else str(x)


# ---------- перевод американских единиц в метрические ----------
_FRACTIONS = {"½": ".5", "⅓": ".33", "⅔": ".67", "¼": ".25", "¾": ".75", "⅛": ".125"}
_NUM = r"(\d+\s+\d+/\d+|\d+/\d+|\d*\.?\d+)"
_RANGE = _NUM + r"(?:\s*(?:-|–|to)\s*" + _NUM + r")?"

# (регэксп единицы, множитель, метрическая единица)
_UNITS = [
    (r"fl\.?\s*oz\.?|fluid\s+ounces?", 29.57, "ml"),
    (r"oz\.?|ounces?", 28.35, "g"),
    (r"lbs?\.?|pounds?", 453.6, "g"),
    (r"cups?|c\.(?=\s)", 240, "ml"),
    (r"quarts?|qt\.?", 946, "ml"),
    (r"pints?|pt\.?", 473, "ml"),
    (r"inch(?:es)?|in\.(?=\s)|\"", 2.54, "cm"),
]


def _to_float(s):
    s = s.strip()
    for k, v in _FRACTIONS.items():
        s = s.replace(k, v)
    if " " in s:  # "1 1/2"
        whole, frac = s.split(None, 1)
        return float(whole) + _to_float(frac)
    if "/" in s:
        a, b = s.split("/")
        return float(a) / float(b)
    return float(s)


def _nice(value, unit):
    if unit == "g" and value >= 1000:
        return f"{value / 1000:.1f}".rstrip("0").rstrip(".") + " kg"
    if unit == "ml" and value >= 1000:
        return f"{value / 1000:.1f}".rstrip("0").rstrip(".") + " l"
    if unit == "cm":
        return f"{value:.1f}".rstrip("0").rstrip(".") + " cm"
    step = 5 if value >= 20 else 1
    return f"{max(step, round(value / step) * step):g} {unit}"


def to_metric(text):
    for k, v in _FRACTIONS.items():
        text = re.sub(r"(\d)\s*" + k, lambda m, v=v: m.group(1) + v, text)
        text = text.replace(k, "0" + v)

    for unit_re, factor, metric in _UNITS:
        pattern = re.compile(_RANGE + r"[\s-]*(?:" + unit_re + r")(?![a-zA-Z])", re.I)

        def repl(m, factor=factor, metric=metric):
            a = _to_float(m.group(1)) * factor
            if m.group(2):
                b = _to_float(m.group(2)) * factor
                left = _nice(a, metric).split()[0]
                return f"{left}–{_nice(b, metric)}"
            return _nice(a, metric)

        text = pattern.sub(repl, text)

    # градусы Фаренгейта -> Цельсия
    def f_to_c(m):
        c = (float(m.group(1)) - 32) * 5 / 9
        return f"{round(c / 10) * 10:g}°C"

    text = re.sub(r"(\d{2,3})\s*(?:°\s*F|º\s*F|degrees?\s*F(?:ahrenheit)?|F\b)", f_to_c, text)
    return text


def ingredients_list(recipe):
    lines = []
    for ing in recipe.get("extendedIngredients", []):
        metric = ing.get("measures", {}).get("metric", {})
        if metric.get("amount"):
            amount = f"{fmt_amount(metric['amount'])} {metric.get('unitShort', '')}".strip()
            lines.append(f"• {amount} {ing.get('name', '')}")
        else:
            lines.append(f"• {ing.get('original', ing.get('name', ''))}")
    if not lines:  # запасной вариант
        for ing in recipe.get("nutrition", {}).get("ingredients", []):
            lines.append(f"• {fmt_amount(ing.get('amount', 0))} {ing.get('unit', '')} {ing.get('name', '')}")
    return lines


def steps_list(recipe):
    steps = []
    for block in recipe.get("analyzedInstructions", []):
        for s in block.get("steps", []):
            steps.append(s.get("step", "").strip())
    return [f"{i}. {s}" for i, s in enumerate(steps, 1) if s]


def _translate_chunk(text):
    """Один запрос к бесплатному Google Translate (без ключа)."""
    body = urllib.parse.urlencode({"q": text}).encode()
    url = ("https://translate.googleapis.com/translate_a/single"
           "?client=gtx&sl=en&tl=ru&dt=t")
    req = urllib.request.Request(url, data=body, headers={
        "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
        "User-Agent": "Mozilla/5.0",
    })
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    return "".join(part[0] for part in data[0] if part and part[0])


def translate_lines(lines):
    """Переводит список строк на русский. При любой ошибке — оставляет английский."""
    if not lines:
        return lines
    try:
        out = _translate_chunk("\n".join(lines)).split("\n")
        if len(out) == len(lines):
            return [o.strip() for o in out]
        # если переводчик склеил/разбил строки — переводим по одной
        return [_translate_chunk(line).strip() for line in lines]
    except Exception as err:  # noqa: BLE001
        print(f"Перевод не удался, отправляю на английском: {err}")
        return lines


def build_message(recipe, day_name, protein):
    e = html.escape
    kcal = round(calories(recipe))
    p = round(nutrient(recipe, "Protein"))
    f = round(nutrient(recipe, "Fat"))
    c = round(nutrient(recipe, "Carbohydrates"))
    link = recipe.get("sourceUrl") or recipe.get("spoonacularSourceUrl") or ""

    # переводим название, ингредиенты и шаги одним пакетом
    title = recipe.get("title", "Рецепт")
    ingredients = ingredients_list(recipe)
    raw_steps = steps_list(recipe)
    ingredients = [to_metric(x) for x in ingredients]
    raw_steps = [to_metric(x) for x in raw_steps]
    translated = translate_lines([title] + ingredients + raw_steps)
    title = translated[0]
    ingredients = translated[1:1 + len(ingredients)]
    raw_steps = translated[1 + len(ingredients):]

    head = [
        f"🍽 <b>{e(title)}</b>",
        f"📅 {day_name} — {protein.lower()}",
        f"⏱ {recipe.get('readyInMinutes', '?')} мин | 🍴 Порций: {recipe.get('servings', '?')}",
        f"🔥 На порцию: <b>{kcal} ккал</b> · Б {p} г · Ж {f} г · У {c} г",
        "",
        "<b>Ингредиенты:</b>",
        *[e(x) for x in ingredients],
        "",
        "<b>Приготовление:</b>",
    ]
    tail = ["", f'🔗 <a href="{e(link, quote=True)}">Полный рецепт</a>'] if link else []

    # лимит Telegram — 4096 символов; если шагов много, обрезаем
    steps = [e(x) for x in raw_steps]
    text = "\n".join(head + steps + tail)
    while len(text) > 4000 and steps:
        steps.pop()
        text = "\n".join(head + steps + ["…"] + tail)
    return text


def send_telegram(token, chat_id, text):
    payload = json.dumps({
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
    }).encode()
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as err:
        detail = err.read().decode(errors="replace")
        sys.exit(f"Telegram вернул ошибку {err.code}: {detail}")


def main():
    # убираем пробелы и переносы строк, случайно попавшие в секреты при копировании
    def secret(name):
        return "".join(os.environ.get(name, "").split())

    api_key = secret("SPOONACULAR_API_KEY")
    token = secret("TELEGRAM_BOT_TOKEN")
    chat_id = secret("TELEGRAM_CHAT_ID")
    missing = [n for n, v in [("SPOONACULAR_API_KEY", api_key),
                              ("TELEGRAM_BOT_TOKEN", token),
                              ("TELEGRAM_CHAT_ID", chat_id)] if not v]
    if missing:
        sys.exit("Не заполнены секреты: " + ", ".join(missing))

    weekday = datetime.now(ZoneInfo(TIMEZONE)).weekday()
    protein, options = MENU[weekday]
    day_name = DAY_NAMES[weekday]

    random.shuffle(options)
    recipe = None
    for ingredient in options[:3]:
        recipe = find_recipe(api_key, ingredient)
        if recipe:
            break
    if not recipe:
        sys.exit(f"Не нашёл рецепт: {protein}, ≤{MAX_CALORIES} ккал")

    send_telegram(token, chat_id, build_message(recipe, day_name, protein))
    print(f"Отправлено: {recipe.get('title')} ({round(calories(recipe))} ккал)")


if __name__ == "__main__":
    main()
