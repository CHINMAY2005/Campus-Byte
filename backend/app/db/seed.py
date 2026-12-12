"""Seed initial demo restaurants, menus, users, and sample orders if DB is empty."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import (
    AdminReminder,
    MenuItem,
    Order,
    OrderItem,
    OrderStatus,
    PaymentEntryType,
    PaymentLedger,
    PaymentStatus,
    Restaurant,
    ReturnStatus,
    Review,
    User,
    UserRole,
)

logger = logging.getLogger("campusbite.seed")


def seed_demo_data(db: Session) -> None:
    """Populate realistic campus restaurants, menu items, users, and sample orders once."""
    existing_count = db.scalar(select(func.count(Restaurant.id))) or 0
    if existing_count > 0:
        return

    now = datetime.now(timezone.utc)
    demo_pw_hash = hash_password("Campus123!")

    spice = Restaurant(
        name="Spice Junction",
        description="North & South Indian campus favorites, crisp dosas, and hearty thalis.",
        cuisine="Indian",
        address="Central Student Plaza, Block B",
        contact_phone="+91-98100-11223",
        contact_email="spice@campusbite.edu",
        is_open=True,
        prep_time_minutes=20,
    )
    brew = Restaurant(
        name="Midnight Brew Cafe",
        description="Specialty iced coffees, wood-fired flatbreads, and late-night study snacks.",
        cuisine="Cafe & Bakery",
        address="Library Annex, Ground Floor",
        contact_phone="+91-98100-22334",
        contact_email="brew@campusbite.edu",
        is_open=True,
        prep_time_minutes=15,
    )
    bowl = Restaurant(
        name="Campus Bowl & Wraps",
        description="Protein-packed rice bowls, grilled paneer wraps, and fresh smoothies.",
        cuisine="Healthy & Wraps",
        address="Sports Complex Food Court",
        contact_phone="+91-98100-33445",
        contact_email="bowl@campusbite.edu",
        is_open=True,
        prep_time_minutes=18,
    )
    db.add_all([spice, brew, bowl])
    db.flush()

    customer = User(
        email="customer@campusbite.edu",
        password_hash=demo_pw_hash,
        full_name="Aarav Sharma",
        role=UserRole.CUSTOMER,
        profile_url="https://api.dicebear.com/9.x/thumbs/svg?seed=Aarav",
    )
    customer2 = User(
        email="ananya@campusbite.edu",
        password_hash=demo_pw_hash,
        full_name="Ananya Gupta",
        role=UserRole.CUSTOMER,
        profile_url="https://api.dicebear.com/9.x/thumbs/svg?seed=Ananya",
    )
    owner_spice = User(
        email="owner.spice@campusbite.edu",
        password_hash=demo_pw_hash,
        full_name="Vikram Mehta",
        role=UserRole.RESTAURANT_OWNER,
        restaurant_id=spice.id,
        profile_url="https://api.dicebear.com/9.x/thumbs/svg?seed=Vikram",
    )
    owner_brew = User(
        email="owner.brew@campusbite.edu",
        password_hash=demo_pw_hash,
        full_name="Meera Kapoor",
        role=UserRole.RESTAURANT_OWNER,
        restaurant_id=brew.id,
        profile_url="https://api.dicebear.com/9.x/thumbs/svg?seed=Meera",
    )
    owner_bowl = User(
        email="owner.bowl@campusbite.edu",
        password_hash=demo_pw_hash,
        full_name="Kabir Joshi",
        role=UserRole.RESTAURANT_OWNER,
        restaurant_id=bowl.id,
        profile_url="https://api.dicebear.com/9.x/thumbs/svg?seed=Kabir",
    )
    driver1 = User(
        email="driver1@campusbite.edu",
        password_hash=demo_pw_hash,
        full_name="Rohan Verma",
        role=UserRole.DELIVERY_PARTNER,
        profile_url="https://api.dicebear.com/9.x/thumbs/svg?seed=Rohan",
    )
    driver2 = User(
        email="driver2@campusbite.edu",
        password_hash=demo_pw_hash,
        full_name="Priya Nair",
        role=UserRole.DELIVERY_PARTNER,
        profile_url="https://api.dicebear.com/9.x/thumbs/svg?seed=Priya",
    )
    admin = User(
        email="admin@campusbite.edu",
        password_hash=demo_pw_hash,
        full_name="CampusBite Admin",
        role=UserRole.ADMIN,
        profile_url="https://api.dicebear.com/9.x/thumbs/svg?seed=Admin",
    )
    db.add_all(
        [customer, customer2, owner_spice, owner_brew, owner_bowl, driver1, driver2, admin]
    )
    db.flush()

    spice.owner_id = owner_spice.id
    brew.owner_id = owner_brew.id
    bowl.owner_id = owner_bowl.id

    spice_items = [
        MenuItem(
            restaurant_id=spice.id,
            name="Paneer Butter Masala Bowl",
            description="Rich tomato-cashew gravy served over fragrant jeera rice.",
            category="Mains",
            price=Decimal("160.00"),
            is_veg=True,
        ),
        MenuItem(
            restaurant_id=spice.id,
            name="Crispy Masala Dosa",
            description="Golden dosa stuffed with spiced potato mash, sambar, and coconut chutney.",
            category="South Indian",
            price=Decimal("95.00"),
            is_veg=True,
        ),
        MenuItem(
            restaurant_id=spice.id,
            name="Hyderabadi Chicken Biryani",
            description="Slow-cooked aromatic basmati biryani with raita and mirchi ka salan.",
            category="Mains",
            price=Decimal("210.00"),
            is_veg=False,
        ),
        MenuItem(
            restaurant_id=spice.id,
            name="Chole Bhature Combo",
            description="Two fluffy bhaturas paired with tangy spiced chickpeas and pickled onions.",
            category="Combos",
            price=Decimal("130.00"),
            is_veg=True,
        ),
        MenuItem(
            restaurant_id=spice.id,
            name="Masala Chaas",
            description="Chilled spiced buttermilk with roasted cumin and fresh mint.",
            category="Beverages",
            price=Decimal("45.00"),
            is_veg=True,
        ),
    ]

    brew_items = [
        MenuItem(
            restaurant_id=brew.id,
            name="Iced Hazelnut Cold Brew",
            description="18-hour cold-steeped Arabica over ice with roasted hazelnut notes.",
            category="Beverages",
            price=Decimal("120.00"),
            is_veg=True,
        ),
        MenuItem(
            restaurant_id=brew.id,
            name="Pesto Mozzarella Panini",
            description="Pressed sourdough sandwich with basil pesto, fresh mozzarella, and tomato.",
            category="Snacks",
            price=Decimal("155.00"),
            is_veg=True,
        ),
        MenuItem(
            restaurant_id=brew.id,
            name="Peri-Peri Chicken Flatbread",
            description="Crispy thin crust topped with peri-peri chicken, peppers, and cheddar.",
            category="Mains",
            price=Decimal("220.00"),
            is_veg=False,
        ),
        MenuItem(
            restaurant_id=brew.id,
            name="Belgian Dark Choco Brownie",
            description="Warm fudgy brownie square topped with dark chocolate ganache.",
            category="Desserts",
            price=Decimal("90.00"),
            is_veg=True,
        ),
    ]

    bowl_items = [
        MenuItem(
            restaurant_id=bowl.id,
            name="Smoked Paneer Tikka Wrap",
            description="Whole-wheat wrap loaded with char-grilled paneer, mint mayo, and crunch slaw.",
            category="Wraps",
            price=Decimal("145.00"),
            is_veg=True,
        ),
        MenuItem(
            restaurant_id=bowl.id,
            name="Teriyaki Herb Chicken Bowl",
            description="Brown rice bowl with seared chicken, steamed broccoli, and sesame glaze.",
            category="Bowls",
            price=Decimal("195.00"),
            is_veg=False,
        ),
        MenuItem(
            restaurant_id=bowl.id,
            name="Mediterranean Falafel Salad",
            description="Crispy chickpea falafel over greens, hummus, olives, and lemon dressing.",
            category="Salads",
            price=Decimal("150.00"),
            is_veg=True,
        ),
        MenuItem(
            restaurant_id=bowl.id,
            name="Mango Chia Smoothie",
            description="Alphonso mango blended with yogurt, honey, and soaked chia seeds.",
            category="Beverages",
            price=Decimal("110.00"),
            is_veg=True,
        ),
    ]
    db.add_all(spice_items + brew_items + bowl_items)
    db.flush()

    past_order_1 = Order(
        customer_id=customer.id,
        restaurant_id=spice.id,
        delivery_partner_id=driver1.id,
        status=OrderStatus.DELIVERED,
        delivery_address="Hostel H3, Room 214",
        notes="Extra chutney please",
        subtotal=Decimal("255.00"),
        payment_status=PaymentStatus.PAID,
        payment_method="upi",
        return_status=ReturnStatus.NONE,
        placed_at=now - timedelta(days=12),
        updated_at=now - timedelta(days=12) + timedelta(minutes=35),
    )
    past_order_2 = Order(
        customer_id=customer.id,
        restaurant_id=brew.id,
        delivery_partner_id=driver2.id,
        status=OrderStatus.DELIVERED,
        delivery_address="Innovation Lab, Desk 14",
        notes="Less ice",
        subtotal=Decimal("275.00"),
        payment_status=PaymentStatus.PAID,
        payment_method="wallet",
        return_status=ReturnStatus.NONE,
        placed_at=now - timedelta(days=5),
        updated_at=now - timedelta(days=5) + timedelta(minutes=25),
    )
    stale_order = Order(
        customer_id=customer2.id,
        restaurant_id=spice.id,
        delivery_partner_id=None,
        status=OrderStatus.ACCEPTED,
        delivery_address="Hostel H1, Room 108",
        notes="Medium spice",
        subtotal=Decimal("205.00"),
        payment_status=PaymentStatus.PAID,
        payment_method="upi",
        return_status=ReturnStatus.NONE,
        placed_at=now - timedelta(minutes=95),
        updated_at=now - timedelta(minutes=80),
    )
    db.add_all([past_order_1, past_order_2, stale_order])
    db.flush()

    db.add_all(
        [
            OrderItem(
                order_id=past_order_1.id,
                menu_item_id=spice_items[0].id,
                quantity=1,
                item_name=spice_items[0].name,
                unit_price=spice_items[0].price,
            ),
            OrderItem(
                order_id=past_order_1.id,
                menu_item_id=spice_items[1].id,
                quantity=1,
                item_name=spice_items[1].name,
                unit_price=spice_items[1].price,
            ),
            OrderItem(
                order_id=past_order_2.id,
                menu_item_id=brew_items[0].id,
                quantity=1,
                item_name=brew_items[0].name,
                unit_price=brew_items[0].price,
            ),
            OrderItem(
                order_id=past_order_2.id,
                menu_item_id=brew_items[1].id,
                quantity=1,
                item_name=brew_items[1].name,
                unit_price=brew_items[1].price,
            ),
            OrderItem(
                order_id=stale_order.id,
                menu_item_id=spice_items[0].id,
                quantity=1,
                item_name=spice_items[0].name,
                unit_price=spice_items[0].price,
            ),
            OrderItem(
                order_id=stale_order.id,
                menu_item_id=spice_items[4].id,
                quantity=1,
                item_name=spice_items[4].name,
                unit_price=spice_items[4].price,
            ),
        ]
    )

    db.add_all(
        [
            PaymentLedger(
                order_id=past_order_1.id,
                entry_type=PaymentEntryType.CHARGE,
                amount=past_order_1.subtotal,
                note="Dummy payment via UPI - charged",
                created_by_user_id=customer.id,
                created_at=past_order_1.placed_at,
            ),
            PaymentLedger(
                order_id=past_order_2.id,
                entry_type=PaymentEntryType.CHARGE,
                amount=past_order_2.subtotal,
                note="Dummy payment via WALLET - charged",
                created_by_user_id=customer.id,
                created_at=past_order_2.placed_at,
            ),
            PaymentLedger(
                order_id=stale_order.id,
                entry_type=PaymentEntryType.CHARGE,
                amount=stale_order.subtotal,
                note="Dummy payment via UPI - charged",
                created_by_user_id=customer2.id,
                created_at=stale_order.placed_at,
            ),
        ]
    )

    db.add_all(
        [
            Review(
                order_id=past_order_1.id,
                customer_id=customer.id,
                rating=5,
                comment="Hot paneer bowl and super crispy dosa. Arrived right on time!",
                created_at=past_order_1.updated_at + timedelta(minutes=10),
            ),
            Review(
                order_id=past_order_2.id,
                customer_id=customer.id,
                rating=4,
                comment="Cold brew was refreshing and panini stayed warm.",
                created_at=past_order_2.updated_at + timedelta(minutes=15),
            ),
        ]
    )

    db.add(
        AdminReminder(
            order_id=stale_order.id,
            restaurant_id=spice.id,
            message=(
                f"Order #{str(stale_order.id)[:8]} has remained in 'accepted' for 80 min "
                "without a status update. Please review and advance the order."
            ),
            is_read=False,
            created_at=now - timedelta(minutes=5),
        )
    )

    db.commit()
    logger.info("Seeded CampusBite demo database with 3 restaurants, 13 menu items, and 8 users.")
