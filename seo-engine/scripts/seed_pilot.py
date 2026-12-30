"""Idempotently seed the pilot agency, client, and website into persistent MySQL.

Usage:
  DATABASE_URL="mysql+pymysql://USER:PASS@HOST:3306/DB" .venv/bin/python scripts/seed_pilot.py
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.agency import Agency
from app.models.client import Client, Website


def seed() -> None:
    owner_email = os.getenv("PILOT_OWNER_EMAIL", "bizyrotech@gmail.com")
    with SessionLocal() as db:
        agency = db.execute(
            select(Agency).where(Agency.external_id == "bizyro-agency")
        ).scalar_one_or_none()
        if agency is None:
            agency = Agency(
                external_id="bizyro-agency",
                name="Bizyro Technologies Agency",
                owner_email=owner_email,
                is_active=True,
            )
            db.add(agency)
            db.flush()
            print(f"CREATED agency id={agency.id} ({agency.name})")
        else:
            print(f"EXISTS  agency id={agency.id} ({agency.name})")

        client = db.execute(
            select(Client).where(Client.external_id == "bizyro-technologies")
        ).scalar_one_or_none()
        if client is None:
            client = Client(
                agency_id=agency.id,
                external_id="bizyro-technologies",
                name="Bizyro Technologies Pvt. Ltd.",
                email=owner_email,
                is_active=True,
            )
            db.add(client)
            db.flush()
            print(f"CREATED client id={client.id} ({client.name})")
        else:
            print(f"EXISTS  client id={client.id} ({client.name})")

        website = db.execute(
            select(Website).where(Website.external_id == "bizyrotech-com")
        ).scalar_one_or_none()
        if website is None:
            website = Website(
                agency_id=agency.id,
                client_id=client.id,
                external_id="bizyrotech-com",
                domain="bizyrotech.com",
                is_active=True,
            )
            db.add(website)
            db.flush()
            print(f"CREATED website id={website.id} ({website.domain})")
        else:
            print(f"EXISTS  website id={website.id} ({website.domain})")

        db.commit()
        print("Pilot seed complete.")


if __name__ == "__main__":
    seed()
