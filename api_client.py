import random
import requests
import translators as ts


def get_product_nutrition_from_api(product_name: str):
    url = "https://openfoodfacts.org/cgi/search.pl"
    params = {
        "search_terms": product_name,
        "search_simple": 1,
        "action": "process",
        "json": 1,
        "page_size": 1,
    }
    headers = {"User-Agent": "SmartFridgeBot/1.0"}

    try:
        response = requests.get(url, params=params, headers=headers, timeout=6)
        response.raise_for_status()
        products = response.json().get("products") or []
        if not products:
            return None

        nutriments = products[0].get("nutriments", {})
        kcal = nutriments.get("energy-kcal_100g")
        if kcal is None:
            return None

        protein = nutriments.get("proteins_100g") or 0.0
        fat = nutriments.get("fat_100g") or 0.0
        carbs = nutriments.get("carbohydrates_100g") or 0.0

        return {
            "kcal_100g": round(float(kcal), 1),
            "protein_100g": round(float(protein), 1),
            "fat_100g": round(float(fat), 1),
            "carbs_100g": round(float(carbs), 1),
        }
    except (requests.RequestException, ValueError):
        return None


def translate_text(text: str, source: str, target: str) -> str:
    try:
        return ts.translate_text(text, translator="yandex", from_language=source, to_language=target)
    except Exception:
        try:
            return ts.translate_text(text, translator="bing", from_language=source, to_language=target)
        except Exception as e:
            print("Ошибка переводчика:", e)
            return text


FAMILIAR_AREAS = ["Russian", "Ukrainian", "Polish", "Italian", "French", "American", "British"]

def search_new_recipes_from_api(ru_ingredient: str, limit: int = 15, familiar_only: bool = False):
    url = "https://themealdb.com/api/json/v1/1"

    try:
        en_ing = translate_text(ru_ingredient.strip(), "ru", "en").lower().strip()
        filter_resp = requests.get(f"{url}/filter.php", params={"i": en_ing}, timeout=5)
        filter_resp.raise_for_status()
        meals = filter_resp.json().get("meals") or []
        if not meals:
            return []

        random.shuffle(meals)
        results = []

        for item in meals[:limit]:
            detail_resp = requests.get(f"{url}/lookup.php", params={"i": item["idMeal"]}, timeout=5)
            detail_resp.raise_for_status()
            meal_info = detail_resp.json()["meals"][0]

            cat = meal_info.get("strCategory", "Основное")
            area = meal_info.get("strArea", "Unknown")

            if familiar_only and (cat == "Dessert" or area not in FAMILIAR_AREAS):
                continue

            ingredients_en = []
            for i in range(1, 16):
                ing = meal_info.get(f"strIngredient{i}")
                if ing and ing.strip():
                    ingredients_en.append(ing.strip().lower())

            raw_title = meal_info["strMeal"]
            raw_ings = ", ".join(ingredients_en)
            raw_steps = meal_info["strInstructions"][:260].replace("\r", " ").replace("\n", " ")

            combined_en = f"{raw_title} || {raw_ings} || {raw_steps}"
            translated = translate_text(combined_en, "en", "ru")
            parts = translated.split("||")

            ru_title = parts[0].strip() if len(parts) > 0 else raw_title
            ru_ing_text = parts[1].strip().lower() if len(parts) > 1 else raw_ings
            ru_steps = parts[2].strip() if len(parts) > 2 else raw_steps

            formatted_ings = []
            for name in ru_ing_text.split(","):
                clean_name = name.strip()
                if clean_name:
                    formatted_ings.append(f"{clean_name}:150")

            results.append({
                "title": ru_title,
                "category": f"{cat} | {area}",
                "ingredients": ", ".join(formatted_ings),
                "instructions": ru_steps,
                "photo_url": meal_info.get("strMealThumb", ""),
            })
        return results
    except Exception as e:
        print("Ошибка API:", e)
        return []

