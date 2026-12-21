import requests
from deep_translator import MyMemoryTranslator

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
        response = requests.get(url, params=params, headers=headers, timeout=10)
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

#перевод с русского на англ и наоборот
def translate_ru_to_en(text: str) -> str:
    return MyMemoryTranslator(source="ru-RU", target="en-GB").translate(text)

def translate_en_to_ru(text: str) -> str:
    return MyMemoryTranslator(source="en-GB", target="ru-RU").translate(text)

def search_new_recipes_from_api(ru_ingredient: str, limit: int = 3):
    #поиск до 3 новых рецептов с фото в TheMealDB API и перевод на русский
    url = "https://themealdb.com/api/json/v1/1"

    try:
        en_ing = translate_ru_to_en(ru_ingredient.strip()).lower().strip()
        filter_resp = requests.get(f"{url}/filter.php", params={"i": en_ing}, timeout=15)
        filter_resp.raise_for_status()
        meals = filter_resp.json().get("meals") or []
        if not meals:
            return []

        results = []
        for item in meals[:limit]:
            detail_resp = requests.get(f"{url}/lookup.php", params={"i": item["idMeal"]}, timeout=15)
            detail_resp.raise_for_status()
            meal_info = detail_resp.json()["meals"][0]

            ingredients_en = []
            for i in range(1, 16):
                ing = meal_info.get(f"strIngredient{i}")
                if ing and ing.strip():
                    ingredients_en.append(ing.strip().lower())

            ru_title = translate_en_to_ru(meal_info["strMeal"])
            ru_ing_text = translate_en_to_ru(", ".join(ingredients_en)).lower()

            formatted_ings = []
            for name in ru_ing_text.split(","):
                clean_name = name.strip()
                if clean_name:
                    formatted_ings.append(f"{clean_name}:150")

            ru_steps = translate_en_to_ru(meal_info["strInstructions"][:450])

            results.append({
                "title": ru_title,
                "category": meal_info.get("strCategory", "Из интернета"),
                "ingredients": ", ".join(formatted_ings),
                "instructions": ru_steps,
                "photo_url": meal_info.get("strMealThumb", ""),
            })
        return results
    except Exception as e:
        print("Ошибка при обращении к API рецептов:", e)
        return []
