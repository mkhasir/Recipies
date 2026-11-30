# 🍽 Recipe bot

Каждые 8 часов присылает в Telegram случайный рецепт (≤600 ккал на порцию):

| День | Ингредиент |
|---|---|
| Пн | курица |
| Вт | говядина |
| Ср | свинина |
| Чт | рыба |
| Пт | грибы |
| Сб | тофу |
| Вс | утка |

## Настройка (один раз)

1. **Ключ Spoonacular**: зарегистрируйся на https://spoonacular.com/food-api/console и скопируй API Key (бесплатного тарифа хватает с запасом).
2. **Бот Telegram**: можно взять токен и chat_id от теннисного бота. Если нужен новый бот: напиши @BotFather → `/newbot` → скопируй токен. Потом напиши своему боту любое сообщение и открой `https://api.telegram.org/bot<ТОКЕН>/getUpdates` — там будет `"chat":{"id": ...}`.
3. **Репозиторий на GitHub**: создай новый репозиторий и загрузи туда `recipe_bot.py`, `README.md` и `recipe.yml` по пути `.github/workflows/recipe.yml` (кнопка *Add file → Create new file*, в имени файла можно сразу написать `.github/workflows/recipe.yml`).
4. **Secrets**: *Settings → Secrets and variables → Actions → New repository secret* и добавь три штуки:
   - `SPOONACULAR_API_KEY`
   - `TELEGRAM_BOT_TOKEN`
   - `TELEGRAM_CHAT_ID`
5. **Проверка**: *Actions → Recipe bot → Run workflow*. Через минуту в Telegram придёт рецепт.

## Расписание

07:13, 15:13 и 23:13 по Сиднею (летом). Зимой (без перехода на летнее время) на час раньше. GitHub иногда запускает задачи с опозданием до 10–30 минут, это нормально.
