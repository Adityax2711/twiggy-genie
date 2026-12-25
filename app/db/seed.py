from __future__ import annotations

import json
import os
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.dish import Dish
from app.models.restaurant import Restaurant

DEFAULT_DATASET_DIR = (
    Path(__file__).resolve().parents[2] / "twiggy dataset" / "twiggy_genie_v1"
)


def resolve_dataset_dir(dataset_dir: Path | None = None) -> Path:
    if dataset_dir is not None:
        return dataset_dir
    env_dir = os.environ.get("DATASET_DIR")
    if env_dir:
        return Path(env_dir)
    return DEFAULT_DATASET_DIR


def seed_commerce_data(
    db: Session,
    dataset_dir: Path | None = None,
) -> dict[str, int]:
    """Idempotently upsert all restaurants and dishes from the Twiggy dataset."""
    base_dir = resolve_dataset_dir(dataset_dir)
    restaurants_path = base_dir / "restaurants.json"
    dishes_path = base_dir / "dishes.json"

    if not restaurants_path.is_file():
        raise FileNotFoundError(f"Restaurants dataset not found: {restaurants_path}")
    if not dishes_path.is_file():
        raise FileNotFoundError(f"Dishes dataset not found: {dishes_path}")

    raw_restaurants = json.loads(restaurants_path.read_text(encoding="utf-8"))
    raw_dishes = json.loads(dishes_path.read_text(encoding="utf-8"))

    cuisine_by_restaurant: dict[str, str] = {}
    restaurant_rows: list[dict] = []
    for row in raw_restaurants:
        cuisine_by_restaurant[row["id"]] = row["cuisine"]
        restaurant_rows.append(
            {
                "id": row["id"],
                "name": row["name"],
                "city": row["city"],
                "cuisine": row["cuisine"],
                "description": row["description"],
                "lat": float(row["lat"]),
                "lng": float(row["lng"]),
                "rating": float(row["rating"]),
                "open_hours": row["open_hours"],
                "is_open": bool(row["is_open"]),
                "price_band": int(row["price_band"]),
            }
        )

    if restaurant_rows:
        stmt = insert(Restaurant).values(restaurant_rows)
        stmt = stmt.on_conflict_do_update(
            index_elements=[Restaurant.id],
            set_={
                "name": stmt.excluded.name,
                "city": stmt.excluded.city,
                "cuisine": stmt.excluded.cuisine,
                "description": stmt.excluded.description,
                "lat": stmt.excluded.lat,
                "lng": stmt.excluded.lng,
                "rating": stmt.excluded.rating,
                "open_hours": stmt.excluded.open_hours,
                "is_open": stmt.excluded.is_open,
                "price_band": stmt.excluded.price_band,
            },
        )
        db.execute(stmt)

    dish_rows: list[dict] = []
    for row in raw_dishes:
        dish_rows.append(
            {
                "id": row["id"],
                "restaurant_id": row["restaurant_id"],
                "name": row["name"],
                "category": cuisine_by_restaurant.get(row["restaurant_id"]),
                "veg_type": row["veg_type"],
                "jain_friendly": bool(row["jain_friendly"]),
                "spice_level": int(row["spice_level"]),
                "allergens": [str(a).strip().lower() for a in row.get("allergens", [])],
                "price": int(row["price"]),
                "prep_minutes": int(row["prep_minutes"]),
                "rating": float(row["rating"]),
                "is_available": True,
            }
        )

    batch_size = 500
    for start in range(0, len(dish_rows), batch_size):
        batch = dish_rows[start : start + batch_size]
        stmt = insert(Dish).values(batch)
        stmt = stmt.on_conflict_do_update(
            index_elements=[Dish.id],
            set_={
                "restaurant_id": stmt.excluded.restaurant_id,
                "name": stmt.excluded.name,
                "category": stmt.excluded.category,
                "veg_type": stmt.excluded.veg_type,
                "jain_friendly": stmt.excluded.jain_friendly,
                "spice_level": stmt.excluded.spice_level,
                "allergens": stmt.excluded.allergens,
                "price": stmt.excluded.price,
                "prep_minutes": stmt.excluded.prep_minutes,
                "rating": stmt.excluded.rating,
                "is_available": stmt.excluded.is_available,
            },
        )
        db.execute(stmt)

    db.commit()

    restaurant_count = db.execute(select(func.count(Restaurant.id))).scalar_one()
    dish_count = db.execute(select(func.count(Dish.id))).scalar_one()
    return {
        "restaurants": int(restaurant_count),
        "dishes": int(dish_count),
    }


def main() -> None:
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        counts = seed_commerce_data(db)
        print(
            f"Seeded Twiggy commerce data successfully: "
            f"{counts['restaurants']} restaurants, {counts['dishes']} dishes."
        )
    finally:
        db.close()


if __name__ == "__main__":
    main()
