import os
import random
from datetime import datetime, timedelta
import numpy as np
import pandas as pd
import requests

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)


def fetch_recipes_from_api():
    print("1. Скачивание рецептов из TheMealDB API...")
    categories = ["Chicken", "Beef", "Pasta", "Seafood", "Vegetarian", "Breakfast"]
    recipes_data = []

    url = "https://themealdb.com/api/json/v1/1"

    for category in categories:
        try:
            response = requests.get(
                f"{url}/filter.php",
                params={"c": category},
                timeout=10,
            )
            response.raise_for_status()
            meals = response.json().get("meals") or []

            for item in meals[:15]:
                detail_resp = requests.get(
                    f"{url}/lookup.php",
                    params={"i": item["idMeal"]},
                    timeout=10,
                )
                detail_resp.raise_for_status()
                meal_info = detail_resp.json()["meals"][0]

                ingredients = []
                for i in range(1, 21):
                    ing = meal_info.get(f"strIngredient{i}")
                    if ing and ing.strip():
                        ingredients.append(ing.strip().lower())

                recipes_data.append({
                    "recipe_id": meal_info["idMeal"],
                    "title": meal_info["strMeal"],
                    "category": category,
                    "area": meal_info.get("strArea", "Unknown"),
                    "ingredients_count": len(ingredients),
                    "ingredients": ", ".join(ingredients),
                })
        except requests.RequestException as e:
            print(f"Ошибка при загрузке категории {category}: {e}")

    df_recipes = pd.DataFrame(recipes_data)
    recipes_path = os.path.join(DATA_DIR, "recipes.csv")
    df_recipes.to_csv(recipes_path, index=False, encoding="utf-8-sig")
    print(f"Сохранено {len(df_recipes)} рецептов в data/recipes.csv\n")
    return df_recipes


def generate_fridge_usage_data(n_records=1500):
    print("2. Генерация истории использования холодильника...")
    np.random.seed(42)
    random.seed(42)

    products_pool = [
        ("Молоко", "Молочные продукты", 95, 7),
        ("Творог", "Молочные продукты", 140, 5),
        ("Сыр Российский", "Молочные продукты", 260, 14),
        ("Йогурт", "Молочные продукты", 65, 10),
        ("Куриное филе", "Мясо и птица", 380, 5),
        ("Фарш домашний", "Мясо и птица", 340, 3),
        ("Помидоры", "Овощи и фрукты", 220, 6),
        ("Огурцы", "Овощи и фрукты", 180, 5),
        ("Бананы", "Овощи и фрукты", 140, 4),
        ("Яблоки", "Овощи и фрукты", 130, 14),
        ("Гречка", "Крупы и бакалея", 90, 180),
        ("Рис", "Крупы и бакалея", 110, 180),
        ("Макароны", "Крупы и бакалея", 85, 180),
        ("Яйца куриные", "Яйца", 120, 20),
        ("Хлеб", "Выпечка", 55, 4),
        ("Готовый салат", "Готовая еда", 190, 2),
    ]

    records = []
    start_date = datetime(2026, 6, 1)

    for idx in range(1, n_records + 1):
        name, category, base_price, shelf_life = random.choice(products_pool)
        # случайно относим запись к группе пользователя бота или без бота
        with_bot = random.choice([True, False])

        # имитация скидки +/- 15%
        price = round(base_price * np.random.uniform(0.85, 1.15), 2)
        weight_g = random.choice([250, 400, 500, 800, 1000])
        purchase_date = start_date + timedelta(days=random.randint(0, 180))

        # логика вероятности порчи продукта:
        # Если продукт скоропортящийся, то без бота про него забывают и
        # выкидывают в 36% случаев, а с ботом в 11%
        # и тд для каждой категории скорости порчи продукта
        if shelf_life <= 5:
            waste_prob = 0.11 if with_bot else 0.36
        elif shelf_life <= 14:
            waste_prob = 0.06 if with_bot else 0.22
        else:
            waste_prob = 0.01 if with_bot else 0.05

        is_wasted = np.random.rand() < waste_prob
        status = "wasted" if is_wasted else "used"

        if is_wasted:
            days_kept = shelf_life + random.randint(1, 3)
        else:
            days_kept = max(1, int(shelf_life * np.random.uniform(0.2, 0.9)))

        # траты на доставку еды, когда не придумал, что приготовить из остатков
        delivery_prob = 0.10 if with_bot else 0.30
        if np.random.rand() < delivery_prob:
            delivery_spent = round(np.random.uniform(450, 750), 2)
        else:
            delivery_spent = 0.0

        records.append({
            "record_id": idx,
            "with_bot": with_bot,
            "product_name": name,
            "category": category,
            "weight_g": weight_g,
            "price_rub": price,
            "shelf_life_days": shelf_life,
            "days_in_fridge": days_kept,
            "purchase_date": purchase_date.strftime("%Y-%m-%d"),
            "status": status,
            "delivery_spent_rub": delivery_spent,
        })

    df_fridge = pd.DataFrame(records)
    fridge_path = os.path.join(DATA_DIR, "fridge_history.csv")
    df_fridge.to_csv(fridge_path, index=False, encoding="utf-8-sig")
    print(f"Сохранено {len(df_fridge)} записей в data/fridge_history.csv")
    return df_fridge


if __name__ == "__main__":
    fetch_recipes_from_api()
    generate_fridge_usage_data(1500)
