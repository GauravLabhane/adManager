"""
Seed dummy clients for local testing.
Run from backend dir: python scripts/seed_clients.py
"""
import sys
from pathlib import Path

# Ensure backend root is on path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db.session import SessionLocal
from app.db.models import Client


DUMMY_CLIENTS = [
    {"name": "Acme Corp", "email": "acme@example.com"},
    {"name": "Beta LLC", "email": "beta@example.com"},
    {"name": "Gamma Inc", "email": "gamma@example.com"},
]


def seed() -> None:
    db = SessionLocal()
    try:
        existing = db.query(Client).count()
        if existing > 0:
            print(f"Found {existing} existing client(s). Adding only if none match.")
        for data in DUMMY_CLIENTS:
            if db.query(Client).filter(Client.email == data["email"]).first():
                print(f"Skip (exists): {data['email']}")
                continue
            client = Client(name=data["name"], email=data["email"])
            db.add(client)
            print(f"Created: {data['name']} <{data['email']}>")
        db.commit()
        total = db.query(Client).count()
        print(f"Total clients: {total}")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
