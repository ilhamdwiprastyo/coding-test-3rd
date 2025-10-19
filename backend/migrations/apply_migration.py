"""
Apply database migration script.

Usage:
    python backend/migrations/apply_migration.py
"""
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db.session import SessionLocal


def apply_migration(migration_file: str):
    """Apply SQL migration from file."""
    db = SessionLocal()

    try:
        # Read migration file
        with open(migration_file, 'r') as f:
            sql = f.read()

        # Split into individual statements
        statements = [s.strip() for s in sql.split(';') if s.strip() and not s.strip().startswith('--')]

        print(f"Applying migration: {migration_file}")
        print(f"Found {len(statements)} statements to execute\n")

        # Execute each statement
        for idx, statement in enumerate(statements, 1):
            # Skip comments
            if statement.startswith('COMMENT'):
                # PostgreSQL comment syntax
                db.execute(text(statement))
            else:
                db.execute(text(statement))

            print(f"✓ Statement {idx}/{len(statements)} executed")

        db.commit()
        print(f"\n✓ Migration applied successfully!")

    except Exception as e:
        db.rollback()
        print(f"\n✗ Migration failed: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    migration_file = os.path.join(
        os.path.dirname(__file__),
        "001_add_document_granular_status.sql"
    )

    if not os.path.exists(migration_file):
        print(f"Migration file not found: {migration_file}")
        sys.exit(1)

    apply_migration(migration_file)
