"""
Database initialization
"""
from app.db.base import Base
from app.db.session import engine, SessionLocal
from app.models.fund import Fund  # noqa: F401
from app.models.transaction import CapitalCall, Distribution, Adjustment  # noqa: F401
from app.models.document import Document  # noqa: F401
from app.models.user import User  # noqa: F401


def init_db():
    """Initialize database tables"""
    Base.metadata.create_all(bind=engine)
    print("Database tables created successfully!")

    # Seed default fund if not exists
    seed_default_fund()


def seed_default_fund():
    """Create default fund if it doesn't exist"""
    db = SessionLocal()
    try:
        # Check if any funds exist
        existing_fund = db.query(Fund).first()

        if not existing_fund:
            # Create default fund
            default_fund = Fund(
                id=1,
                name="Default Fund",
                gp_name="General Partner",
                fund_type="Private Equity",
                vintage_year=2024
            )
            db.add(default_fund)
            db.commit()
            print("✓ Default fund created (id=1)")
        else:
            print("✓ Funds already exist, skipping seed")
    except Exception as e:
        print(f"⚠ Error seeding default fund: {e}")
        db.rollback()
    finally:
        db.close()


if __name__ == "__main__":
    init_db()
