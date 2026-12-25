import os
import pandas as pd
import matplotlib.pyplot as plt

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
CHARTS_DIR = os.path.join(BASE_DIR, "analysis", "charts")
os.makedirs(CHARTS_DIR, exist_ok=True)


def run_analysis():
    df_fridge = pd.read_csv(os.path.join(DATA_DIR, "fridge_history.csv"))
    df_recipes = pd.read_csv(os.path.join(DATA_DIR, "recipes.csv"))

    no_bot = df_fridge[df_fridge["with_bot"] == False]
    with_bot = df_fridge[df_fridge["with_bot"] == True]

    waste_no_bot = no_bot[no_bot["status"] == "wasted"]["price_rub"].sum()
    waste_with_bot = with_bot[with_bot["status"] == "wasted"]["price_rub"].sum()

    delivery_no_bot = no_bot["delivery_spent_rub"].sum()
    delivery_with_bot = with_bot["delivery_spent_rub"].sum()


    groups = ["Без бота", "С ботом SmartFridge"]
    waste_vals = [waste_no_bot, waste_with_bot]
    delivery_vals = [delivery_no_bot, delivery_with_bot]

    plt.figure(figsize=(8, 5))
    plt.bar(groups, waste_vals, label="Выброшенные продукты")
    plt.bar(groups, delivery_vals, bottom=waste_vals, label="Заказы доставки еды")

    for i in range(len(groups)):
        total = round(waste_vals[i] + delivery_vals[i])
        plt.text(i, total + 1500, f"{total} руб.", ha="center")

    plt.title("Лишние расходы за 6 месяцев: испорченная еда + доставка")
    plt.ylabel("Сумма, руб.")
    plt.legend()
    plt.grid(axis="y")
    plt.savefig(os.path.join(CHARTS_DIR, "1_total_savings.png"))
    plt.show()

    avg_delivery = df_fridge[df_fridge["delivery_spent_rub"] > 0]["delivery_spent_rub"].mean()
    avg_home_meal = df_fridge["price_rub"].mean() * 0.85

    meal_types = ["Обед дома с SmartFridge", "Заказ доставки еды"]
    meal_costs = [round(avg_home_meal), round(avg_delivery)]

    plt.figure(figsize=(8, 4))
    plt.barh(meal_types, meal_costs, color=["#2ecc71", "#e74c3c"], height=0.45)
    for i in range(len(meal_types)):
        plt.text(meal_costs[i] + 15, i, f"{meal_costs[i]} руб.", va="center")

    plt.title("Средняя стоимость одного приёма пищи: доставка vs готовка дома")
    plt.xlabel("Стоимость 1 обеда, руб.")
    plt.xlim(0, max(meal_costs) * 1.18)
    plt.grid(axis="x")
    plt.tight_layout()
    plt.savefig(os.path.join(CHARTS_DIR, "2_meal_cost_comparison.png"))
    plt.show()

    df_fridge["month"] = df_fridge["purchase_date"].str[:7]
    m_no_bot = df_fridge[(df_fridge["status"] == "wasted") & (df_fridge["with_bot"] == False)].groupby("month")["price_rub"].sum()
    m_with_bot = df_fridge[(df_fridge["status"] == "wasted") & (df_fridge["with_bot"] == True)].groupby("month")["price_rub"].sum()

    plt.figure(figsize=(9, 5))
    plt.plot(m_no_bot.index, m_no_bot.values, marker="o", label="Без бота")
    plt.plot(m_with_bot.index, m_with_bot.values, marker="s", label="С ботом SmartFridge")
    plt.title("Потери на испорченных продуктах по месяцам")
    plt.xlabel("Месяц")
    plt.ylabel("Потери, руб.")
    plt.legend()
    plt.grid()
    plt.savefig(os.path.join(CHARTS_DIR, "3_monthly_trend.png"))
    plt.show()

    avg_ing = df_recipes["ingredients_count"].mean()

    plt.figure(figsize=(8, 5))
    plt.hist(df_recipes["ingredients_count"], bins=10, edgecolor="black")
    plt.axvline(avg_ing, color="red", linestyle="--", label=f"В среднем: {round(avg_ing, 1)} ингр.")
    plt.title("Сколько ингредиентов нужно для приготовления 1 блюда (данные API)")
    plt.xlabel("Количество ингредиентов в рецепте, шт.")
    plt.ylabel("Количество рецептов, шт.")
    plt.legend()
    plt.grid(axis="y")
    plt.savefig(os.path.join(CHARTS_DIR, "4_ingredients_hist.png"))
    plt.show()

    fridge_pool = [
        "chicken", "onion", "garlic", "butter", "eggs",
        "milk", "tomatoes", "potatoes", "cheese", "rice",
        "flour", "carrots", "lemon", "beef", "cream"
    ]

    products_count = []
    without_bot = []
    with_bot_list = []

    for count in range(3, len(fridge_pool) + 1):
        current = fridge_pool[:count]
        cnt_no_bot = 0
        cnt_with_bot = 0

        for row in df_recipes["ingredients"]:
            items = str(row).split(", ")
            matches = 0
            for prod in current:
                if prod in items:
                    matches += 1

            if matches >= 4:
                cnt_no_bot += 1
            if matches >= 1:
                cnt_with_bot += 1

        products_count.append(count)
        without_bot.append(cnt_no_bot)
        with_bot_list.append(cnt_with_bot)

    plt.figure(figsize=(8, 5))
    plt.scatter(products_count, without_bot, s=70, label="Без бота (совпало 4+ продуктов)")
    plt.scatter(products_count, with_bot_list, s=70, label="С ботом (поиск по 1-2 продуктам + докупка)")
    plt.title("Доступные рецепты из 87 в зависимости от наполненности холодильника")
    plt.xlabel("Количество продуктов в холодильнике, шт.")
    plt.ylabel("Доступно рецептов, шт.")
    plt.legend()
    plt.grid()
    plt.savefig(os.path.join(CHARTS_DIR, "5_recipes_growth.png"))
    plt.show()

    total_no_bot = round(waste_no_bot + delivery_no_bot)
    total_with_bot = round(waste_with_bot + delivery_with_bot)
    saved = total_no_bot - total_with_bot

    print(f"Итого лишних трат БЕЗ бота: {total_no_bot} руб.")
    print(f"Итого лишних трат С ботом: {total_with_bot} руб.")
    print(f"Общая экономия за 6 месяцев: {saved} руб.")
    print(f"Средний чек доставки: {round(avg_delivery)} руб. против {round(avg_home_meal)} руб. дома")

    users_count = [200, 500, 1000, 1500, 2000]
    sub_income = []
    total_income = []

    for u in users_count:
        subs = u * 0.10 * 149
        partner = u * 40
        sub_income.append(round(subs))
        total_income.append(round(subs + partner))

    plt.figure(figsize=(8, 5))
    plt.plot(users_count, sub_income, marker="o", label="Только Pro-подписка (10% по 149 руб.)")
    plt.plot(users_count, total_income, marker="s", label="Подписка + партнёрка с доставкой продуктов")
    for i in range(len(users_count)):
        plt.text(users_count[i], total_income[i] + 3000, f"{total_income[i]} руб.", ha="center")

    plt.title("Прогноз ежемесячной выручки проекта SmartFridge Bot")
    plt.xlabel("Количество активных пользователей, чел.")
    plt.ylabel("Выручка в месяц, руб.")
    plt.legend()
    plt.grid()
    plt.savefig(os.path.join(CHARTS_DIR, "6_project_profit.png"))
    plt.show()


if __name__ == "__main__":
    run_analysis()
