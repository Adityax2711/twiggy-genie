from pydantic import BaseModel, ConfigDict

from app.models.enums import VegType


class RestaurantResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int


class RestaurantListResponse(BaseModel):
    total: int
    items: list[RestaurantResponse]


class DishResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    restaurant_id: str
    name: str
    category: str | None
    veg_type: VegType
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    is_available: bool


class RestaurantMenuResponse(BaseModel):
    restaurant: RestaurantResponse
    total: int
    items: list[DishResponse]
