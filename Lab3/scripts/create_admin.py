"""Grant system administrator rights to an existing account.

Usage (the user must have registered through the API first)::

    python -m scripts.create_admin owner@demo.vineyard.ua
"""

import argparse
import sys
from collections.abc import Sequence

from app.core.errors import NotFoundError
from app.db.session import SessionLocal
from app.services.admin_service import AdminService


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("email", help="e-mail of the registered user")
    args = parser.parse_args(argv)
    with SessionLocal() as db:
        try:
            user = AdminService(db).grant_first_admin(args.email)
        except NotFoundError:
            print(f"No user with e-mail {args.email}", file=sys.stderr)
            return 1
    print(f"{user.email} is a system administrator")
    return 0


if __name__ == "__main__":
    sys.exit(main())
