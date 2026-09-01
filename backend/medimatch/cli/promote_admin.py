"""Promote one existing account to administrator from the local terminal."""

import argparse

from medimatch.database.repositories.user_repository import get_user_by_email
from medimatch.database.session import SessionLocal


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("email", help="Existing MediMatch account email")
    args = parser.parse_args()
    normalized_email = args.email.strip().lower()

    with SessionLocal() as db:
        user = get_user_by_email(db, normalized_email)
        if user is None:
            raise SystemExit("User not found. Register the account before promoting it.")
        if user.role == "admin":
            print(f"{user.email} is already an administrator.")
            return
        user.role = "admin"
        db.commit()
        print(f"Promoted {user.email} to administrator.")


if __name__ == "__main__":
    main()
