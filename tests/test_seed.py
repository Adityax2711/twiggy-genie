from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.seed import seed_commerce_data
from app.models.dish import Dish
from app.models.restaurant import Restaurant


def test_seed_imports_exact_counts_and_is_idempotent(db_session: Session) -> None:
    first_counts = seed_commerce_data(db_session)
    assert first_counts == {"restaurants": 120, "dishes": 3000}

    # Re-running the seed script must remain completely idempotent (no duplicates).
    second_counts = seed_commerce_data(db_session)
    assert second_counts == {"restaurants": 120, "dishes": 3000}

    restaurant_count = db_session.execute(select(func.count(Restaurant.id))).scalar_one()
    dish_count = db_session.execute(select(func.count(Dish.id))).scalar_one()
    assert restaurant_count == 120
    assert dish_count == 3000

    # Verify original dataset IDs are preserved verbatim.
    r001 = db_session.get(Restaurant, "R001")
    d0001 = db_session.get(Dish, "D0001")
    assert r001 is not None
    assert d0001 is not None
    assert d0001.restaurant_id == "R001"
