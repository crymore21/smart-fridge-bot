import os
from datetime import datetime, timedelta
import requests
import sqlalchemy as sa
from db.db_session import Session
from db.models import User, Product, FridgeItem, Recipe, ShoppingItem, SavedRecipe
from api_client import get_product_nutrition_from_api, search_new_recipes_from_api

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
IMAGES_DIR = os.path.join(BASE_DIR, "images")
os.makedirs(IMAGES_DIR, exist_ok=True)


def get_or_create_user(telegram_id: int, user_name: str) -> int:
    with Session.begin() as session:
        user = session.scalar(sa.select(User).where(User.telegram_id == telegram_id))
        if not user:
            user = User(telegram_id=telegram_id, name=user_name)
            session.add(user)
            session.flush()
        return user.id


def get_or_create_product(product_name: str, use_api: bool = True) -> dict:
    clean_name = product_name.strip().lower()
    with Session() as session:
        for prod in session.scalars(sa.select(Product)).all():
            if prod.name == clean_name or prod.name in clean_name:
                return {
                    "price": prod.price_per_kg, "kcal": prod.kcal_100g,
                    "prot": prod.protein_100g, "fat": prod.fat_100g,
                    "carbs": prod.carbs_100g, "days": prod.default_shelf_days
                }

    api_data = get_product_nutrition_from_api(clean_name) if use_api else None
    api_data = api_data or {}
    kcal = api_data.get("kcal_100g", 150.0)
    prot = api_data.get("protein_100g", 8.0)
    fat = api_data.get("fat_100g", 5.0)
    carbs = api_data.get("carbs_100g", 15.0)

    if use_api:
        with Session.begin() as session:
            session.add(Product(name=clean_name, kcal_100g=kcal, protein_100g=prot, fat_100g=fat, carbs_100g=carbs))

    return {"price": 200.0, "kcal": kcal, "prot": prot, "fat": fat, "carbs": carbs, "days": 7}


def add_batch_to_fridge(telegram_id: int, user_text: str) -> list[str]:
    report = []
    for part in user_text.split(","):
        words = part.strip().lower().split()
        if not words:
            continue

        name_words = []
        weight, unit = 500, "г"
        custom_price, custom_days = None, None

        i = 0
        while i < len(words):
            token = words[i].replace(",", ".")
            next_word = words[i + 1] if i + 1 < len(words) else ""

            if token.replace(".", "").isdigit() and next_word in ["г", "гр", "кг", "мл", "л", "шт", "р", "руб", "д", "дн", "дней"]:
                token = token + next_word
                i += 1

            if token.endswith("кг") and token[:-2].replace(".", "").isdigit():
                weight = int(float(token[:-2]) * 1000)
            elif token.endswith("г") and token[:-1].isdigit():
                weight = int(token[:-1])
            elif token.endswith("мл") and token[:-2].isdigit():
                weight, unit = int(token[:-2]), "мл"
            elif token.endswith("л") and token[:-1].replace(".", "").isdigit():
                weight, unit = int(float(token[:-1]) * 1000), "мл"
            elif token.endswith("шт") and token[:-2].isdigit():
                weight, unit = int(token[:-2]) * 60, "шт"
            elif (token.endswith("р") or token.endswith("руб")) and token.rstrip("руб").replace(".", "").isdigit():
                custom_price = float(token.rstrip("руб"))
            elif (token.endswith("д") or token.endswith("дн")) and token.rstrip("дн").isdigit():
                custom_days = int(token.rstrip("дн"))
            else:
                name_words.append(words[i])
            i += 1

        if not name_words:
            continue

        name = " ".join(name_words)
        info = get_or_create_product(name, use_api=True)
        days = custom_days if custom_days is not None else info["days"]
        price = round(custom_price, 1) if custom_price is not None else round((info["price"] / 1000) * weight, 1)
        expiry_str = (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d")

        with Session.begin() as session:
            user = session.scalar(sa.select(User).where(User.telegram_id == telegram_id))
            if user:
                if custom_price is not None:
                    prod = session.scalar(sa.select(Product).where(Product.name == name))
                    if prod:
                        prod.price_per_kg = round((price / max(weight, 1)) * 1000, 1)
                session.add(FridgeItem(user_id=user.id, product_name=name, weight_grams=weight, unit=unit, price_rub=price, expiry_date=expiry_str))

        display_amount = weight // 60 if unit == "шт" else weight
        price_text = f"{price} ₽" if custom_price is not None else f"~{price} ₽"
        report.append(f"• <b>{name.capitalize()}</b>: {display_amount} {unit} ({price_text}, срок {days} дн.)")

    return report

def get_user_fridge(telegram_id: int) -> list[dict]:
    today = datetime.now().date()
    result = []
    with Session() as session:
        user = session.scalar(sa.select(User).where(User.telegram_id == telegram_id))
        if not user:
            return result

        items = session.scalars(sa.select(FridgeItem).where(FridgeItem.user_id == user.id).order_by(FridgeItem.expiry_date)).all()
        for item in items:
            days_left = (datetime.strptime(item.expiry_date, "%Y-%m-%d").date() - today).days
            status = "🔴 Просрочен" if days_left < 0 else (f"🟡 Истекает ({days_left} дн.)" if days_left <= 2 else f"🟢 Свежий ({days_left} дн.)")
            display_w = item.weight_grams // 60 if item.unit == "шт" else item.weight_grams
            result.append({
                "id": item.id, "name": item.product_name, "weight": display_w, "raw_grams": item.weight_grams,
                "unit": item.unit, "price": item.price_rub, "expiry_date": item.expiry_date,
                "days_left": days_left, "status": status
            })
    return result


def delete_fridge_item(item_id: int):
    with Session.begin() as session:
        item = session.get(FridgeItem, item_id)
        if item:
            session.delete(item)


def parse_ingredients(ingredients_text: str) -> list[tuple[str, int]]:
    result = []
    for part in ingredients_text.split(","):
        clean = part.strip().lower()
        if ":" in clean:
            name, grams = clean.split(":", 1)
            result.append((name.strip(), int(grams) if grams.isdigit() else 150))
        elif clean:
            result.append((clean, 150))
    return result


def build_recipe_card(recipe: Recipe, fridge: list[dict]) -> dict:
    parsed = parse_ingredients(recipe.ingredients)
    have_list, missing_list = [], []
    urgent_count = 0
    cost, kcal, prot, fat, carbs = 0.0, 0.0, 0.0, 0.0, 0.0

    for ing_name, need_g in parsed:
        info = get_or_create_product(ing_name, use_api=False)
        factor = need_g / 100.0
        cost += (info["price"] / 1000.0) * need_g
        kcal += info["kcal"] * factor
        prot += info["prot"] * factor
        fat += info["fat"] * factor
        carbs += info["carbs"] * factor

        have_g = 0
        is_urgent = False
        for item in fridge:
            if ing_name in item["name"] or item["name"] in ing_name:
                have_g += item["raw_grams"]
                if item["days_left"] <= 2:
                    is_urgent = True

        if have_g >= need_g:
            have_list.append(ing_name)
            if is_urgent:
                urgent_count += 1
        else:
            missing_list.append((ing_name, need_g - have_g))

    return {
        "id": recipe.id, "title": recipe.title, "instructions": recipe.instructions, "photo_url": recipe.photo_url,
        "have_count": len(have_list), "total_count": len(parsed), "have_text": ", ".join(have_list),
        "missing": missing_list, "urgent_used": urgent_count,
        "cost_rub": round(cost, 1), "kcal": round(kcal), "protein": round(prot, 1), "fat": round(fat, 1), "carbs": round(carbs, 1)
    }

FAMILIAR_AREAS = ["Russian", "Ukrainian", "Polish", "Italian", "French", "American", "British"]

def match_recipes_for_user(telegram_id: int, familiar_only: bool = False) -> list[dict]:
    fridge = get_user_fridge(telegram_id)
    cards = []
    with Session() as session:
        for rec in session.scalars(sa.select(Recipe)).all():
            if familiar_only and "|" in rec.category:
                cat_part, area_part = [x.strip() for x in rec.category.split("|", 1)]
                if cat_part == "Dessert" or area_part not in FAMILIAR_AREAS:
                    continue
            cards.append(build_recipe_card(rec, fridge))
    cards.sort(key=lambda c: (c["urgent_used"], c["have_count"]), reverse=True)
    return cards


def cook_recipe_and_deduct(telegram_id: int, recipe_id: int) -> list[str]:
    report = []
    with Session.begin() as session:
        user = session.scalar(sa.select(User).where(User.telegram_id == telegram_id))
        recipe = session.get(Recipe, recipe_id)
        if not user or not recipe:
            return report

        for ing_name, need_g in parse_ingredients(recipe.ingredients):
            left_to_deduct = need_g
            fridge_rows = session.scalars(sa.select(FridgeItem).where(FridgeItem.user_id == user.id).order_by(FridgeItem.expiry_date)).all()
            for row in fridge_rows:
                if left_to_deduct <= 0:
                    break
                if ing_name in row.product_name or row.product_name in ing_name:
                    if row.weight_grams <= left_to_deduct:
                        disp_used = row.weight_grams // 60 if row.unit == "шт" else row.weight_grams
                        left_to_deduct -= row.weight_grams
                        report.append(f"• {row.product_name}: -{disp_used} {row.unit} (закончился)")
                        session.delete(row)
                    else:
                        new_w = row.weight_grams - left_to_deduct
                        disp_used = max(1, left_to_deduct // 60) if row.unit == "шт" else left_to_deduct
                        disp_left = new_w // 60 if row.unit == "шт" else new_w
                        row.price_rub = round(row.price_rub * (new_w / row.weight_grams), 1)
                        row.weight_grams = new_w
                        report.append(f"• {row.product_name}: -{disp_used} {row.unit} (осталось {disp_left} {row.unit})")
                        left_to_deduct = 0

        saved = session.scalar(sa.select(SavedRecipe).where(SavedRecipe.user_id == user.id, SavedRecipe.recipe_id == recipe_id))
        if saved:
            session.delete(saved)
    return report

def fetch_and_save_api_recipes(telegram_id: int, familiar_only: bool = False) -> list[dict]:
    fridge = get_user_fridge(telegram_id)
    search_words = []
    for item in fridge:
        if item["name"] not in search_words:
            search_words.append(item["name"])
    for extra in ["курица", "яйца", "молоко", "сыр", "морковь"]:
        if extra not in search_words:
            search_words.append(extra)

    cards = []
    with Session.begin() as session:
        for word in search_words:
            if len(cards) >= 5:
                break
            api_recipes = search_new_recipes_from_api(word, limit=15, familiar_only=familiar_only)
            for idx, data in enumerate(api_recipes):
                if len(cards) >= 5:
                    break
                rec = session.scalar(sa.select(Recipe).where(Recipe.title == data["title"]))
                if not rec:
                    saved_photo_path = ""
                    if data["photo_url"]:
                        try:
                            img_bytes = requests.get(data["photo_url"], timeout=6).content
                            file_name = f"api_{int(datetime.now().timestamp())}_{len(cards)}_{idx}.jpg"
                            full_path = os.path.join(IMAGES_DIR, file_name)
                            with open(full_path, "wb") as img_file:
                                img_file.write(img_bytes)
                            saved_photo_path = os.path.join("images", file_name)
                        except Exception:
                            saved_photo_path = ""

                    rec = Recipe(
                        title=data["title"],
                        category=data["category"],
                        ingredients=data["ingredients"],
                        instructions=data["instructions"],
                        photo_url=saved_photo_path,
                    )
                    session.add(rec)
                    session.flush()
                    cards.append(build_recipe_card(rec, fridge))
    return cards

def save_recipe_and_shopping(telegram_id: int, recipe_id: int):
    fridge = get_user_fridge(telegram_id)
    with Session.begin() as session:
        user = session.scalar(sa.select(User).where(User.telegram_id == telegram_id))
        rec = session.get(Recipe, recipe_id)
        if not user or not rec:
            return
        if not session.scalar(sa.select(SavedRecipe).where(SavedRecipe.user_id == user.id, SavedRecipe.recipe_id == recipe_id)):
            session.add(SavedRecipe(user_id=user.id, recipe_id=recipe_id))
        card = build_recipe_card(rec, fridge)
        for ing_name, miss_g in card["missing"]:
            info = get_or_create_product(ing_name, use_api=False)
            add_price = round((info["price"] / 1000) * miss_g, 1)
            existing = session.scalar(sa.select(ShoppingItem).where(ShoppingItem.user_id == user.id, ShoppingItem.product_name == ing_name))
            if existing:
                existing.needed_grams += miss_g
                existing.estimated_price = round(existing.estimated_price + add_price, 1)
            else:
                session.add(ShoppingItem(user_id=user.id, product_name=ing_name, needed_grams=miss_g, estimated_price=add_price))


def get_shopping_and_plans(telegram_id: int) -> dict:
    fridge = get_user_fridge(telegram_id)
    with Session() as session:
        user = session.scalar(sa.select(User).where(User.telegram_id == telegram_id))
        if not user:
            return {"items": [], "total": 0.0, "recipes": []}
        shop_rows = session.scalars(sa.select(ShoppingItem).where(ShoppingItem.user_id == user.id)).all()
        items = [{"name": r.product_name, "grams": r.needed_grams, "price": r.estimated_price} for r in shop_rows]
        saved_rows = session.scalars(sa.select(SavedRecipe).where(SavedRecipe.user_id == user.id)).all()
        recipes = [build_recipe_card(s.recipe, fridge) for s in saved_rows if s.recipe]
    return {"items": items, "total": round(sum(x["price"] for x in items), 1), "recipes": recipes}


def clear_shopping_list(telegram_id: int):
    with Session.begin() as session:
        user = session.scalar(sa.select(User).where(User.telegram_id == telegram_id))
        if user:
            for row in session.scalars(sa.select(ShoppingItem).where(ShoppingItem.user_id == user.id)).all():
                session.delete(row)


def get_all_expiring_alerts() -> list[tuple[int, str]]:
    today = datetime.now().date()
    alerts = []
    with Session() as session:
        for user in session.scalars(sa.select(User)).all():
            urgent_lines = []
            for item in session.scalars(sa.select(FridgeItem).where(FridgeItem.user_id == user.id)).all():
                days_left = (datetime.strptime(item.expiry_date, "%Y-%m-%d").date() - today).days
                disp_w = item.weight_grams // 60 if item.unit == "шт" else item.weight_grams
                if days_left < 0:
                    urgent_lines.append(f"🔴 <b>{item.product_name.capitalize()}</b> ({disp_w} {item.unit}) — уже просрочен!")
                elif days_left <= 1:
                    urgent_lines.append(f"🟡 <b>{item.product_name.capitalize()}</b> ({disp_w} {item.unit}) — истекает завтра!")
            if urgent_lines:
                alerts.append((user.telegram_id, "⏰ <b>Напоминание от SmartFridge!</b>\nПора использовать:\n\n" + "\n".join(urgent_lines)))
    return alerts
