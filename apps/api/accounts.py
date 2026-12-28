"""Manage local demo account and group membership through the operator CLI."""

import argparse
import asyncio

from sqlalchemy import text

from .config import Settings
from .database import connect


async def edit(args):
    engine = connect(Settings().database_url.get_secret_value())
    try:
        async with engine.begin() as db:
            tenant = await db.scalar(text("SELECT id FROM tenants WHERE name=:name"), {"name": args.tenant})
            if tenant is None:
                raise SystemExit("Tenant not found")
            params = {"tenant": tenant}
            if args.command in {"disable", "enable", "add-member", "remove-member"}:
                user = await db.scalar(text("""
                    SELECT id FROM users WHERE tenant_id=:tenant AND email=:email
                """), {"tenant": tenant, "email": args.email.strip().casefold()})
                if user is None:
                    raise SystemExit("Account not found")
                params["user"] = user
            if args.command in {"disable", "enable"}:
                await db.execute(text("UPDATE users SET active=:active WHERE id=:user AND tenant_id=:tenant"),
                                 {**params, "active": args.command == "enable"})
                if args.command == "disable":
                    await db.execute(text("DELETE FROM sessions WHERE user_id=:user"), params)
                return
            params["group_name"] = args.group
            if args.command == "create-group":
                await db.execute(text("""
                    INSERT INTO groups(tenant_id,name) VALUES (:tenant,:group_name) ON CONFLICT DO NOTHING
                """), params)
                return
            group = await db.scalar(text("SELECT id FROM groups WHERE tenant_id=:tenant AND name=:group_name"), params)
            if group is None:
                raise SystemExit("Group not found")
            params["group"] = group
            if args.command == "add-member":
                await db.execute(text("""
                    INSERT INTO group_members(tenant_id,group_id,user_id) VALUES (:tenant,:group,:user)
                    ON CONFLICT DO NOTHING
                """), params)
            else:
                await db.execute(text("""
                    DELETE FROM group_members WHERE tenant_id=:tenant AND group_id=:group AND user_id=:user
                """), params)
    finally:
        await engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tenant", required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("disable", "enable", "create-group", "add-member", "remove-member"):
        sub = commands.add_parser(name)
        if name != "create-group":
            sub.add_argument("email")
        if name not in ("disable", "enable"):
            sub.add_argument("group")
    asyncio.run(edit(parser.parse_args()))


if __name__ == "__main__":
    main()
