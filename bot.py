import os
import time
import threading
import requests
import telebot
from telebot import types
from PERSONAL_DATA import BOT_TOKEN
from db.seed_db import fill_initial_data
from services import (
    get_or_create_user,
    add_batch_to_fridge,
    get_user_fridge,
    delete_fridge_item,
    match_recipes_for_user,
    cook_recipe_and_deduct,
    fetch_and_save_api_recipes,
    save_recipe_and_shopping,
    get_shopping_and_plans,
    clear_shopping_list,
    get_all_expiring_alerts,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
bot = telebot.TeleBot(BOT_TOKEN)
user_familiar_mode = {}

def main_menu():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.row("🧊 Мой холодильник", "➕ Добавить продукт")
    markup.row("🍳 Что приготовить", "🛒 Покупки и планы")
    return markup

def send_recipe_card(chat_id: int, rec: dict):
    urgent_line = f"🔥 Спасает скоропортящихся: {rec['urgent_used']}\n" if rec["urgent_used"] > 0 else ""
    have_line = rec["have_text"] if rec["have_text"] else "пока ничего"

    if rec["missing"]:
        missing_parts = [name for name, grams in rec["missing"]]
        missing_line = ", ".join(missing_parts)
    else:
        missing_line = "Всё есть дома! 🎉"

    caption = (
        f"🍽 <b>{rec['title']}</b>\n"
        f"{urgent_line}"
        f"✅ В наличии: {rec['have_count']} из {rec['total_count']} ({have_line})\n"
        f"🛒 Не хватает: <i>{missing_line}</i>\n"
        f"💵 Цена блюда: ~<b>{rec['cost_rub']} ₽</b> | {rec['kcal']} ккал "
        f"(Б: {rec['protein']}, Ж: {rec['fat']}, У: {rec['carbs']})\n\n"
        f"👨‍🍳 <b>Рецепт:</b>\n{rec['instructions']}"
    )

    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("✅ Приготовил (списать)", callback_data=f"cook_{rec['id']}"))
    if rec["missing"]:
        markup.add(types.InlineKeyboardButton("🛒 Докупить + в планы", callback_data=f"plan_{rec['id']}"))

    if rec["photo_url"]:
        try:
            if rec["photo_url"].startswith("http"):
                img_bytes = requests.get(rec["photo_url"], timeout=8).content
                bot.send_photo(chat_id, photo=img_bytes, caption=caption, parse_mode="HTML", reply_markup=markup)
                return
            full_photo_path = os.path.join(BASE_DIR, rec["photo_url"])
            if os.path.exists(full_photo_path):
                with open(full_photo_path, "rb") as photo_file:
                    bot.send_photo(chat_id, photo=photo_file, caption=caption, parse_mode="HTML", reply_markup=markup)
                    return
        except Exception:
            pass
    bot.send_message(chat_id, caption, parse_mode="HTML", reply_markup=markup)

@bot.message_handler(commands=["start"])
def handle_start(message):
    user_name = message.from_user.first_name or "Студент"
    get_or_create_user(message.from_user.id, user_name)
    text = (
        f"Привет, <b>{user_name}</b>! 👋\n"
        f"Я <b>SmartFridge Bot</b> — слежу за сроками годности, присылаю уведомления, "
        f"подбираю рецепты из твоего холодильника и формирую список покупок.\n\n"
        f"Выбери действие в меню 👇"
    )
    bot.send_message(message.chat.id, text, parse_mode="HTML", reply_markup=main_menu())

@bot.message_handler(func=lambda m: m.text == "🧊 Мой холодильник")
def handle_fridge(message):
    get_or_create_user(message.from_user.id, message.from_user.first_name or "Студент")
    items = get_user_fridge(message.from_user.id)

    if not items:
        bot.send_message(message.chat.id, "Холодильник пуст 🕸 Нажми «➕ Добавить продукт».", reply_markup=main_menu())
        return

    lines = ["🧊 <b>Твой холодильник:</b>\n"]
    markup = types.InlineKeyboardMarkup()
    for item in items:
        lines.append(
            f"• <b>{item['name'].capitalize()}</b> — {item['weight']} {item['unit']} ({item['price']} ₽)\n"
            f"  {item['status']} (до {item['expiry_date']})"
        )
        markup.add(types.InlineKeyboardButton(
            text=f"❌ Убрать: {item['name']} ({item['weight']} {item['unit']})",
            callback_data=f"del_{item['id']}",
        ))
    bot.send_message(message.chat.id, "\n".join(lines), parse_mode="HTML", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("del_"))
def handle_delete_item(call):
    item_id = int(call.data.split("_")[1])
    delete_fridge_item(item_id)
    bot.answer_callback_query(call.id, "Продукт удалён")
    bot.edit_message_text("✅ Продукт убран из холодильника.", call.message.chat.id, call.message.message_id)

@bot.message_handler(func=lambda m: m.text == "➕ Добавить продукт")
def handle_add_prompt(message):
    get_or_create_user(message.from_user.id, message.from_user.first_name or "Студент")
    text = (
        "Напиши покупки через запятую (можно указать вес/объём <code>г, кг, мл, л, шт</code>, цену <code>р</code> и срок <code>д</code>):\n\n"
        "<b>Пример:</b> <code>молоко 1л 95р, творог 200г 1д, яйца 10 шт 120р</code>"
    )
    msg = bot.send_message(message.chat.id, text, parse_mode="HTML")
    bot.register_next_step_handler(msg, handle_add_finish)

def handle_add_finish(message):
    if not message.text or message.text.startswith("/"):
        return
    added = add_batch_to_fridge(message.from_user.id, message.text)
    if not added:
        bot.send_message(message.chat.id, "Не распознал продукты. Пример: <i>курица 500г, молоко 1л</i>", parse_mode="HTML", reply_markup=main_menu())
        return
    bot.send_message(message.chat.id, "✅ <b>Добавлено в холодильник:</b>\n\n" + "\n".join(added), parse_mode="HTML", reply_markup=main_menu())

def get_recipes_nav_markup(telegram_id: int, offset: int, total_count: int):
    is_familiar = user_familiar_mode.get(telegram_id, False)
    filter_text = "🍽 Кухня: Только привычная (ВКЛ)" if is_familiar else "🌍 Кухня: Все страны (ВЫКЛ)"

    nav = types.InlineKeyboardMarkup()
    if offset < total_count:
        nav.add(types.InlineKeyboardButton(
            text=f"➡️ Показать ещё 5 блюд ({offset} из {total_count})",
            callback_data=f"more_{offset}",
        ))
    nav.add(types.InlineKeyboardButton(filter_text, callback_data="toggle_kitchen"))
    nav.add(types.InlineKeyboardButton("🌐 Найти ещё 5 рецептов в API", callback_data="api_recipes"))
    return nav

def send_recipes_page(chat_id: int, telegram_id: int, offset: int = 0):
    is_familiar = user_familiar_mode.get(telegram_id, False)
    all_recipes = match_recipes_for_user(telegram_id, familiar_only=is_familiar)
    page = all_recipes[offset : offset + 5]

    if not page:
        nav = get_recipes_nav_markup(telegram_id, offset, len(all_recipes))
        bot.send_message(chat_id, "По выбранному фильтру рецепты в базе закончились! Нажми кнопку ниже 👇", reply_markup=nav)
        return

    for rec in page:
        send_recipe_card(chat_id, rec)

    nav = get_recipes_nav_markup(telegram_id, offset + len(page), len(all_recipes))
    bot.send_message(chat_id, "Управление выдачей рецептов:", reply_markup=nav)

@bot.message_handler(func=lambda m: m.text == "🍳 Что приготовить")
def handle_cook_menu(message):
    get_or_create_user(message.from_user.id, message.from_user.first_name or "Студент")
    bot.send_message(message.chat.id, "🍳 <b>Подбираю 5 лучших блюд под твой холодильник:</b>", parse_mode="HTML")
    send_recipes_page(message.chat.id, message.from_user.id, offset=0)

@bot.callback_query_handler(func=lambda call: call.data.startswith("more_"))
def handle_more_page(call):
    new_offset = int(call.data.split("_")[1])
    bot.answer_callback_query(call.id)
    send_recipes_page(call.message.chat.id, call.from_user.id, offset=new_offset)

@bot.callback_query_handler(func=lambda call: call.data == "toggle_kitchen")
def handle_toggle_kitchen(call):
    uid = call.from_user.id
    user_familiar_mode[uid] = not user_familiar_mode.get(uid, False)
    state_text = "Только привычная кухня (без десертов и экзотики)" if user_familiar_mode[uid] else "Все кухни мира"
    bot.answer_callback_query(call.id, f"Режим: {state_text}")
    bot.send_message(call.message.chat.id, f"🔄 Фильтр обновлён: <b>{state_text}</b>", parse_mode="HTML")
    send_recipes_page(call.message.chat.id, uid, offset=0)

@bot.callback_query_handler(func=lambda call: call.data == "api_recipes")
def handle_api_load(call):
    uid = call.from_user.id
    is_familiar = user_familiar_mode.get(uid, False)
    bot.answer_callback_query(call.id, "Ищу в API...")
    wait_msg = bot.send_message(call.message.chat.id, "⏳ Подбираю 5 новых блюд...")
    new_cards = fetch_and_save_api_recipes(uid, familiar_only=is_familiar)

    try:
        bot.delete_message(call.message.chat.id, wait_msg.message_id)
    except Exception:
        pass

    if not new_cards:
        bot.send_message(call.message.chat.id, "Новых рецептов по выбранным настройкам больше не нашлось.", reply_markup=main_menu())
        return

    for rec in new_cards:
        send_recipe_card(call.message.chat.id, rec)

    nav = get_recipes_nav_markup(uid, 5, 5)
    bot.send_message(
        call.message.chat.id,
        f"✅ Загружено и сохранено в базу: <b>{len(new_cards)}</b> новых блюда.",
        parse_mode="HTML",
        reply_markup=nav,
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith("cook_"))
def handle_cooked(call):
    recipe_id = int(call.data.split("_")[1])
    deducted = cook_recipe_and_deduct(call.from_user.id, recipe_id)
    bot.answer_callback_query(call.id, "Продукты списаны!")
    text = "✅ <b>Блюдо приготовлено! Списано:</b>\n" + "\n".join(deducted) if deducted else "✅ <b>Отмечено как приготовленное!</b>"
    bot.send_message(call.message.chat.id, text, parse_mode="HTML", reply_markup=main_menu())

@bot.callback_query_handler(func=lambda call: call.data.startswith("plan_"))
def handle_add_plan(call):
    recipe_id = int(call.data.split("_")[1])
    save_recipe_and_shopping(call.from_user.id, recipe_id)
    bot.answer_callback_query(call.id, "Добавлено в покупки и планы!")
    bot.send_message(call.message.chat.id, "📌 Недостающее добавлено в <b>список покупок</b>, а рецепт сохранён в <b>«🛒 Покупки и планы»</b>!", parse_mode="HTML")

@bot.message_handler(func=lambda m: m.text == "🛒 Покупки и планы")
def handle_shopping_menu(message):
    get_or_create_user(message.from_user.id, message.from_user.first_name or "Студент")
    data = get_shopping_and_plans(message.from_user.id)
    lines = []
    markup = types.InlineKeyboardMarkup()

    if data["items"]:
        lines.append("🛒 <b>Список покупок:</b>")
        for idx, item in enumerate(data["items"], start=1):
            lines.append(f"{idx}. {item['name'].capitalize()} ({item['grams']} г) — ~{item['price']} ₽")
        lines.append(f"💳 <b>Итого примерно: ~{data['total']} ₽</b>\n")
        markup.add(types.InlineKeyboardButton("🧹 Очистить список покупок", callback_data="clear_shop"))
    else:
        lines.append("🛒 <b>Список покупок пуст.</b>\n")

    if data["recipes"]:
        lines.append("📌 <b>Буду готовить (закреплённые блюда):</b>")
        for rec in data["recipes"]:
            status = "✅ Всё есть!" if not rec["missing"] else f"не хватает {len(rec['missing'])} ингр."
            lines.append(f"• <b>{rec['title']}</b> ({status})")
            markup.add(types.InlineKeyboardButton(f"🍳 Открыть: {rec['title'][:28]}", callback_data=f"open_{rec['id']}"))
    else:
        lines.append("📌 <b>Закреплённых рецептов пока нет.</b>")

    bot.send_message(message.chat.id, "\n".join(lines), parse_mode="HTML", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("open_"))
def handle_open_plan(call):
    recipe_id = int(call.data.split("_")[1])
    for rec in match_recipes_for_user(call.from_user.id):
        if rec["id"] == recipe_id:
            bot.answer_callback_query(call.id)
            send_recipe_card(call.message.chat.id, rec)
            return

@bot.callback_query_handler(func=lambda call: call.data == "clear_shop")
def handle_clear_shopping(call):
    clear_shopping_list(call.from_user.id)
    bot.answer_callback_query(call.id, "Очищено!")
    bot.send_message(call.message.chat.id, "✅ Список покупок очищен", reply_markup=main_menu())

def send_expiry_notifications():
    for chat_id, alert_text in get_all_expiring_alerts():
        try:
            bot.send_message(chat_id, alert_text, parse_mode="HTML", reply_markup=main_menu())
        except Exception:
            pass

def notification_loop():
    while True:
        time.sleep(86400)
        send_expiry_notifications()

@bot.message_handler(commands=["notify"])
def handle_manual_notify(message):
    send_expiry_notifications()

if __name__ == "__main__":
    fill_initial_data()
    threading.Thread(target=notification_loop, daemon=True).start()
    print("SmartFridge Bot запущен")
    bot.infinity_polling()
