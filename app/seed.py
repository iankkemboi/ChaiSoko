"""Seed script to create initial admin user and tables."""
from app.database import engine, SessionLocal, Base
from app.models import *  # noqa: F401, F403
from app.auth import hash_password
from app.models.user import User


def seed():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    existing = db.query(User).filter(User.email == "admin@chaisoko.com").first()
    if not existing:
        admin = User(
            name="Admin",
            email="admin@chaisoko.com",
            password_hash=hash_password("chaisoko2024"),
            role="team_lead",
        )
        db.add(admin)
        db.commit()
        print("Created admin user: admin@chaisoko.com / chaisoko2024")
    else:
        print("Admin user already exists")

    db.close()


if __name__ == "__main__":
    seed()
