"""Restaurant discovery, admin restaurant CRUD, owner menu CRUD, and reviews endpoints."""

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.api.dependencies import require_roles
from app.db.session import get_db
from app.models import MenuItem, Order, OrderItem, Restaurant, Review, User, UserRole
from app.schemas import (
    MenuItemCreateRequest,
    MenuItemResponse,
    MenuItemUpdateRequest,
    PaginatedResponse,
    RestaurantCreateRequest,
    RestaurantResponse,
    RestaurantUpdateRequest,
    ReviewResponse,
)
from app.services.serializers import (
    serialize_menu_item,
    serialize_restaurant,
    serialize_review,
)
from app.utils.pagination import paginate_sequence

logger = logging.getLogger("campusbite.restaurants")

router = APIRouter(tags=["Restaurants & Menus"])


def _verify_restaurant_access(current_user: User, restaurant_id: uuid.UUID) -> None:
    if current_user.role == UserRole.ADMIN:
        return
    if current_user.role == UserRole.RESTAURANT_OWNER and current_user.restaurant_id == restaurant_id:
        return
    logger.warning(
        "Restaurant ownership check failed user=%s role=%s target_restaurant=%s",
        current_user.id,
        current_user.role.value,
        restaurant_id,
    )
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You do not have permission to manage this restaurant.",
    )


@router.get("/restaurants", response_model=PaginatedResponse[RestaurantResponse])
def list_restaurants(
    search: str | None = Query(default=None),
    cuisine: str | None = Query(default=None),
    only_open: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """Browse campus restaurants with search, cuisine, open filters, and pagination."""
    stmt = select(Restaurant).order_by(Restaurant.name.asc())
    if only_open:
        stmt = stmt.where(Restaurant.is_open.is_(True))
    restaurants = db.scalars(stmt).all()

    results = []
    search_needle = search.strip().lower() if search and search.strip() else None
    cuisine_needle = cuisine.strip().lower() if cuisine and cuisine.strip() else None

    for rest in restaurants:
        if cuisine_needle and cuisine_needle not in rest.cuisine.lower():
            continue
        if search_needle:
            haystack = f"{rest.name} {rest.cuisine} {rest.description or ''}".lower()
            if search_needle not in haystack:
                continue
        results.append(serialize_restaurant(db, rest))
    return PaginatedResponse(**paginate_sequence(results, page=page, limit=limit))


@router.post("/restaurants", response_model=RestaurantResponse, status_code=status.HTTP_201_CREATED)
@router.post("/restaurant", response_model=RestaurantResponse, status_code=status.HTTP_201_CREATED)
def create_restaurant(
    payload: RestaurantCreateRequest,
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    """Create a new restaurant (Admin only)."""
    owner = None
    if payload.owner_id is not None:
        owner = db.get(User, payload.owner_id)
        if owner is None or owner.role != UserRole.RESTAURANT_OWNER:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="owner_id must reference a valid restaurant_owner user.",
            )

    restaurant = Restaurant(
        owner_id=payload.owner_id,
        name=payload.name.strip(),
        description=payload.description,
        cuisine=payload.cuisine.strip(),
        address=payload.address.strip(),
        contact_phone=payload.contact_phone,
        contact_email=payload.contact_email,
        image_url=payload.image_url,
        is_open=payload.is_open,
        prep_time_minutes=payload.prep_time_minutes,
    )
    db.add(restaurant)
    db.flush()
    if owner is not None and owner.restaurant_id is None:
        owner.restaurant_id = restaurant.id
        db.add(owner)

    db.commit()
    db.refresh(restaurant)
    logger.info("Restaurant created id=%s by admin=%s", restaurant.id, current_user.id)
    return serialize_restaurant(db, restaurant)


@router.get("/restaurants/{restaurant_id}", response_model=RestaurantResponse)
@router.get("/restaurant/{restaurant_id}", response_model=RestaurantResponse)
def get_restaurant(restaurant_id: uuid.UUID, db: Session = Depends(get_db)):
    """Fetch restaurant details by ID."""
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Restaurant not found.")
    return serialize_restaurant(db, restaurant)


@router.patch("/restaurants/{restaurant_id}", response_model=RestaurantResponse)
@router.patch("/restaurant/{restaurant_id}", response_model=RestaurantResponse)
def update_restaurant(
    restaurant_id: uuid.UUID,
    payload: RestaurantUpdateRequest,
    current_user: User = Depends(require_roles(UserRole.RESTAURANT_OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    """Update restaurant profile or open/closed status (Owner of restaurant or Admin)."""
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Restaurant not found.")

    _verify_restaurant_access(current_user, restaurant_id)

    non_nullable = {"name", "cuisine", "address", "is_open", "prep_time_minutes"}
    updatable = (
        "name",
        "description",
        "cuisine",
        "address",
        "owner_id",
        "contact_phone",
        "contact_email",
        "image_url",
        "is_open",
        "prep_time_minutes",
    )
    for field in updatable:
        if field in payload.model_fields_set:
            value = getattr(payload, field)
            if value is None and field in non_nullable:
                continue
            if field == "owner_id" and value is not None:
                owner = db.get(User, value)
                if owner is None or owner.role != UserRole.RESTAURANT_OWNER:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="owner_id must reference a valid restaurant_owner user.",
                    )
            if isinstance(value, str) and field in {"name", "cuisine", "address"}:
                value = value.strip()
            setattr(restaurant, field, value)

    db.add(restaurant)
    db.commit()
    db.refresh(restaurant)
    return serialize_restaurant(db, restaurant)


@router.delete("/restaurants/{restaurant_id}", status_code=status.HTTP_204_NO_CONTENT)
@router.delete("/restaurant/{restaurant_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_restaurant(
    restaurant_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    """Delete a restaurant (Admin only)."""
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Restaurant not found.")
    db.delete(restaurant)
    db.commit()
    logger.info("Restaurant deleted id=%s by admin=%s", restaurant_id, current_user.id)
    return None


@router.get("/restaurants/{restaurant_id}/menu", response_model=PaginatedResponse[MenuItemResponse])
@router.get("/restaurant/{restaurant_id}/menu", response_model=PaginatedResponse[MenuItemResponse])
def get_restaurant_menu(
    restaurant_id: uuid.UUID,
    category: str | None = Query(default=None),
    is_veg: bool | None = Query(default=None),
    only_available: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """List menu items for a restaurant with pagination."""
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Restaurant not found.")

    stmt = (
        select(MenuItem)
        .where(MenuItem.restaurant_id == restaurant_id)
        .order_by(MenuItem.category.asc(), MenuItem.name.asc())
    )
    if is_veg is not None:
        stmt = stmt.where(MenuItem.is_veg.is_(is_veg))
    if only_available:
        stmt = stmt.where(MenuItem.is_available.is_(True))

    items = db.scalars(stmt).all()
    if category and category.strip():
        cat_needle = category.strip().lower()
        items = [i for i in items if i.category.lower() == cat_needle]

    serialized = [serialize_menu_item(item) for item in items]
    return PaginatedResponse(**paginate_sequence(serialized, page=page, limit=limit))


@router.post(
    "/restaurants/{restaurant_id}/menu",
    response_model=MenuItemResponse,
    status_code=status.HTTP_201_CREATED,
)
@router.post(
    "/restaurants/{restaurant_id}/menu/items",
    response_model=MenuItemResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_menu_item(
    restaurant_id: uuid.UUID,
    payload: MenuItemCreateRequest,
    current_user: User = Depends(require_roles(UserRole.RESTAURANT_OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    """Create a new menu item (Owner of restaurant or Admin)."""
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Restaurant not found.")

    _verify_restaurant_access(current_user, restaurant_id)

    item = MenuItem(
        restaurant_id=restaurant_id,
        name=payload.name.strip(),
        description=payload.description,
        category=payload.category.strip(),
        price=payload.price,
        image_url=payload.image_url,
        is_veg=payload.is_veg,
        is_available=payload.is_available,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    logger.info("Menu item created id=%s restaurant=%s by user=%s", item.id, restaurant_id, current_user.id)
    return serialize_menu_item(item)


@router.get("/menu/items/{item_id}", response_model=MenuItemResponse)
@router.get("/menu/{item_id}", response_model=MenuItemResponse)
def get_menu_item(item_id: uuid.UUID, db: Session = Depends(get_db)):
    """Fetch a single menu item by ID."""
    item = db.get(MenuItem, item_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Menu item not found.")
    return serialize_menu_item(item)


@router.patch("/menu/{item_id}", response_model=MenuItemResponse)
@router.patch("/menu/items/{item_id}", response_model=MenuItemResponse)
@router.put("/menu/items/{item_id}", response_model=MenuItemResponse)
def update_menu_item(
    item_id: uuid.UUID,
    payload: MenuItemUpdateRequest,
    current_user: User = Depends(require_roles(UserRole.RESTAURANT_OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    """Update an existing menu item (Owner of restaurant or Admin)."""
    item = db.get(MenuItem, item_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Menu item not found.")

    _verify_restaurant_access(current_user, item.restaurant_id)

    non_nullable = {"name", "category", "price", "is_veg", "is_available"}
    for field in ("name", "description", "category", "price", "image_url", "is_veg", "is_available"):
        if field in payload.model_fields_set:
            value = getattr(payload, field)
            if value is None and field in non_nullable:
                continue
            if isinstance(value, str) and field in {"name", "category"}:
                value = value.strip()
            setattr(item, field, value)

    db.add(item)
    db.commit()
    db.refresh(item)
    logger.info("Menu item updated id=%s by user=%s", item.id, current_user.id)
    return serialize_menu_item(item)


@router.delete("/menu/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
@router.delete("/menu/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_menu_item(
    item_id: uuid.UUID,
    soft: bool = Query(default=False),
    current_user: User = Depends(require_roles(UserRole.RESTAURANT_OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    """Delete an unreferenced menu item, or flag is_available=False if soft=true or ordered before."""
    item = db.get(MenuItem, item_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Menu item not found.")

    _verify_restaurant_access(current_user, item.restaurant_id)

    used_count = db.scalar(
        select(func.count(OrderItem.id)).where(OrderItem.menu_item_id == item.id)
    ) or 0
    if soft or used_count > 0:
        item.is_available = False
        db.add(item)
        db.commit()
        logger.info("Menu item soft-disabled id=%s by user=%s", item_id, current_user.id)
        return None

    db.delete(item)
    db.commit()
    logger.info("Menu item deleted id=%s by user=%s", item_id, current_user.id)
    return None


@router.get("/restaurants/{restaurant_id}/reviews", response_model=PaginatedResponse[ReviewResponse])
def list_restaurant_reviews(
    restaurant_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """List customer reviews for a restaurant with pagination."""
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Restaurant not found.")

    stmt = (
        select(Review)
        .options(joinedload(Review.customer))
        .join(Order, Review.order_id == Order.id)
        .where(Order.restaurant_id == restaurant_id)
        .order_by(Review.created_at.desc())
    )
    reviews = db.scalars(stmt).all()
    serialized = [serialize_review(r) for r in reviews]
    return PaginatedResponse(**paginate_sequence(serialized, page=page, limit=limit))
