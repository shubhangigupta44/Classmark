"""Provision a faculty member, course and 24 fictional enrolled students."""
import argparse
import csv
from getpass import getpass
import os
from pathlib import Path
import re
import secrets

from local import configure


NAMES = (
    "Aarav Mehra", "Aditi Kapoor", "Ananya Das", "Arjun Bedi", "Avni Khanna", "Dev Sethi",
    "Diya Anand", "Esha Rao", "Ishaan Kaur", "Jiya Verma", "Kabir Gill", "Kiara Shah",
    "Mahi Nair", "Meera Sen", "Neel Suri", "Nisha Batra", "Pranav Jain", "Rhea Kumar",
    "Rohan Basu", "Sana Malik", "Tara Mittal", "Veer Sood", "Yash Sharma", "Zoya Roy",
)


def ensure_table(store):
    client = store.client
    try:
        store.table.load()
    except client.exceptions.ResourceNotFoundException:
        client.create_table(
            TableName=store.table.name, BillingMode="PAY_PER_REQUEST",
            KeySchema=[
                {"AttributeName": "pk", "KeyType": "HASH"},
                {"AttributeName": "sk", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "pk", "AttributeType": "S"},
                {"AttributeName": "sk", "AttributeType": "S"},
            ],
        )
        store.table.wait_until_exists()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", action="store_true")
    parser.add_argument("--table")
    parser.add_argument("--email", default="faculty@classmark.example")
    parser.add_argument("--course", default="ucs531")
    parser.add_argument("--credentials", type=Path, default=Path(".demo-credentials.csv"))
    args = parser.parse_args()
    if args.local:
        configure()
    elif os.getenv("DYNAMODB_ENDPOINT"):
        parser.error("Unset DYNAMODB_ENDPOINT for AWS, or pass --local.")
    if args.table:
        os.environ["TABLE_NAME"] = args.table
    if not os.getenv("TABLE_NAME"):
        parser.error("Supply --table for the deployed AWS stack.")
    from app import EMAIL, hash_credential
    from store import Store

    email = args.email.strip().lower()
    if not EMAIL.fullmatch(email) or not re.fullmatch(r"[a-z0-9-]{1,30}", args.course):
        parser.error("Enter a valid email and lowercase course ID.")
    password = os.getenv("CLASSMARK_DEMO_PASSWORD") or getpass("Faculty password (12+ characters): ")
    if not 12 <= len(password) <= 160:
        parser.error("The password must contain 12–160 characters.")
    store = Store()
    if args.local:
        ensure_table(store)
    course_pk = f"COURSE#{args.course}"
    faculty_pk = f"FACULTY#{email}"
    roll_prefix = "DEMO" + args.course.replace("-", "").upper()[:14]
    if store.get(course_pk, "META") or store.get(faculty_pk, "PROFILE"):
        parser.error("That course or faculty email already exists. Use fresh values or a dedicated fresh demo table.")
    rows = [
        (f"{roll_prefix}{index:03}", name, secrets.token_urlsafe(10))
        for index, name in enumerate(NAMES, 1)
    ]
    # Exclusive creation preserves an earlier credential export.
    with args.credentials.open("x", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["rollNumber", "name", "credential"])
        writer.writerows(rows)
    records = [
        {
            "pk": course_pk, "sk": "META", "id": args.course, "code": "UCS531",
            "name": "Cloud Computing", "facultyId": email, "completeRoster": True,
        },
        {
            "pk": faculty_pk, "sk": "PROFILE", "name": "Dr. Mira Sharma",
            "passwordHash": hash_credential(password),
        },
        {"pk": faculty_pk, "sk": course_pk},
    ]
    for roll, name, credential in rows:
        records.append({
            "pk": course_pk, "sk": f"STUDENT#{roll}", "rollNumber": roll,
            "name": name, "credentialHash": hash_credential(credential),
        })
    store.provision(records)
    print(f"Seeded {len(rows)} fictional students for {email}. Keep {args.credentials} private.")


if __name__ == "__main__":
    main()
