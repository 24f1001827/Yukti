from sqlalchemy import Column, Integer, Float, String, DateTime, JSON, ForeignKey, Boolean, Text, Index, UniqueConstraint
from sqlalchemy.orm import declarative_base
from datetime import datetime

Base = declarative_base()


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    name = Column(String, nullable=False)
    phone = Column(String, nullable=True)
    profile_picture = Column(String, nullable=True)
    auth_provider = Column(String, default="local")
    hashed_password = Column(String, nullable=True)
    is_admin = Column(Boolean, default=False, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    role = Column(String, default="owner", nullable=False)  # admin | owner | employee
    workspace_owner_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    reference_data_path = Column(String, nullable=True)
    optimization_objective = Column(String, default="revenue", nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("user_id", "product_id", name="uq_user_product"),
        Index("ix_products_user_id", "user_id"),
    )
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    product_id = Column(String, nullable=False)
    product_name = Column(String, nullable=False)
    category = Column(String, nullable=True)
    base_price = Column(Float, nullable=True)
    cost = Column(Float, nullable=True)
    min_price = Column(Float, nullable=True)
    max_price = Column(Float, nullable=True)
    stock_on_hand = Column(Integer, nullable=True, default=0)
    lead_time_days = Column(Integer, nullable=False, default=7)
    service_level = Column(Float, nullable=False, default=0.95)
    holding_cost_per_unit = Column(Float, nullable=True)
    reorder_cost = Column(Float, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        Index("ix_orders_user_date", "user_id", "date"),
        Index("ix_orders_user_time", "user_id", "order_time"),
    )
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    order_id = Column(String, unique=True, index=True, nullable=False)
    customer_name = Column(String, nullable=True)
    customer_phone = Column(String, nullable=True, index=True)
    customer_email = Column(String, nullable=True)
    order_time = Column(DateTime, nullable=False)
    date = Column(String, nullable=False)
    channel = Column(String, nullable=True)
    is_promotion = Column(Boolean, default=False)
    notes = Column(Text, nullable=True)
    total_revenue = Column(Float, nullable=True)
    total_cost = Column(Float, nullable=True)
    total_profit = Column(Float, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class OrderLineItem(Base):
    __tablename__ = "order_line_items"
    __table_args__ = (
        Index("ix_line_items_user_product", "user_id", "product_id"),
        Index("ix_line_items_order_id", "order_id"),
    )
    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(String, ForeignKey("orders.order_id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    product_id = Column(String, nullable=False)
    quantity = Column(Integer, nullable=False, default=1)
    unit_price = Column(Float, nullable=False)
    unit_cost = Column(Float, nullable=True)
    inventory_level = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class BusinessCalendar(Base):
    __tablename__ = "business_calendar"
    __table_args__ = (
        UniqueConstraint("user_id", "date", name="uq_user_calendar_date"),
    )
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    date = Column(String, nullable=False)
    is_closed = Column(Boolean, default=False)
    is_holiday = Column(Boolean, default=False)
    is_festival = Column(Boolean, default=False)
    note = Column(String, nullable=True)


class TrainingJob(Base):
    __tablename__ = "training_jobs"
    __table_args__ = (
        Index("ix_training_jobs_user_created", "user_id", "created_at"),
    )
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    unique_id = Column(String, unique=True, index=True, nullable=False)
    status = Column(String, default="pending")
    trigger = Column(String, default="manual")
    training_record_count = Column(Integer, nullable=True)
    mlflow_run_id = Column(String, nullable=True)
    model_name = Column(String, nullable=True)
    metrics = Column(JSON, nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Prediction(Base):
    __tablename__ = "predictions"
    __table_args__ = (
        Index("ix_predictions_user_created", "user_id", "created_at"),
        Index("ix_predictions_job_id", "training_job_id"),
    )
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    training_job_id = Column(String, nullable=False)
    optimal_price = Column(Float)
    predicted_demand = Column(Float)
    expected_revenue = Column(Float)
    price_demand_curve = Column(JSON)
    product_results = Column(JSON, nullable=True)
    demand_forecast = Column(JSON, nullable=True)
    inventory_recommendations = Column(JSON, nullable=True)
    model_summary = Column(JSON, nullable=True)
    optimization_objective = Column(String, default="revenue")
    created_at = Column(DateTime, default=datetime.utcnow)


class DailyEvaluation(Base):
    __tablename__ = "daily_evaluations"
    __table_args__ = (
        Index("ix_daily_eval_user_date", "user_id", "date"),
    )
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    date = Column(String, nullable=False)
    training_job_id = Column(String, nullable=False)
    predicted_units = Column(Float, nullable=True)
    actual_units = Column(Float, nullable=True)
    error = Column(Float, nullable=True)
    skipped = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class WorkspaceHealth(Base):
    __tablename__ = "workspace_health"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
    should_retrain = Column(Boolean, default=False)
    triggers = Column(JSON, nullable=True)
    details = Column(JSON, nullable=True)
    checked_at = Column(DateTime, default=datetime.utcnow)


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_user_created", "user_id", "created_at"),
        Index("ix_notifications_user_read", "user_id", "is_read"),
    )
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    product_id = Column(String, nullable=True)
    type = Column(String, nullable=False)  # stockout_risk, reorder_now, ab_test_winner, training_complete
    severity = Column(String, default="warning", nullable=False)  # critical, warning, info
    title = Column(String, nullable=False)
    message = Column(Text, nullable=False)
    extra_data = Column(JSON, nullable=True)
    is_read = Column(Boolean, default=False, nullable=False)
    email_sent = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class ABTest(Base):
    __tablename__ = "ab_tests"
    __table_args__ = (
        Index("ix_ab_tests_user_status", "user_id", "status"),
        Index("ix_ab_tests_user_product", "user_id", "product_id"),
    )
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    product_id = Column(String, nullable=False)
    name = Column(String, nullable=False)
    variant_a_price = Column(Float, nullable=False)
    variant_b_price = Column(Float, nullable=False)
    active_variant = Column(String, default="A", nullable=False)  # A or B
    status = Column(String, default="running", nullable=False)  # draft, running, completed, cancelled
    start_date = Column(String, nullable=False)
    end_date = Column(String, nullable=True)
    target_metric = Column(String, default="revenue", nullable=False)  # revenue, profit, units
    winner = Column(String, nullable=True)  # A, B, inconclusive
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ReportSchedule(Base):
    __tablename__ = "report_schedules"
    __table_args__ = (
        Index("ix_report_schedules_user_active", "user_id", "is_active"),
    )
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    name = Column(String, nullable=False)
    frequency = Column(String, default="weekly", nullable=False)  # daily, weekly, monthly
    day_of_week = Column(Integer, nullable=True)  # 0=Mon..6=Sun
    day_of_month = Column(Integer, nullable=True)  # 1..28
    send_time = Column(String, default="09:00", nullable=False)  # HH:MM
    timezone = Column(String, default="Asia/Kolkata", nullable=False)
    recipients = Column(JSON, nullable=False)
    sections = Column(JSON, nullable=False)
    attach_pdf = Column(Boolean, default=True, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    unsubscribe_token = Column(String, unique=True, index=True, nullable=False)
    last_run_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ReportRun(Base):
    __tablename__ = "report_runs"
    __table_args__ = (
        UniqueConstraint("schedule_id", "period_end", name="uq_schedule_period_end"),
        Index("ix_report_runs_user_created", "user_id", "created_at"),
    )
    id = Column(Integer, primary_key=True, index=True)
    schedule_id = Column(Integer, ForeignKey("report_schedules.id", ondelete="CASCADE"), nullable=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    period_start = Column(String, nullable=False)
    period_end = Column(String, nullable=False)
    trigger = Column(String, default="manual", nullable=False)  # scheduled, manual, chat
    status = Column(String, default="sent", nullable=False)  # sent, failed
    recipients = Column(JSON, nullable=False)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class ImportProfile(Base):
    __tablename__ = "import_profiles"
    __table_args__ = (
        UniqueConstraint("user_id", "signature", name="uq_user_import_signature"),
        Index("ix_import_profiles_user_id", "user_id"),
    )
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    signature = Column(String, nullable=False)
    source_hint = Column(String, nullable=True)
    mapping = Column(JSON, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
