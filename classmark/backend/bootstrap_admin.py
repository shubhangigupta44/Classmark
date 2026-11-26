"""Create an administrator profile in the existing Classmark DynamoDB table."""

import argparse
from getpass import getpass
import os

from local import configure


def main():
    from app import EMAIL, hash_credential
    from store import Store

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--table", required=True)
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--local", action="store_true")
    args = parser.parse_args()
    email = args.email.strip().lower()
    name = args.name.strip()
    if not EMAIL.fullmatch(email) or len(email) > 160 or not 1 <= len(name) <= 100 or not name.isprintable():
        parser.error("Supply a valid email and display name.")
    if not args.table.strip() or args.table == "None":
        parser.error("Supply the existing Classmark table name.")
    if args.local:
        configure()
    elif os.getenv("DYNAMODB_ENDPOINT"):
        parser.error("Unset DYNAMODB_ENDPOINT when provisioning AWS.")
    os.environ["TABLE_NAME"] = args.table
    store = Store()
    pk = f"ADMIN#{email}"
    if store.get(pk, "PROFILE"):
        parser.exit(1, "That administrator already exists. Its password was preserved.\n")
    password = getpass("Admin password (at least 12 characters): ")
    if not 12 <= len(password) <= 160 or not password.strip():
        parser.error("Choose an admin password of 12–160 characters.")
    if password != getpass("Confirm admin password: "):
        parser.error("The passwords did not match.")
    if not store.put({
        "pk": pk, "sk": "PROFILE", "name": name, "passwordHash": hash_credential(password),
    }, unique=True):
        parser.exit(1, "That administrator already exists. Its password was preserved.\n")
    print(f"Administrator created: {email}")


if __name__ == "__main__":
    main()
