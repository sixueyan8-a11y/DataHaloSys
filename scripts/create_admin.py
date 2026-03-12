"""CLI script to create an admin user."""
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import Base, engine, SessionLocal
from app.models import AdminUser  # noqa: F401
from app.services.admin_service import create_admin_user


def main():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        username = input("Admin username: ").strip()
        if not username:
            print("Error: username cannot be empty.")
            sys.exit(1)

        existing = db.query(AdminUser).filter(AdminUser.username == username).first()
        if existing:
            print(f"Error: admin user '{username}' already exists.")
            sys.exit(1)

        password = getpass.getpass("Admin password: ")
        if len(password) < 8:
            print("Error: password must be at least 8 characters.")
            sys.exit(1)
        confirm = getpass.getpass("Confirm password: ")
        if password != confirm:
            print("Error: passwords do not match.")
            sys.exit(1)

        user = create_admin_user(db, username, password)
        print(f"Admin user '{user.username}' created successfully (ID: {user.id}).")
    finally:
        db.close()


if __name__ == "__main__":
    main()
