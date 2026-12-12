"""End-to-end API, bcrypt, RBAC, state machine, pagination, rate limit, and AI tests."""

from datetime import datetime, timedelta, timezone
import uuid


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_signup_login_bcrypt_profile_and_admin_signup_blocked(client, db_session, reset_rate_limit):
    from app.models import User

    # Public signup as admin must be blocked
    resp = client.post(
        "/auth/register",
        json={
            "email": "hacker@campus.edu",
            "password": "Password123!",
            "full_name": "Bad Actor",
            "role": "admin",
        },
    )
    assert resp.status_code == 403

    # Valid customer signup with profile image URL
    resp = client.post(
        "/auth/register",
        json={
            "email": "Student1@Campus.edu",
            "password": "Password123!",
            "full_name": "Student One",
            "role": "customer",
            "profile_url": "https://example.com/avatar.png",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["user"]["email"] == "student1@campus.edu"
    assert data["user"]["profile_url"] == "https://example.com/avatar.png"
    assert "password_hash" not in data["user"]
    token = data["access_token"]

    # Stored password hash must use Bcrypt ($2b$ / $2a$)
    db_user = db_session.get(User, uuid.UUID(data["user"]["id"]))
    assert db_user.password_hash.startswith("$2")

    # Unsafe javascript: URL must be rejected
    bad_prof = client.patch(
        "/users/me",
        headers=auth_header(token),
        json={"profile_url": "javascript:alert(1)"},
    )
    assert bad_prof.status_code == 422

    # Valid profile update
    ok_prof = client.patch(
        "/users/me",
        headers=auth_header(token),
        json={"full_name": "Updated Student", "profile_url": "https://example.com/new.png"},
    )
    assert ok_prof.status_code == 200
    assert ok_prof.json()["full_name"] == "Updated Student"

    reset_rate_limit()
    assert client.post(
        "/auth/login",
        json={"email": "student1@campus.edu", "password": "wrong"},
    ).status_code == 401

    good_login = client.post(
        "/auth/login",
        json={"email": "student1@campus.edu", "password": "Password123!"},
    )
    assert good_login.status_code == 200
    assert good_login.json()["user"]["full_name"] == "Updated Student"


def test_menu_crud_pagination_and_owner_rbac(client, actors, reset_rate_limit):
    rest_a_id = str(actors["rest_a"].id)
    owner_a_hdr = auth_header(actors["tokens"]["owner_a"])
    owner_b_hdr = auth_header(actors["tokens"]["owner_b"])
    cust1_hdr = auth_header(actors["tokens"]["cust1"])

    assert client.post(
        f"/restaurants/{rest_a_id}/menu/items",
        headers=cust1_hdr,
        json={"name": "Hack Item", "category": "Mains", "price": 100},
    ).status_code == 403

    assert client.post(
        f"/restaurants/{rest_a_id}/menu/items",
        headers=owner_b_hdr,
        json={"name": "Cross Item", "category": "Mains", "price": 100},
    ).status_code == 403

    create_resp = client.post(
        f"/restaurants/{rest_a_id}/menu/items",
        headers=owner_a_hdr,
        json={"name": "Paneer Wrap", "category": "Wraps", "price": 120.5, "is_veg": True},
    )
    assert create_resp.status_code == 201
    item_id = create_resp.json()["id"]

    assert client.patch(f"/menu/items/{item_id}", headers=owner_b_hdr, json={"price": 1}).status_code == 403
    assert client.delete(f"/menu/items/{item_id}", headers=owner_b_hdr).status_code == 403

    reset_rate_limit()
    upd = client.patch(f"/menu/items/{item_id}", headers=owner_a_hdr, json={"price": 135, "is_available": False})
    assert upd.status_code == 200
    assert upd.json()["price"] == 135.0
    assert upd.json()["is_available"] is False

    assert client.delete(f"/menu/items/{item_id}", headers=owner_a_hdr).status_code == 204
    menu_page = client.get(f"/restaurants/{rest_a_id}/menu").json()
    assert menu_page["items"] == []
    assert menu_page["total"] == 0
    assert menu_page["page"] == 1


def test_full_order_lifecycle_payment_transitions_review_and_refund(
    client, actors, reset_rate_limit
):
    rest_a_id = str(actors["rest_a"].id)
    rest_b_id = str(actors["rest_b"].id)
    owner_a_hdr = auth_header(actors["tokens"]["owner_a"])
    owner_b_hdr = auth_header(actors["tokens"]["owner_b"])
    cust1_hdr = auth_header(actors["tokens"]["cust1"])
    cust2_hdr = auth_header(actors["tokens"]["cust2"])
    driver1_hdr = auth_header(actors["tokens"]["driver1"])
    driver2_hdr = auth_header(actors["tokens"]["driver2"])
    admin_hdr = auth_header(actors["tokens"]["admin"])

    item_a = client.post(
        f"/restaurants/{rest_a_id}/menu/items",
        headers=owner_a_hdr,
        json={"name": "Masala Dosa", "category": "South Indian", "price": 90},
    ).json()
    item_b = client.post(
        f"/restaurants/{rest_b_id}/menu/items",
        headers=owner_b_hdr,
        json={"name": "Cold Coffee", "category": "Beverages", "price": 110},
    ).json()

    # Cross-restaurant order blocked
    assert client.post(
        "/orders",
        headers=cust1_hdr,
        json={
            "restaurant_id": rest_a_id,
            "delivery_address": "Hostel H2, Room 12",
            "items": [
                {"menu_item_id": item_a["id"], "quantity": 1},
                {"menu_item_id": item_b["id"], "quantity": 1},
            ],
        },
    ).status_code == 400

    # Valid single-restaurant order (qty=2 -> 180.00 INR)
    order_resp = client.post(
        "/orders",
        headers=cust1_hdr,
        json={
            "restaurant_id": rest_a_id,
            "delivery_address": "Hostel H2, Room 12",
            "notes": "Extra sambar",
            "items": [{"menu_item_id": item_a["id"], "quantity": 2}],
        },
    )
    assert order_resp.status_code == 201
    order = order_resp.json()
    order_id = order["id"]
    assert order["status"] == "pending"
    assert order["subtotal"] == 180.0

    reset_rate_limit()
    assert client.get(f"/orders/{order_id}", headers=cust2_hdr).status_code == 403
    assert client.post("/payment", headers=cust2_hdr, json={"order_id": order_id, "method": "upi"}).status_code == 403

    # Dummy payment moves pending -> placed
    pay_resp = client.post("/payment", headers=cust1_hdr, json={"order_id": order_id, "method": "upi"})
    assert pay_resp.status_code == 200
    pay_data = pay_resp.json()
    assert pay_data["order"]["status"] == "placed"
    assert pay_data["order"]["payment_status"] == "paid"
    assert pay_data["ledger_entry"]["entry_type"] == "charge"
    assert pay_data["ledger_entry"]["amount"] == 180.0

    # Double payment blocked
    assert client.post("/payment", headers=cust1_hdr, json={"order_id": order_id, "method": "wallet"}).status_code == 409

    reset_rate_limit()
    # RBAC checks
    assert client.patch(f"/orders/{order_id}/status", headers=cust1_hdr, json={"status": "accepted"}).status_code == 403
    assert client.patch(f"/orders/{order_id}/status", headers=owner_b_hdr, json={"status": "accepted"}).status_code == 403

    # Spec State Machine: placed -> accepted -> preparing -> ready -> assigned -> out_for_delivery -> delivered
    assert client.patch(f"/orders/{order_id}/status", headers=owner_a_hdr, json={"status": "accepted"}).status_code == 200
    assert client.patch(f"/orders/{order_id}/status", headers=owner_a_hdr, json={"status": "preparing"}).status_code == 200
    assert client.patch(f"/orders/{order_id}/status", headers=owner_a_hdr, json={"status": "ready"}).status_code == 200

    # Cannot transition ready -> assigned without assigning a delivery partner
    assert client.patch(f"/orders/{order_id}/status", headers=owner_a_hdr, json={"status": "assigned"}).status_code == 400

    reset_rate_limit()
    # Invalid delivery partner blocked
    assert client.post(
        "/deliveries/assign",
        headers=owner_a_hdr,
        json={"order_id": order_id, "delivery_partner_id": str(actors["cust2"].id)},
    ).status_code == 400

    # Assigning driver1 automatically moves ready -> assigned
    assign_resp = client.post(
        "/deliveries/assign",
        headers=owner_a_hdr,
        json={"order_id": order_id, "delivery_partner_id": str(actors["driver1"].id)},
    )
    assert assign_resp.status_code == 200
    assert assign_resp.json()["status"] == "assigned"
    assert assign_resp.json()["delivery_partner_id"] == str(actors["driver1"].id)

    # Unassigned driver2 cannot view or update order
    assert client.get(f"/orders/{order_id}", headers=driver2_hdr).status_code == 403
    assert client.patch(
        f"/deliveries/{order_id}/status", headers=driver2_hdr, json={"status": "out_for_delivery"}
    ).status_code == 403

    reset_rate_limit()
    # Review blocked before delivery
    assert client.post("/review", headers=cust1_hdr, json={"order_id": order_id, "rating": 5, "comment": "Too early"}).status_code == 400

    # Driver1 advances assigned -> out_for_delivery -> delivered
    assert client.patch(
        f"/deliveries/{order_id}/status", headers=driver1_hdr, json={"status": "out_for_delivery"}
    ).status_code == 200
    delivered_resp = client.patch(
        f"/deliveries/{order_id}/status", headers=driver1_hdr, json={"status": "delivered"}
    )
    assert delivered_resp.status_code == 200
    assert delivered_resp.json()["status"] == "delivered"

    # Delivered order CANNOT move back to 'placed' (even by admin or owner)
    assert client.patch(f"/orders/{order_id}/status", headers=admin_hdr, json={"status": "placed"}).status_code == 409
    assert client.patch(f"/orders/{order_id}/status", headers=owner_a_hdr, json={"status": "placed"}).status_code == 409

    reset_rate_limit()
    # Referenced menu item soft-disables (is_available=False) instead of hard delete
    assert client.delete(f"/menu/items/{item_a['id']}", headers=owner_a_hdr).status_code == 204
    soft_item = client.get(f"/menu/items/{item_a['id']}").json()
    assert soft_item["is_available"] is False

    # Review after delivery succeeds once
    rev = client.post("/review", headers=cust1_hdr, json={"order_id": order_id, "rating": 5, "comment": "Crispy dosa!"})
    assert rev.status_code == 201
    assert client.post("/review", headers=cust1_hdr, json={"order_id": order_id, "rating": 4, "comment": "Dup"}).status_code == 409

    # Return/refund approval
    ret_req = client.post(f"/orders/{order_id}/return", headers=cust1_hdr, json={"reason": "Missing sambar cup"})
    assert ret_req.status_code == 200
    assert ret_req.json()["return_status"] == "requested"

    assert client.patch(f"/orders/{order_id}/return", headers=owner_b_hdr, json={"decision": "approved"}).status_code == 403

    ret_approve = client.patch(
        f"/orders/{order_id}/return",
        headers=owner_a_hdr,
        json={"decision": "approved", "note": "Approved missing item refund"},
    )
    assert ret_approve.status_code == 200
    body = ret_approve.json()
    assert body["return_status"] == "approved"
    assert body["payment_status"] == "refunded"
    assert len(body["payment_entries"]) == 2
    assert body["payment_entries"][1]["entry_type"] == "refund"


def test_dashboard_rbac_filters_and_paginated_orders(client, actors, reset_rate_limit):
    rest_a_id = str(actors["rest_a"].id)
    owner_a_hdr = auth_header(actors["tokens"]["owner_a"])
    cust1_hdr = auth_header(actors["tokens"]["cust1"])
    driver1_hdr = auth_header(actors["tokens"]["driver1"])
    admin_hdr = auth_header(actors["tokens"]["admin"])

    item = client.post(
        f"/restaurants/{rest_a_id}/menu/items",
        headers=owner_a_hdr,
        json={"name": "Thali", "category": "Mains", "price": 150},
    ).json()

    client.post(
        "/orders",
        headers=cust1_hdr,
        json={
            "restaurant_id": rest_a_id,
            "delivery_address": "Dorm A",
            "items": [{"menu_item_id": item["id"], "quantity": 1}],
        },
    )
    o2 = client.post(
        "/orders",
        headers=cust1_hdr,
        json={
            "restaurant_id": rest_a_id,
            "delivery_address": "Dorm B",
            "items": [{"menu_item_id": item["id"], "quantity": 3}],
        },
    ).json()
    client.post("/payment", headers=cust1_hdr, json={"order_id": o2["id"], "method": "cod"})

    reset_rate_limit()
    # Paginated GET /orders endpoint
    orders_page = client.get("/orders?page=1&limit=1&sort=subtotal_desc", headers=cust1_hdr).json()
    assert orders_page["page"] == 1
    assert orders_page["limit"] == 1
    assert orders_page["total"] == 2
    assert orders_page["pages"] == 2
    assert orders_page["items"][0]["id"] == o2["id"]

    # Unified /dashboard reflects role based on token
    cust_dash = client.get("/dashboard?status=placed&sort=subtotal_desc", headers=cust1_hdr)
    assert cust_dash.status_code == 200
    assert cust_dash.json()["role"] == "customer"
    assert len(cust_dash.json()["orders"]) == 1
    assert cust_dash.json()["orders"][0]["id"] == o2["id"]
    assert cust_dash.json()["stats"]["total_orders"] == 2

    owner_dash = client.get("/dashboard", headers=owner_a_hdr).json()
    assert owner_dash["role"] == "restaurant_owner"
    assert owner_dash["stats"]["incoming_placed"] == 1

    driver_dash = client.get("/dashboard", headers=driver1_hdr).json()
    assert driver_dash["role"] == "delivery_partner"
    assert driver_dash["orders"] == []

    admin_dash = client.get("/dashboard", headers=admin_hdr).json()
    assert admin_dash["role"] == "admin"
    assert admin_dash["stats"]["total_orders"] == 2


def test_stale_order_background_reminder_and_bell(client, actors, db_session, reset_rate_limit):
    from app.models import Order

    rest_a_id = str(actors["rest_a"].id)
    owner_a_hdr = auth_header(actors["tokens"]["owner_a"])
    cust1_hdr = auth_header(actors["tokens"]["cust1"])

    item = client.post(
        f"/restaurants/{rest_a_id}/menu/items",
        headers=owner_a_hdr,
        json={"name": "Biryani", "category": "Mains", "price": 200},
    ).json()
    order = client.post(
        "/orders",
        headers=cust1_hdr,
        json={
            "restaurant_id": rest_a_id,
            "delivery_address": "Lab 1",
            "items": [{"menu_item_id": item["id"], "quantity": 1}],
        },
    ).json()
    client.post("/payment", headers=cust1_hdr, json={"order_id": order["id"], "method": "wallet"})

    db_order = db_session.get(Order, uuid.UUID(order["id"]))
    db_order.updated_at = datetime.now(timezone.utc) - timedelta(minutes=90)
    db_session.commit()

    reset_rate_limit()
    chk = client.post("/reminders/check?threshold_minutes=60", headers=owner_a_hdr)
    assert chk.status_code == 200
    created = chk.json()
    assert len(created) == 1
    reminder_id = created[0]["id"]

    # Paginated reminders endpoint
    rem_page = client.get("/reminders", headers=owner_a_hdr).json()
    assert rem_page["total"] == 1
    assert rem_page["items"][0]["id"] == reminder_id

    # No duplicate reminder for same stall
    assert client.post("/reminders/check?threshold_minutes=60", headers=owner_a_hdr).json() == []

    mark = client.patch(f"/reminders/{reminder_id}/read", headers=owner_a_hdr)
    assert mark.status_code == 200
    assert mark.json()["is_read"] is True


def test_gemini_insights_client_logs_and_rate_limit(client, actors, reset_rate_limit):
    rest_a_id = str(actors["rest_a"].id)
    owner_a_hdr = auth_header(actors["tokens"]["owner_a"])
    cust1_hdr = auth_header(actors["tokens"]["cust1"])

    item = client.post(
        f"/restaurants/{rest_a_id}/menu/items",
        headers=owner_a_hdr,
        json={"name": "Idli Vada", "category": "South Indian", "price": 75},
    ).json()
    order = client.post(
        "/orders",
        headers=cust1_hdr,
        json={
            "restaurant_id": rest_a_id,
            "delivery_address": "Hostel H5",
            "items": [{"menu_item_id": item["id"], "quantity": 2}],
        },
    ).json()
    client.post("/payment", headers=cust1_hdr, json={"order_id": order["id"], "method": "upi"})

    reset_rate_limit()
    ins = client.post("/insights", headers=cust1_hdr, json={"months": 2})
    assert ins.status_code == 200
    body = ins.json()
    assert body["total_orders"] == 1
    assert body["total_spent_inr"] == 150.0
    assert body["top_items"][0]["item_name"] == "Idli Vada"

    assert client.post("/insights", headers=auth_header(actors["tokens"]["driver1"]), json={"months": 2}).status_code == 403

    assert client.post(
        "/logs/client",
        json={"level": "error", "message": "Sample UI test error", "route": "/dashboard"},
    ).status_code == 202

    reset_rate_limit()
    statuses = [client.get("/restaurants", headers=cust1_hdr).status_code for _ in range(6)]
    assert statuses[:5] == [200, 200, 200, 200, 200]
    assert statuses[5] == 429


def test_owner_cancel_in_preparing_refund_and_mocked_gemini(
    client, actors, db_session, monkeypatch, reset_rate_limit
):
    from app.core.config import get_settings
    from app.db.seed import seed_demo_data
    import app.services.gemini_insights as gemini_mod

    owner_signup = client.post(
        "/auth/register",
        json={
            "email": "newowner@campus.edu",
            "password": "Password123!",
            "full_name": "New Owner",
            "role": "restaurant_owner",
            "restaurant_name": "Night Owl Diner",
            "restaurant_cuisine": "Fast Food",
            "restaurant_address": "Hostel Gate",
            "restaurant_phone": "+91-99999-00000",
        },
    )
    assert owner_signup.status_code == 201
    new_owner = owner_signup.json()["user"]
    assert new_owner["restaurant_id"] is not None
    rest_info = client.get(f"/restaurants/{new_owner['restaurant_id']}").json()
    assert rest_info["owner_id"] == new_owner["id"]

    # Owner can cancel an order while in 'preparing' -> automatic refund
    rest_a_id = str(actors["rest_a"].id)
    owner_a_hdr = auth_header(actors["tokens"]["owner_a"])
    cust1_hdr = auth_header(actors["tokens"]["cust1"])

    item = client.post(
        f"/restaurants/{rest_a_id}/menu/items",
        headers=owner_a_hdr,
        json={"name": "Samosa Plate", "category": "Snacks", "price": 50},
    ).json()

    o_cancel = client.post(
        "/orders",
        headers=cust1_hdr,
        json={
            "restaurant_id": rest_a_id,
            "delivery_address": "Dorm C",
            "items": [{"menu_item_id": item["id"], "quantity": 2}],
        },
    ).json()
    client.post("/payment", headers=cust1_hdr, json={"order_id": o_cancel["id"], "method": "cod"})
    client.patch(f"/orders/{o_cancel['id']}/status", headers=owner_a_hdr, json={"status": "accepted"})
    client.patch(f"/orders/{o_cancel['id']}/status", headers=owner_a_hdr, json={"status": "preparing"})

    reset_rate_limit()
    cancelled = client.patch(
        f"/orders/{o_cancel['id']}/status",
        headers=owner_a_hdr,
        json={"status": "cancelled"},
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["payment_status"] == "refunded"
    assert len(cancelled.json()["payment_entries"]) == 2
    assert cancelled.json()["payment_entries"][1]["entry_type"] == "refund"

    # Place a non-cancelled order for cust1 so Gemini insights analyzes real history
    o_active = client.post(
        "/orders",
        headers=cust1_hdr,
        json={
            "restaurant_id": rest_a_id,
            "delivery_address": "Dorm C",
            "items": [{"menu_item_id": item["id"], "quantity": 1}],
        },
    ).json()
    client.post("/payment", headers=cust1_hdr, json={"order_id": o_active["id"], "method": "upi"})

    class FakeResp:
        status_code = 200

        def json(self):
            return {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": '{"summary": "You love savory campus snacks like Samosa Plate.", "recommendations": ["Try Masala Chai next time."]}'
                                }
                            ]
                        }
                    }
                ]
            }

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, *args, **kwargs):
            return FakeResp()

    settings = get_settings()
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "fake-test-key")
    monkeypatch.setattr(gemini_mod.httpx, "AsyncClient", FakeAsyncClient)

    reset_rate_limit()
    ins = client.post("/insights", headers=cust1_hdr, json={"months": 2})
    assert ins.status_code == 200
    assert ins.json()["source"] == "gemini"
    assert "Samosa Plate" in ins.json()["summary"]

    seed_demo_data(db_session)


def test_jwt_tampering_refresh_logout_and_password_rotation(client, reset_rate_limit):
    import jwt as pyjwt
    from app.core.config import get_settings

    reg = client.post(
        "/auth/register",
        json={
            "email": "secuser@campus.edu",
            "password": "Password123!",
            "full_name": "Security User",
        },
    )
    assert reg.status_code == 201
    tokens = reg.json()
    access1 = tokens["access_token"]
    refresh1 = tokens["refresh_token"]

    tampered = access1[:-1] + ("A" if access1[-1] != "A" else "B")
    assert client.get("/users/me", headers=auth_header(tampered)).status_code == 401
    assert client.get("/users/me", headers=auth_header(refresh1)).status_code == 401

    settings = get_settings()
    expired_payload = {
        "sub": tokens["user"]["id"],
        "role": "customer",
        "tv": 1,
        "type": "access",
        "jti": "expiredjti",
        "exp": int((datetime.now(timezone.utc) - timedelta(minutes=5)).timestamp()),
    }
    expired_jwt = pyjwt.encode(expired_payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
    assert client.get("/users/me", headers=auth_header(expired_jwt)).status_code == 401

    reset_rate_limit()
    ref_resp = client.post("/auth/refresh", json={"refresh_token": refresh1})
    assert ref_resp.status_code == 200
    access2 = ref_resp.json()["access_token"]
    refresh2 = ref_resp.json()["refresh_token"]
    assert client.post("/auth/refresh", json={"refresh_token": refresh1}).status_code == 401

    cp_resp = client.post(
        "/auth/change-password",
        headers=auth_header(access2),
        json={"current_password": "Password123!", "new_password": "NewPassword456!"},
    )
    assert cp_resp.status_code == 200
    access3 = cp_resp.json()["access_token"]
    refresh3 = cp_resp.json()["refresh_token"]
    assert client.get("/users/me", headers=auth_header(access2)).status_code == 401
    assert client.get("/users/me", headers=auth_header(access3)).status_code == 200

    reset_rate_limit()
    assert client.post(
        "/auth/logout",
        headers=auth_header(access3),
        json={"refresh_token": refresh3},
    ).status_code == 200
    assert client.get("/users/me", headers=auth_header(access3)).status_code == 401
    assert client.post("/auth/refresh", json={"refresh_token": refresh3}).status_code == 401


def test_users_deliveries_menu_items_orders_and_ai_endpoints(client, actors, reset_rate_limit):
    rest_a_id = str(actors["rest_a"].id)
    rest_b_id = str(actors["rest_b"].id)
    cust1_id = str(actors["cust1"].id)
    cust1_hdr = auth_header(actors["tokens"]["cust1"])
    owner_a_hdr = auth_header(actors["tokens"]["owner_a"])
    driver1_hdr = auth_header(actors["tokens"]["driver1"])
    admin_hdr = auth_header(actors["tokens"]["admin"])

    assert client.get(f"/users/{cust1_id}", headers=owner_a_hdr).status_code == 403
    assert client.get(f"/users/{cust1_id}", headers=admin_hdr).status_code == 200
    assert client.get("/users", headers=cust1_hdr).status_code == 403
    users_page = client.get("/users?role=delivery_partner", headers=admin_hdr).json()
    assert users_page["total"] == 2
    assert len(users_page["items"]) == 2
    assert client.delete(f"/users/{actors['admin'].id}", headers=admin_hdr).status_code == 400

    assert client.post(
        f"/restaurants/{rest_a_id}/menu/items",
        headers=driver1_hdr,
        json={"name": "Driver Hack", "category": "Mains", "price": 50},
    ).status_code == 403

    reset_rate_limit()
    created_item = client.post(
        f"/restaurants/{rest_a_id}/menu/items",
        headers=owner_a_hdr,
        json={"name": "Veg Thali", "category": "Mains", "price": 140},
    )
    assert created_item.status_code == 201
    item_id = created_item.json()["id"]
    assert client.put(f"/menu/items/{item_id}", headers=owner_a_hdr, json={"price": 155}).json()["price"] == 155.0

    draft = client.post(
        "/orders",
        headers=cust1_hdr,
        json={
            "restaurant_id": rest_a_id,
            "delivery_address": "Dorm Old",
            "items": [{"menu_item_id": item_id, "quantity": 1}],
        },
    ).json()
    assert client.patch(
        f"/orders/{draft['id']}",
        headers=cust1_hdr,
        json={"delivery_address": "Dorm New", "notes": "Call outside"},
    ).json()["delivery_address"] == "Dorm New"
    assert client.delete(f"/orders/{draft['id']}", headers=cust1_hdr).status_code == 204

    reset_rate_limit()
    order = client.post(
        "/orders",
        headers=cust1_hdr,
        json={
            "restaurant_id": rest_a_id,
            "delivery_address": "Hostel H4",
            "items": [{"menu_item_id": item_id, "quantity": 2}],
        },
    ).json()
    client.post("/payment", headers=cust1_hdr, json={"order_id": order["id"], "method": "upi"})
    assert client.delete(f"/orders/{order['id']}", headers=cust1_hdr).status_code == 409

    avail = client.get("/deliveries/availability", headers=owner_a_hdr).json()
    assert avail["total"] == 2
    assert avail["items"][0]["is_available"] is True

    client.patch(f"/orders/{order['id']}/status", headers=owner_a_hdr, json={"status": "accepted"})
    reset_rate_limit()
    client.patch(f"/orders/{order['id']}/status", headers=owner_a_hdr, json={"status": "preparing"})
    client.patch(f"/orders/{order['id']}/status", headers=owner_a_hdr, json={"status": "ready"})

    assign_res = client.post(
        "/deliveries/assign",
        headers=owner_a_hdr,
        json={"order_id": order["id"], "delivery_partner_id": str(actors["driver1"].id)},
    )
    assert assign_res.status_code == 200
    assert assign_res.json()["status"] == "assigned"
    assert client.get(f"/deliveries/{order['id']}", headers=driver1_hdr).json()["dropoff_address"] == "Hostel H4"

    reset_rate_limit()
    assert client.patch(
        f"/deliveries/{order['id']}/status",
        headers=driver1_hdr,
        json={"status": "out_for_delivery"},
    ).status_code == 200
    assert client.patch(
        f"/deliveries/{order['id']}/status",
        headers=driver1_hdr,
        json={"status": "delivered"},
    ).status_code == 200

    assert client.post(
        "/review",
        headers=cust1_hdr,
        json={"order_id": order["id"], "rating": 5, "comment": "Super fast delivery!"},
    ).status_code == 201

    recs = client.get("/ai/recommendations?months=2", headers=cust1_hdr)
    assert recs.status_code == 200
    assert recs.json()["total_orders"] == 1

    reset_rate_limit()
    chat = client.post(
        "/ai/chat",
        headers=cust1_hdr,
        json={"messages": [{"role": "user", "content": "What did I order most?"}]},
    )
    assert chat.status_code == 200
    assert "Veg Thali" in chat.json()["reply"]

    assert client.post("/ai/predictions/demand", headers=cust1_hdr, json={}).status_code == 403
    demand = client.post("/ai/predictions/demand", headers=owner_a_hdr, json={})
    assert demand.status_code == 200
    assert demand.json()["historical_orders"] == 1

    assert client.delete(f"/restaurants/{rest_b_id}", headers=cust1_hdr).status_code == 403
    assert client.delete(f"/restaurants/{rest_b_id}", headers=admin_hdr).status_code == 204


def test_consistent_json_error_envelopes_and_openapi_contracts(client, actors):
    cust1_hdr = auth_header(actors["tokens"]["cust1"])

    r401 = client.get("/users/me")
    assert r401.status_code == 401
    assert "message" in r401.json()
    assert "details" in r401.json()
    assert r401.json()["error"]["status"] == 401

    r403 = client.get("/users", headers=cust1_hdr)
    assert r403.status_code == 403
    assert r403.json()["message"] == r403.json()["details"]

    r404 = client.get(f"/restaurants/{uuid.uuid4()}")
    assert r404.status_code == 404
    assert r404.json()["error"]["status"] == 404

    r422 = client.post("/auth/login", json={"email": "not-an-email", "password": ""})
    assert r422.status_code == 422
    assert isinstance(r422.json()["message"], str)
    assert isinstance(r422.json()["details"], list)
    assert r422.json()["error"]["status"] == 422

    root_res = client.get("/")
    assert root_res.status_code == 200
    assert root_res.json()["status"] == "ok"
    assert root_res.json()["health"] == "/health"

    health_res = client.get("/health")
    assert health_res.status_code == 200
    assert health_res.json()["status"] == "ok"

    openapi = client.get("/openapi.json")
    assert openapi.status_code == 200
    assert "/orders" in openapi.json()["paths"]


def test_ai_prompt_types_last_five_summary_hourly_rate_limit_and_placed_address_edit(
    client, actors, reset_rate_limit
):
    rest_a_id = str(actors["rest_a"].id)
    owner_a_hdr = auth_header(actors["tokens"]["owner_a"])
    cust1_hdr = auth_header(actors["tokens"]["cust1"])

    item = client.post(
        f"/restaurants/{rest_a_id}/menu/items",
        headers=owner_a_hdr,
        json={"name": "Poha Bowl", "category": "Breakfast", "price": 60},
    ).json()

    # Create 6 orders for customer1 to verify 'summary' summarizes only the last 5 orders
    order_ids = []
    for i in range(6):
        reset_rate_limit()
        order = client.post(
            "/orders",
            headers=cust1_hdr,
            json={
                "restaurant_id": rest_a_id,
                "delivery_address": f"Hostel Block {i}",
                "items": [{"menu_item_id": item["id"], "quantity": 1}],
            },
        ).json()
        client.post("/payment", headers=cust1_hdr, json={"order_id": order["id"], "method": "upi"})
        order_ids.append(order["id"])

    # Verify customer can update delivery address while order is 'placed'
    placed_order_id = order_ids[-1]
    upd = client.patch(
        f"/orders/{placed_order_id}",
        headers=cust1_hdr,
        json={"delivery_address": "Updated Hostel Room 404"},
    )
    assert upd.status_code == 200
    assert upd.json()["delivery_address"] == "Updated Hostel Room 404"

    # Once owner accepts, customer can no longer change delivery address
    client.patch(f"/orders/{placed_order_id}/status", headers=owner_a_hdr, json={"status": "accepted"})
    assert client.patch(
        f"/orders/{placed_order_id}",
        headers=cust1_hdr,
        json={"delivery_address": "Too Late Room"},
    ).status_code == 409

    reset_rate_limit()
    # Invalid prompt_type must fail validation
    assert client.post(
        "/ai/insights",
        headers=cust1_hdr,
        json={"prompt_type": "invalid_type"},
    ).status_code == 422

    # Summary prompt_type summarizes last 5 orders (total_orders == 5 out of 6)
    summary_resp = client.post(
        "/ai/summary",
        headers=cust1_hdr,
        json={"prompt_type": "summary", "order_limit": 5},
    )
    assert summary_resp.status_code == 200
    assert summary_resp.json()["prompt_type"] == "summary"
    assert summary_resp.json()["total_orders"] == 5

    # Insights prompt_type returns full timeframe insights (6 orders)
    insights_resp = client.post(
        "/ai/insights",
        headers=cust1_hdr,
        json={"prompt_type": "insights", "months": 2},
    )
    assert insights_resp.status_code == 200
    assert insights_resp.json()["prompt_type"] == "insights"
    assert insights_resp.json()["total_orders"] == 6

    # Hourly AI rate limit = 10 requests/hour/customer (2 already used above -> 8 more succeed, 11th returns 429)
    for _ in range(8):
        reset_rate_limit()
        r = client.post("/ai/insights", headers=cust1_hdr, json={"prompt_type": "insights"})
        assert r.status_code == 200

    reset_rate_limit()
    blocked = client.post("/ai/insights", headers=cust1_hdr, json={"prompt_type": "insights"})
    assert blocked.status_code == 429
    assert "10 requests per hour" in blocked.json()["message"]


def test_deployment_entrypoint_and_cors_origin_aliases():
    from app.core.config import Settings
    from main import app as root_app

    assert root_app.title == "CampusBite API"

    single_origin = Settings(CORS_ORIGIN="https://campusbite-web.vercel.app/")
    assert single_origin.get_cors_origins() == ["https://campusbite-web.vercel.app"]

    multi_origins = Settings(CORS_ORIGINS="https://a.vercel.app/, http://localhost:3000")
    assert multi_origins.get_cors_origins() == [
        "https://a.vercel.app",
        "http://localhost:3000",
    ]


