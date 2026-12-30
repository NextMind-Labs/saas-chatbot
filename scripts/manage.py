"""Platform operator commands (you, not your customers). Run on the server:

    python scripts/manage.py tenants
    python scripts/manage.py create "Company" company-slug "Owner Name" owner@company.com
    python scripts/manage.py limits company-slug --messages 5000 --documents 500 --storage-mb 1000
    python scripts/manage.py suspend company-slug      |  activate company-slug
    python scripts/manage.py reset-password company-slug user@company.com   (also turns two-step login off)
    python scripts/manage.py delete company-slug       (asks for confirmation)"""
import argparse
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.exc import IntegrityError  # noqa: E402

from app.core.security import hash_password  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.models import Document, Tenant, UsageCounter, User  # noqa: E402
from app.schemas.auth import RegisterRequest  # noqa: E402
from app.services import storage, vector_store  # noqa: E402
from app.services.tenants import create_tenant  # noqa: E402
from app.services.usage import audit, current_period, storage_totals  # noqa: E402


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("tenants")
    p = sub.add_parser("create")
    for name in ("company", "slug", "owner", "email"):
        p.add_argument(name)
    p = sub.add_parser("limits")
    p.add_argument("slug")
    p.add_argument("--messages", type=int)
    p.add_argument("--documents", type=int)
    p.add_argument("--storage-mb", type=int)
    for name in ("suspend", "activate", "delete"):
        sub.add_parser(name).add_argument("slug")
    p = sub.add_parser("reset-password")
    p.add_argument("slug")
    p.add_argument("email")
    args = parser.parse_args()

    with SessionLocal() as db:
        if args.command == "tenants":
            for t in db.scalars(select(Tenant).order_by(Tenant.id)):
                docs, size = storage_totals(db, t.id)
                usage = db.get(UsageCounter, (t.id, current_period()))
                print(f"{t.slug:25} {'active' if t.is_active else 'SUSPENDED':10} "
                      f"messages {usage.messages if usage else 0}/{t.monthly_messages}  "
                      f"documents {docs}/{t.max_documents}  "
                      f"storage {size / 1048576:.1f}/{t.max_storage_mb} MB  {t.name}")
            return

        if args.command == "create":
            password = secrets.token_urlsafe(12)
            data = RegisterRequest(company_name=args.company, tenant_slug=args.slug,
                                   owner_name=args.owner, email=args.email, password=password)
            try:
                create_tenant(db, data.company_name, data.tenant_slug, data.owner_name,
                              str(data.email), password)
                db.commit()
            except IntegrityError:
                sys.exit("This slug is already taken")
            print(f"Created. Slug: {args.slug}  Email: {args.email}\n"
                  f"First password (shown once, ask them to change it): {password}")
            return

        tenant = db.scalar(select(Tenant).where(Tenant.slug == args.slug))
        if not tenant:
            sys.exit("No such company")

        if args.command == "limits":
            for field, value in (("monthly_messages", args.messages),
                                 ("max_documents", args.documents),
                                 ("max_storage_mb", args.storage_mb)):
                if value is not None:
                    setattr(tenant, field, value)
            audit(db, tenant.id, "operator.limits")
        elif args.command in ("suspend", "activate"):
            tenant.is_active = args.command == "activate"
            audit(db, tenant.id, f"operator.{args.command}")
        elif args.command == "reset-password":
            user = db.scalar(select(User).where(
                User.tenant_id == tenant.id, User.email == args.email.lower()))
            if not user:
                sys.exit("No such user")
            password = secrets.token_urlsafe(12)
            user.hashed_password = hash_password(password)
            user.token_version += 1
            user.mfa_enabled = False  # a lost phone must not lock a company out
            audit(db, tenant.id, "operator.password_reset", user.email)
            print(f"New password (shown once): {password}")
        elif args.command == "delete":
            if input(f"Delete {tenant.name} and ALL its data for good? Type its slug: ") != args.slug:
                sys.exit("Cancelled")
            for doc_id in db.scalars(select(Document.id).where(Document.tenant_id == tenant.id)):
                vector_store.delete_document(tenant.id, doc_id)
            tenant_id = tenant.id
            db.delete(tenant)
            db.commit()
            storage.delete_tenant_files(tenant_id)
        db.commit()
        print("Done")


if __name__ == "__main__":
    main()
