import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship
from db.db_session import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    telegram_id: Mapped[int] = mapped_column(sa.BigInteger, unique=True, nullable=False)
    name: Mapped[str] = mapped_column(sa.String(100), nullable=False)

    fridge_items: Mapped[list["FridgeItem"]] = relationship(back_populates="user")
    shopping_items: Mapped[list["ShoppingItem"]] = relationship(back_populates="user")
    saved_recipes: Mapped[list["SavedRecipe"]] = relationship(back_populates="user")

    def __repr__(self):
        return f"<User(id={self.id}, name='{self.name}')>"


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(sa.String(100), unique=True, nullable=False)
    category: Mapped[str] = mapped_column(sa.String(50), default="Разное")
    price_per_kg: Mapped[float] = mapped_column(sa.Float, default=200.0)
    kcal_100g: Mapped[float] = mapped_column(sa.Float, default=150.0)
    protein_100g: Mapped[float] = mapped_column(sa.Float, default=10.0)
    fat_100g: Mapped[float] = mapped_column(sa.Float, default=5.0)
    carbs_100g: Mapped[float] = mapped_column(sa.Float, default=15.0)
    default_shelf_days: Mapped[int] = mapped_column(sa.Integer, default=7)

    def __repr__(self):
        return f"<Product(name='{self.name}', price={self.price_per_kg})>"


class FridgeItem(Base):
    __tablename__ = "fridge_items"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(sa.ForeignKey("users.id", ondelete="CASCADE"))
    product_name: Mapped[str] = mapped_column(sa.String(100), nullable=False)
    weight_grams: Mapped[int] = mapped_column(sa.Integer, default=500)
    unit: Mapped[str] = mapped_column(sa.String(10), default="г")
    price_rub: Mapped[float] = mapped_column(sa.Float, default=100.0)
    expiry_date: Mapped[str] = mapped_column(sa.String(20), nullable=False)

    user: Mapped["User"] = relationship(back_populates="fridge_items")

    def __repr__(self):
        return f"<FridgeItem('{self.product_name}', {self.weight_grams}{self.unit}, до {self.expiry_date})>"


class Recipe(Base):
    __tablename__ = "recipes"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(sa.String(150), unique=True, nullable=False)
    category: Mapped[str] = mapped_column(sa.String(50), default="Основное")
    # храним ингредиенты строкой с граммами: "курица:300, рис:200"
    ingredients: Mapped[str] = mapped_column(sa.Text, nullable=False)
    instructions: Mapped[str] = mapped_column(sa.Text, nullable=False)
    photo_url: Mapped[str] = mapped_column(sa.String(300), default="")

    def __repr__(self):
        return f"<Recipe(title='{self.title}')>"


class ShoppingItem(Base):
    __tablename__ = "shopping_list"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(sa.ForeignKey("users.id", ondelete="CASCADE"))
    product_name: Mapped[str] = mapped_column(sa.String(100), nullable=False)
    needed_grams: Mapped[int] = mapped_column(sa.Integer, default=300)
    estimated_price: Mapped[float] = mapped_column(sa.Float, default=100.0)

    user: Mapped["User"] = relationship(back_populates="shopping_items")


class SavedRecipe(Base):
    __tablename__ = "saved_recipes"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(sa.ForeignKey("users.id", ondelete="CASCADE"))
    recipe_id: Mapped[int] = mapped_column(sa.ForeignKey("recipes.id", ondelete="CASCADE"))

    user: Mapped["User"] = relationship(back_populates="saved_recipes")
    recipe: Mapped["Recipe"] = relationship()