"""Seed synthetic identities. All accounts receive a user-supplied demo password."""

import argparse
import asyncio
import getpass

from argon2 import PasswordHasher
from sqlalchemy import text

from .config import Settings
from .database import connect

ACCOUNTS = {
    "Synthetic Insurance": [
        ("alice@example.test", "user"),
        ("bob@example.test", "user"),
        ("admin@example.test", "admin"),
    ],
    "Isolated Insurance": [("isolated@example.test", "user")],
}


async def seed(password: str):
    engine = connect(Settings().database_url.get_secret_value())
    try:
        async with engine.begin() as conn:
            for name, members in ACCOUNTS.items():
                tenant_id = await conn.scalar(text("""
                    INSERT INTO tenants (name) VALUES (:name)
                    ON CONFLICT (name) DO UPDATE SET name = excluded.name RETURNING id
                """), {"name": name})
                for email, role in members:
                    await conn.execute(text("""
                        INSERT INTO users (tenant_id, email, role, password_hash)
                        VALUES (:tenant, :email, :role, :hash) ON CONFLICT (email) DO NOTHING
                    """), {"tenant": tenant_id, "email": email, "role": role,
                           "hash": PasswordHasher().hash(password)})
                if name == "Synthetic Insurance":
                    await conn.execute(text("""
                        INSERT INTO groups (tenant_id, name) VALUES (:tenant, 'Claims')
                        ON CONFLICT (tenant_id, name) DO NOTHING
                    """), {"tenant": tenant_id})
                    await conn.execute(text("""
                        INSERT INTO group_members (tenant_id, group_id, user_id)
                        SELECT g.tenant_id, g.id, u.id FROM groups g
                        JOIN users u ON u.tenant_id = g.tenant_id
                        WHERE g.tenant_id = :tenant AND g.name = 'Claims'
                        AND u.email = 'bob@example.test'
                        ON CONFLICT DO NOTHING
                    """), {"tenant": tenant_id})
    finally:
        await engine.dispose()


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    password = getpass.getpass("Synthetic demo account password: ")
    if len(password) < 12:
        raise SystemExit("Use at least 12 characters.")
    asyncio.run(seed(password))


if __name__ == "__main__":
    main()
