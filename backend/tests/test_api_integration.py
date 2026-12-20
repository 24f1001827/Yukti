import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta

from fastapi.testclient import TestClient

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

_TMP_DIR = tempfile.mkdtemp(prefix="pricing_test_")
os.environ["DATABASE_URL"] = f"sqlite:///{os.path.join(_TMP_DIR, 'test.db')}"
os.environ["SECRET_KEY"] = "integration-test-secret-key-at-least-32-chars"
os.environ["DATA_DIR"] = _TMP_DIR
os.environ["ALLOW_REGISTRATION"] = "true"
os.environ["MIN_RECORDS_TO_TRAIN"] = "20"
os.environ["INITIAL_ADMIN_EMAIL"] = "admin@test.local"
os.environ["INITIAL_ADMIN_PASSWORD"] = "StrongAdminPass123!"
os.environ["RUN_SCHEDULER"] = "false"
os.environ["MLFLOW_TRACKING_URI"] = ""
os.environ["GROQ_API_KEY"] = ""

from main import app  # noqa: E402


class APIIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client_cm = TestClient(app)
        cls.client = cls.client_cm.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client_cm.__exit__(None, None, None)

    def test_end_to_end_pricing_and_inventory_workflow(self):
        # 1. Health check
        r = self.client.get("/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "ok")

        # 2. Login as bootstrapped admin
        r = self.client.post("/auth/login", json={
            "email": "admin@test.local",
            "password": "StrongAdminPass123!",
        })
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["is_admin"])

        # 3. Create products with guardrails & low stock to verify inventory alerts
        p1 = self.client.post("/products/", json={
            "product_id": "P001",
            "product_name": "Espresso Beans",
            "category": "Coffee",
            "base_price": 25.0,
            "cost": 10.0,
            "min_price": 15.0,
            "max_price": 45.0,
            "stock_on_hand": 15,
            "lead_time_days": 7,
            "service_level": 0.95,
        })
        self.assertEqual(p1.status_code, 200)

        # Price bound validation rejects min_price > max_price
        bad_p = self.client.post("/products/", json={
            "product_id": "BAD",
            "product_name": "Invalid",
            "min_price": 50.0,
            "max_price": 20.0,
        })
        self.assertEqual(bad_p.status_code, 422)

        # 4. Seed 24 daily orders across varied prices
        start = datetime(2025, 2, 1)
        prices = [18.0, 22.0, 25.0, 30.0, 35.0, 40.0]
        for i in range(24):
            price = prices[i % len(prices)]
            qty = max(1, int(round(32 - 0.55 * price)))
            dt = (start + timedelta(days=i)).isoformat()
            res = self.client.post("/orders/", json={
                "customer_name": f"Customer {i}",
                "customer_email": f"cust{i}@example.com",
                "order_time": dt,
                "channel": "online",
                "is_promotion": price < 24.0,
                "line_items": [{"product_id": "P001", "quantity": qty, "unit_price": price}],
            })
            self.assertEqual(res.status_code, 200)

        # Reject invalid negative quantity
        bad_order = self.client.post("/orders/", json={
            "line_items": [{"product_id": "P001", "quantity": -2, "unit_price": 20.0}],
        })
        self.assertEqual(bad_order.status_code, 422)

        # 5. Summary & Calendar
        summary = self.client.get("/orders/summary")
        self.assertEqual(summary.status_code, 200)
        self.assertEqual(summary.json()["total_orders"], 24)

        cal = self.client.post("/orders/calendar", json={
            "date": "2025-12-25",
            "is_closed": True,
            "is_holiday": True,
            "note": "Holiday",
        })
        self.assertEqual(cal.status_code, 200)

        # 6. Train model (runs in TestClient background task synchronously)
        train_res = self.client.post("/training/start")
        self.assertEqual(train_res.status_code, 200)
        unique_id = train_res.json()["unique_id"]

        status_res = self.client.get(f"/training/status/{unique_id}")
        self.assertEqual(status_res.status_code, 200)
        self.assertEqual(status_res.json()["status"], "completed")

        # 7. Predictions & Inventory Summary
        pred_res = self.client.get(f"/predictions/{unique_id}")
        self.assertEqual(pred_res.status_code, 200)
        pred_data = pred_res.json()
        self.assertTrue(len(pred_data["product_results"]) == 1)
        opt_price = pred_data["product_results"][0]["optimal_price"]
        self.assertGreaterEqual(opt_price, 15.0)
        self.assertLessEqual(opt_price, 45.0)
        self.assertTrue(len(pred_data["inventory_recommendations"]) == 1)

        inv_res = self.client.get("/products/inventory-summary")
        self.assertEqual(inv_res.status_code, 200)
        self.assertTrue(inv_res.json()["has_forecast"])
        inv_item = inv_res.json()["items"][0]
        self.assertIn(inv_item["stock_status"], ["stockout_risk", "reorder_now", "healthy", "overstock"])

        # 8. Restock & Apply Price
        restock = self.client.post("/products/P001/restock", json={"quantity": 200})
        self.assertEqual(restock.status_code, 200)
        self.assertGreaterEqual(restock.json()["stock_on_hand"], 200)

        apply_p = self.client.post("/products/P001/apply-price", json={"price": opt_price})
        self.assertEqual(apply_p.status_code, 200)
        self.assertEqual(apply_p.json()["base_price"], round(opt_price, 2))

        # 9. Chat endpoint works even without external LLM key (and returns new envelope)
        chat_res = self.client.post(f"/predictions/chat/{unique_id}", json={"message": "What is my total revenue and sales?", "history": []})
        self.assertEqual(chat_res.status_code, 200)
        chat_body = chat_res.json()
        self.assertIn("response", chat_body)
        self.assertIn("proposals", chat_body)
        self.assertIn("charts", chat_body)
        self.assertIn("revenue", chat_body["response"].lower())

        # 10. Stockout / Reorder Notifications
        notif_res = self.client.get("/notifications/")
        self.assertEqual(notif_res.status_code, 200)
        notif_data = notif_res.json()
        self.assertGreaterEqual(len(notif_data["items"]), 1)
        first_notif_id = notif_data["items"][0]["id"]
        read_res = self.client.post(f"/notifications/{first_notif_id}/read")
        self.assertEqual(read_res.status_code, 200)
        self.assertTrue(read_res.json()["is_read"])

        # 11. A/B Price Testing Tracker
        ab_create = self.client.post("/ab-tests/", json={
            "product_id": "P001",
            "name": "Espresso Price Experiment",
            "variant_a_price": 22.0,
            "variant_b_price": 35.0,
            "start_date": "2025-02-01",
            "target_metric": "revenue",
        })
        self.assertEqual(ab_create.status_code, 200)
        ab_data = ab_create.json()
        self.assertGreater(ab_data["variant_a"]["orders"], 0)
        self.assertGreater(ab_data["variant_b"]["orders"], 0)
        test_id = ab_data["id"]

        ab_switch = self.client.post(f"/ab-tests/{test_id}/switch-variant", json={"active_variant": "B", "apply_price_to_product": True})
        self.assertEqual(ab_switch.status_code, 200)
        self.assertEqual(ab_switch.json()["active_variant"], "B")

        ab_complete = self.client.post(f"/ab-tests/{test_id}/complete", json={"apply_winner_price": True})
        self.assertEqual(ab_complete.status_code, 200)
        self.assertEqual(ab_complete.json()["status"], "completed")
        self.assertIn(ab_complete.json()["winner"], ["A", "B", "inconclusive"])

        # 12. External Job Queue Status
        queue_res = self.client.get("/training/queue-status")
        self.assertEqual(queue_res.status_code, 200)
        self.assertEqual(queue_res.json()["backend"], "inline")

        # 13. Reports Pipeline: preview, PDF export, schedule CRUD, send-now
        preview_res = self.client.get("/reports/preview", params={"period_start": "2025-02-01", "period_end": "2025-03-01"})
        self.assertEqual(preview_res.status_code, 200)
        preview_data = preview_res.json()
        self.assertTrue(preview_data["has_data"])
        self.assertIn("kpis", preview_data)
        self.assertGreater(preview_data["kpis"]["revenue"], 0)

        pdf_res = self.client.get("/reports/preview/pdf", params={"period_start": "2025-02-01", "period_end": "2025-03-01"})
        self.assertEqual(pdf_res.status_code, 200)
        self.assertEqual(pdf_res.headers["content-type"], "application/pdf")
        self.assertTrue(pdf_res.content.startswith(b"%PDF"))

        sched_res = self.client.post("/reports/schedules", json={
            "name": "Weekly Digest",
            "frequency": "weekly",
            "day_of_week": 0,
            "send_time": "09:00",
            "timezone": "Asia/Kolkata",
            "recipients": ["owner@example.com"],
            "sections": ["kpis", "top_products", "inventory"],
            "attach_pdf": True,
        })
        self.assertEqual(sched_res.status_code, 200)
        sched_id = sched_res.json()["id"]

        list_sched = self.client.get("/reports/schedules")
        self.assertEqual(list_sched.status_code, 200)
        self.assertTrue(any(s["id"] == sched_id for s in list_sched.json()["schedules"]))

        send_res = self.client.post("/reports/send-now", json={
            "schedule_id": sched_id,
            "period_start": "2025-02-01",
            "period_end": "2025-03-01",
        })
        self.assertEqual(send_res.status_code, 200)
        self.assertIn(send_res.json()["status"], ["sent", "failed"])

        del_sched = self.client.delete(f"/reports/schedules/{sched_id}")
        self.assertEqual(del_sched.status_code, 200)

        # 14. RBAC: Owner creates Employee, Employee shares workspace with redacted cost/profit & restricted actions
        emp_res = self.client.post("/team/employees", json={
            "name": "Warehouse Staff",
            "email": "staff@example.com",
            "password": "StaffPassword123",
        })
        self.assertEqual(emp_res.status_code, 201)
        emp_id = emp_res.json()["id"]
        self.assertEqual(emp_res.json()["role"], "employee")

        # Log in as employee using a separate TestClient session
        emp_client = TestClient(app)
        emp_login = emp_client.post("/auth/login", json={"email": "staff@example.com", "password": "StaffPassword123"})
        self.assertEqual(emp_login.status_code, 200)
        self.assertEqual(emp_login.json()["role"], "employee")

        # Employee sees owner's products & orders, but cost/profit are redacted
        emp_prods = emp_client.get("/products/")
        self.assertEqual(emp_prods.status_code, 200)
        self.assertEqual(len(emp_prods.json()), 1)
        self.assertIsNone(emp_prods.json()[0]["cost"])

        emp_summary = emp_client.get("/orders/summary")
        self.assertEqual(emp_summary.status_code, 200)
        self.assertGreater(emp_summary.json()["total_revenue"], 0)
        self.assertIsNone(emp_summary.json()["total_profit"])

        emp_report = emp_client.get("/reports/preview", params={"period_start": "2025-02-01", "period_end": "2025-03-01"})
        self.assertEqual(emp_report.status_code, 200)
        self.assertIsNone(emp_report.json()["kpis"]["profit"])

        # Employee CAN restock & use restricted AI chat
        emp_restock = emp_client.post("/products/P001/restock", json={"quantity": 10})
        self.assertEqual(emp_restock.status_code, 200)
        self.assertIsNone(emp_restock.json()["cost"])

        emp_chat_profit = emp_client.post(f"/predictions/chat/{unique_id}", json={"message": "What is my profit?", "history": []})
        self.assertEqual(emp_chat_profit.status_code, 200)
        self.assertIn("restricted", emp_chat_profit.json()["response"].lower())

        emp_chat_sales = emp_client.post(f"/predictions/chat/{unique_id}", json={"message": "What is my total revenue?", "history": []})
        self.assertEqual(emp_chat_sales.status_code, 200)
        self.assertIn("revenue", emp_chat_sales.json()["response"].lower())
        self.assertNotIn("profit", emp_chat_sales.json()["response"].lower())

        # Employee is BLOCKED (403) from pricing, training, A/B tests, schedules, team, and confirm-action
        self.assertEqual(emp_client.post("/products/P001/apply-price", json={"price": 25.0}).status_code, 403)
        self.assertEqual(emp_client.post("/training/start").status_code, 403)
        self.assertEqual(emp_client.get("/team/employees").status_code, 403)
        self.assertEqual(emp_client.get("/reports/schedules").status_code, 403)
        self.assertEqual(
            emp_client.post("/predictions/chat/confirm-action", json={"action_type": "apply_price", "params": {"product_id": "P001", "price": 25.0}}).status_code,
            403,
        )

        # 15. Owner resets employee password + Self-service Forgot / Reset Password flow
        pw_reset_emp = self.client.put(
            f"/team/employees/{emp_id}/password",
            json={"new_password": "UpdatedStaffPassword456"},
        )
        self.assertEqual(pw_reset_emp.status_code, 200)
        self.assertEqual(
            emp_client.post("/auth/login", json={"email": "staff@example.com", "password": "StaffPassword123"}).status_code,
            401,
        )
        self.assertEqual(
            emp_client.post("/auth/login", json={"email": "staff@example.com", "password": "UpdatedStaffPassword456"}).status_code,
            200,
        )

        # Anti-enumeration forgot-password endpoint
        anon_client = TestClient(app)
        fg_unknown = anon_client.post("/auth/forgot-password", json={"email": "nobody@example.com"})
        self.assertEqual(fg_unknown.status_code, 200)
        fg_known = anon_client.post("/auth/forgot-password", json={"email": "staff@example.com"})
        self.assertEqual(fg_known.status_code, 200)
        self.assertEqual(fg_unknown.json()["message"], fg_known.json()["message"])

        # Single-use reset token verification, token-confusion rejection, and replay protection
        from api.auth import create_password_reset_token
        from core.database import SessionLocal as TestSessionLocal
        from core.database_models import User as DbUser

        db_check = TestSessionLocal()
        try:
            staff_obj = db_check.query(DbUser).filter(DbUser.id == emp_id).first()
            reset_token = create_password_reset_token(staff_obj)
        finally:
            db_check.close()

        # Reset token must NOT be accepted as a session Bearer token
        self.assertEqual(
            anon_client.get("/auth/me", headers={"Authorization": f"Bearer {reset_token}"}).status_code,
            401,
        )

        verify_res = anon_client.get("/auth/reset-password/verify", params={"token": reset_token})
        self.assertEqual(verify_res.status_code, 200)
        self.assertTrue(verify_res.json()["valid"])
        self.assertIn("@example.com", verify_res.json()["email"])

        do_reset = anon_client.post(
            "/auth/reset-password",
            json={"token": reset_token, "new_password": "SelfResetPassword789"},
        )
        self.assertEqual(do_reset.status_code, 200)
        self.assertEqual(do_reset.json()["email"], "staff@example.com")

        # Replaying the exact same reset token must fail (400)
        replay_res = anon_client.post(
            "/auth/reset-password",
            json={"token": reset_token, "new_password": "AnotherPassword000"},
        )
        self.assertEqual(replay_res.status_code, 400)

        # Owner removes employee
        del_emp = self.client.delete(f"/team/employees/{emp_id}")
        self.assertEqual(del_emp.status_code, 200)

        # 16. Platform Admin Console (/admin/*): overview, demo-seeded provisioning, suspension, RBAC guard, and delete
        ov_res = self.client.get("/admin/overview")
        self.assertEqual(ov_res.status_code, 200)
        self.assertGreaterEqual(ov_res.json()["kpis"]["total_workspaces"], 1)

        prov_res = self.client.post(
            "/admin/workspaces",
            json={
                "name": "Pilot Roasters",
                "email": "pilot@roasters.test",
                "password": "PilotPassword123!",
                "role": "owner",
                "seed_demo": True,
            },
        )
        self.assertEqual(prov_res.status_code, 201)
        pilot_id = prov_res.json()["id"]
        self.assertEqual(prov_res.json()["seeded"]["products_seeded"], 4)
        self.assertGreater(prov_res.json()["seeded"]["orders_seeded"], 30)

        # Non-admin owner is strictly blocked (403) from /admin/*
        owner_client = TestClient(app)
        self.assertEqual(
            owner_client.post("/auth/login", json={"email": "pilot@roasters.test", "password": "PilotPassword123!"}).status_code,
            200,
        )
        self.assertEqual(owner_client.get("/admin/overview").status_code, 403)
        self.assertEqual(owner_client.get("/admin/workspaces").status_code, 403)

        # Suspend workspace -> owner session and new logins are immediately blocked (403)
        susp_res = self.client.patch(f"/admin/users/{pilot_id}", json={"is_active": False})
        self.assertEqual(susp_res.status_code, 200)
        self.assertFalse(susp_res.json()["is_active"])
        self.assertEqual(owner_client.get("/products/").status_code, 403)
        self.assertEqual(
            TestClient(app).post("/auth/login", json={"email": "pilot@roasters.test", "password": "PilotPassword123!"}).status_code,
            403,
        )

        # Reactivate -> works again, then clean cascade delete
        react_res = self.client.patch(f"/admin/users/{pilot_id}", json={"is_active": True})
        self.assertEqual(react_res.status_code, 200)
        self.assertEqual(owner_client.get("/products/").status_code, 200)

        jobs_admin = self.client.get("/admin/jobs")
        self.assertEqual(jobs_admin.status_code, 200)
        self.assertGreaterEqual(len(jobs_admin.json()["jobs"]), 1)

        del_ws = self.client.delete(f"/admin/workspaces/{pilot_id}")
        self.assertEqual(del_ws.status_code, 200)

        # 17. Observability: X-Request-ID propagation, /admin/observability APM + AI telemetry, and /metrics Prometheus feed
        custom_req = self.client.get("/health", headers={"X-Request-ID": "test-req-9876"})
        self.assertEqual(custom_req.status_code, 200)
        self.assertEqual(custom_req.headers.get("X-Request-ID"), "test-req-9876")
        self.assertIsNotNone(custom_req.headers.get("X-Response-Time-Ms"))

        obs_res = self.client.get("/admin/observability")
        self.assertEqual(obs_res.status_code, 200)
        obs_body = obs_res.json()
        self.assertGreater(obs_body["http"]["total_requests"], 20)
        self.assertGreaterEqual(obs_body["ai_advisor"]["total_queries"], 2)
        self.assertTrue(any(rt["route"] == "/health" for rt in obs_body["top_routes"]))

        # Unauthenticated /metrics must reject (401); Admin session gets Prometheus exposition text
        self.assertEqual(TestClient(app).get("/metrics").status_code, 401)
        prom_res = self.client.get("/metrics")
        self.assertEqual(prom_res.status_code, 200)
        self.assertIn("yukti_http_requests_total", prom_res.text)
        self.assertIn("yukti_ai_chat_queries_total", prom_res.text)


if __name__ == "__main__":
    unittest.main()
