"""Classmark HTTP API for API Gateway HTTP payload format 2.0."""
import base64
import csv
from datetime import datetime, timezone
import hashlib
import hmac
import io
import json
import logging
import os
import re
import secrets
import time

from botocore.exceptions import ClientError
from store import Store

LOG = logging.getLogger(__name__)
LOG.setLevel(logging.INFO)
ID = re.compile(r"([a-z0-9-]{1,30})\.([0-9a-f]{32})")
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
ROLL = re.compile(r"[A-Z0-9-]{3,24}")
EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
HASH_ROUNDS = 600_000
MAX_ROSTER = 100
DUMMY_HASH = "00000000000000000000000000000000:" + "0" * 64


class Problem(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status = status
        self.code = code


def now_seconds():
    return int(time.time())


def stamp(seconds):
    return datetime.fromtimestamp(int(seconds), timezone.utc).isoformat().replace("+00:00", "Z")


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def hash_credential(value, salt=None):
    salt = salt or secrets.token_hex(16)
    key = hashlib.pbkdf2_hmac("sha256", value.encode(), bytes.fromhex(salt), HASH_ROUNDS)
    return f"{salt}:{key.hex()}"


def matches(value, saved):
    return hmac.compare_digest(hash_credential(value, saved.split(":")[0]), saved)


def field(values, name, minimum=1, maximum=120, *, strip=True):
    value = values.get(name)
    if isinstance(value, str):
        value = value.strip() if strip else value
        if minimum <= len(value) <= maximum:
            return value
    raise Problem(400, "validation", f"Enter a valid {name}.")


def bad_qr():
    return Problem(404, "invalid_qr", "This QR code is invalid. Ask your faculty for the current code.")


def invalid_student():
    return Problem(401, "invalid_student", "Unable to verify your student details.")


def missing():
    return Problem(404, "not_found", "The requested record could not be found.")


def json_body(event):
    raw = event.get("body") or ""
    try:
        if len(raw) > 5500:
            raise Problem(413, "body_too_large", "The request is too large.")
        raw = base64.b64decode(raw, validate=True) if event.get("isBase64Encoded") else raw.encode()
        if len(raw) > 4096:
            raise Problem(413, "body_too_large", "The request is too large.")
        body = json.loads(raw)
        if isinstance(body, dict):
            return body
    except (ValueError, RecursionError):
        pass
    raise Problem(400, "invalid_json", "Send a valid JSON object.")


def status(session, now):
    if session["state"] != "open":
        return session["state"]
    return "active" if session["expiresAt"] > now else "expired"


def integer_pct(numerator, denominator):
    return round(100 * numerator / denominator, 1) if denominator else None


def response(status_code, body, content_type="application/json"):
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": content_type, "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
        },
        "body": json.dumps(body) if content_type == "application/json" else body,
    }


class API:
    def __init__(self, event, store):
        self.event = event
        self.store = store
        self.now = now_seconds()
        self.http = event.get("requestContext", {}).get("http", {})
        self.ip = self.http.get("sourceIp", "unknown")
        self.method = self.http.get("method", "")
        self.path = event.get("rawPath", "").strip("/").split("/")
        self.params = event.get("queryStringParameters") or {}
        self.headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}

    def body(self):
        return json_body(self.event)

    def rate(self, key, limit, window):
        if not self.store.throttle(digest(key), self.now, window, limit):
            raise Problem(429, "rate_limited", "Too many attempts. Please wait and try again.")

    def login(self, role="faculty"):
        body = self.body()
        email = field(body, "email", maximum=160).lower()
        password = field(body, "password", maximum=160, strip=False)
        if not EMAIL.fullmatch(email):
            raise Problem(400, "validation", "Enter a valid email address.")
        rate_scope = "admin-login" if role == "admin" else "login"
        self.rate(f"{rate_scope}-ip:{self.ip}", 25, 300)
        self.rate(f"{rate_scope}-email:{email}", 8, 300)
        profile = self.store.get(f"{role.upper()}#{email}", "PROFILE")
        ok = matches(password, profile["passwordHash"] if profile else DUMMY_HASH)
        if not ok or not profile:
            raise Problem(401, "invalid_login", "The email or password is incorrect.")
        token = secrets.token_urlsafe(32)
        expires_at = self.now + (2 if role == "admin" else 8) * 3600
        self.store.put({
            "pk": f"AUTH#{digest(token)}", "sk": "SESSION", "email": email,
            "role": role, "name": profile["name"], "ttl": expires_at,
        })
        return response(200, {"token": token, role: {"name": profile["name"], "email": email}})

    def student_login(self):
        body = self.body()
        course_id = field(body, "courseId", maximum=30).lower()
        roll = field(body, "rollNumber", maximum=24).upper()
        credential = field(body, "credential", maximum=128, strip=False)
        self.rate(f"student-login-ip:{self.ip}", 180, 300)
        self.rate(f"student-login-roll:{course_id}:{roll}", 8, 300)
        if not re.fullmatch(r"[a-z0-9-]{1,30}", course_id) or not ROLL.fullmatch(roll):
            raise invalid_student()
        pk = f"COURSE#{course_id}"
        enrollment = self.store.get(pk, f"STUDENT#{roll}")
        verified = matches(credential, enrollment["credentialHash"] if enrollment else DUMMY_HASH)
        if not verified or not enrollment or not self.store.get(pk, "META"):
            raise invalid_student()
        token = secrets.token_urlsafe(32)
        self.store.put({
            "pk": f"AUTH#{digest(token)}", "sk": "SESSION", "role": "student",
            "courseId": course_id, "rollNumber": roll, "name": enrollment["name"],
            "ttl": self.now + 8 * 3600,
        })
        return response(200, {"token": token, "name": enrollment["name"]})

    def authenticate(self, role="faculty"):
        value = self.headers.get("authorization", "")
        token = value.removeprefix("Bearer ")
        if value.startswith("Bearer ") and TOKEN.fullmatch(token):
            auth = self.store.get(f"AUTH#{digest(token)}", "SESSION")
            if auth and auth["ttl"] > self.now and auth.get("role", "faculty") == role:
                self.auth = auth
                self.email = auth.get("email")
                return
        raise Problem(401, "unauthorized", "Sign in to continue.")

    def admin_portal(self, route):
        if route == ["login"] and self.method == "POST":
            return self.login("admin")
        self.authenticate("admin")
        if route == ["logout"] and self.method == "POST":
            self.store.delete(self.auth["pk"], self.auth["sk"])
            return response(200, {"ok": True})
        if not self.store.get(f"ADMIN#{self.email}", "PROFILE"):
            raise Problem(401, "unauthorized", "This administrator account is unavailable.")
        if route == ["directory"] and self.method == "GET":
            faculty, courses, students = [], [], []
            for item in self.store.administrative_directory():
                if item["sk"] == "PROFILE":
                    faculty.append({"email": item["pk"].removeprefix("FACULTY#"), "name": item["name"]})
                elif item["sk"] == "META":
                    courses.append({key: item[key] for key in ("id", "code", "name", "facultyId")})
                else:
                    students.append({
                        "courseId": item["pk"].removeprefix("COURSE#"),
                        "rollNumber": item["rollNumber"], "name": item["name"],
                    })
            return response(200, {
                "faculty": sorted(faculty, key=lambda item: (item["name"].lower(), item["email"])),
                "courses": sorted(courses, key=lambda item: (item["code"], item["id"])),
                "students": sorted(students, key=lambda item: (item["courseId"], item["rollNumber"])),
            })
        if self.method == "POST" and route in (["faculty"], ["courses"], ["students"]):
            return self.admin_create(route[0])
        raise missing()

    def admin_create(self, kind):
        values = self.body()
        name = field(values, "name", maximum=100)
        if not name.isprintable():
            raise Problem(400, "validation", "Enter a valid name.")
        if kind in ("faculty", "courses"):
            email = field(values, "email", maximum=160).lower()
            if not EMAIL.fullmatch(email):
                raise Problem(400, "validation", "Enter a valid faculty email address.")
            owner = f"FACULTY#{email}"
        if kind == "faculty":
            password = self.admin_secret(values, "password", 160)
            if not self.store.put({"pk": owner, "sk": "PROFILE", "name": name,
                                   "passwordHash": hash_credential(password)}, unique=True):
                raise Problem(409, "already_exists", "A faculty account already uses that email.")
            return response(201, {"name": name, "email": email})

        course_id = field(values, "courseId", maximum=30)
        if not re.fullmatch(r"[a-z0-9-]{1,30}", course_id):
            raise Problem(400, "validation", "Use lowercase letters, digits, or hyphens for the course ID.")
        key = f"COURSE#{course_id}"
        if kind == "courses":
            code = field(values, "code", maximum=30)
            if not code.isprintable():
                raise Problem(400, "validation", "Enter a valid course code.")
            if not self.store.get(owner, "PROFILE"):
                raise Problem(404, "faculty_missing", "Choose an existing faculty member.")
            try:
                self.store.provision([
                    {"pk": key, "sk": "META", "id": course_id, "code": code, "name": name,
                     "facultyId": email, "completeRoster": True},
                    {"pk": owner, "sk": key},
                ])
            except ClientError as error:
                reasons = error.response.get("CancellationReasons", [])
                if any(reason.get("Code") == "ConditionalCheckFailed" for reason in reasons):
                    raise Problem(409, "already_exists", "That course ID is already in use.") from error
                raise
            return response(201, {"id": course_id, "name": name, "code": code, "facultyId": email})

        roll = field(values, "rollNumber", maximum=24).upper()
        if not ROLL.fullmatch(roll):
            raise Problem(400, "validation", "Use 3–24 letters, digits, or hyphens for the roll number.")
        credential = self.admin_secret(values, "credential", 128)
        if not self.store.get(key, "META"):
            raise Problem(404, "course_missing", "Choose an existing course.")
        if len(list(self.store.query(key, "STUDENT#"))) >= MAX_ROSTER:
            raise Problem(409, "roster_limit", f"This course is limited to {MAX_ROSTER} enrollments.")
        if not self.store.put({"pk": key, "sk": f"STUDENT#{roll}", "rollNumber": roll, "name": name,
                               "credentialHash": hash_credential(credential)}, unique=True):
            raise Problem(409, "already_exists", "That roll number is already enrolled in this course.")
        return response(201, {"courseId": course_id, "rollNumber": roll, "name": name})

    @staticmethod
    def admin_secret(values, key, maximum):
        secret = field(values, key, minimum=12, maximum=maximum, strip=False)
        if not secret.strip():
            raise Problem(400, "validation", f"Enter a valid {key}.")
        return secret

    def courses(self):
        assignments = self.store.query(f"FACULTY#{self.email}", "COURSE#")
        courses = (self.store.get(row["sk"], "META") for row in assignments)
        return sorted(
            (course for course in courses if course and course["facultyId"] == self.email),
            key=lambda course: course["code"],
        )

    def course(self, course_id):
        if not re.fullmatch(r"[a-z0-9-]{1,30}", course_id):
            raise missing()
        course = self.store.get(f"COURSE#{course_id}", "META")
        if not course or course["facultyId"] != self.email:
            raise missing()
        return course

    def roster(self, course):
        return [
            {"rollNumber": item["rollNumber"], "name": item["name"]}
            for item in self.store.query(course["pk"], "STUDENT#")
        ]

    def read_session(self, session_id):
        match = ID.fullmatch(session_id)
        if not match:
            return None
        return self.store.get(f"COURSE#{match[1]}", f"SESSION#{match[2]}")

    def owned_session(self, session_id):
        session = self.read_session(session_id)
        if not session or session["facultyId"] != self.email:
            raise missing()
        self.course(session["courseId"])
        return session

    def marks(self, session):
        return {
            row["rollNumber"]: row
            for row in self.store.query(f"MARK#{session['id']}", "STUDENT#")
        }

    def qr_token(self, session):
        message = f"{session['id']}:{session['nonce']}".encode()
        signature = hmac.digest(os.environ["APP_SECRET"].encode(), message, "sha256")
        return base64.urlsafe_b64encode(signature).decode().rstrip("=")

    def session_view(self, session, *, count=None, qr=False):
        current = status(session, self.now)
        snapshot = session["roster"]
        result = {
            "id": session["id"], "courseId": session["courseId"], "course": session["course"],
            "title": session["title"], "startsAt": stamp(session["startsAt"]),
            "expiresAt": stamp(session["expiresAt"]), "serverTime": stamp(self.now),
            "status": current, "rosterSize": len(snapshot) if session["completeRoster"] else None,
        }
        if count is not None:
            result["present"] = count
        if qr and current == "active":
            token = self.qr_token(session)
            result["qrToken"] = token
            result["checkInUrl"] = f"/#/check-in/{session['id']}?token={token}"
        return result

    def create(self):
        body = self.body()
        course_id = field(body, "courseId", maximum=30)
        course = self.course(course_id)
        title = field(body, "title", maximum=100)
        if any(ord(ch) < 32 for ch in title):
            raise Problem(400, "validation", "Enter a single-line title.")
        minutes = body.get("duration", 10)
        request_id = field(body, "requestId", minimum=32, maximum=32)
        if not re.fullmatch(r"[0-9a-f]{32}", request_id):
            raise Problem(400, "validation", "The request identifier is invalid.")
        if not isinstance(minutes, int) or isinstance(minutes, bool) or not 1 <= minutes <= 60:
            raise Problem(400, "validation", "Choose a duration from 1 to 60 minutes.")
        session_id = f"{course_id}.{request_id}"
        roster = self.roster(course)
        if len(roster) > MAX_ROSTER:
            raise Problem(409, "roster_limit", f"This project supports up to {MAX_ROSTER} students per course.")
        session = {
            "pk": course["pk"], "sk": f"SESSION#{request_id}", "id": session_id,
            "courseId": course_id, "course": course["name"], "facultyId": self.email,
            "title": title, "startsAt": self.now, "expiresAt": self.now + minutes * 60,
            "nonce": secrets.token_hex(16), "state": "open", "duration": minutes,
            "roster": roster, "completeRoster": bool(course.get("completeRoster") and roster),
        }
        fresh = self.store.put(session, unique=True)
        if not fresh:
            session = self.owned_session(session_id)
            if session["title"] != title or session["duration"] != minutes:
                raise Problem(409, "request_conflict", "Create a new request for these session details.")
        return response(201 if fresh else 200, self.session_view(session, qr=True))

    def change_session(self, session, action):
        if action == "close" and session["state"] == "closed":
            return self.session_view(session)
        if action == "close":
            update, values = "SET #state = :closed, closedAt = :now", {":closed": "closed"}
        else:
            update, values = "SET nonce = :nonce", {":nonce": secrets.token_hex(16)}
        updated = self.store.mutate_session(session, self.now, update, values)
        if not updated:
            latest = self.owned_session(session["id"])
            if action == "close" and latest["state"] == "closed":
                return self.session_view(latest)
            raise Problem(409, "inactive", "This attendance session is no longer active.")
        return self.session_view(updated, count=len(self.marks(updated)), qr=True)

    def check_qr(self, values):
        session_id, token = values.get("id", ""), values.get("token", "")
        if not isinstance(session_id, str) or not isinstance(token, str) or not TOKEN.fullmatch(token):
            raise bad_qr()
        session = self.read_session(session_id)
        if not session or not hmac.compare_digest(self.qr_token(session), token):
            raise bad_qr()
        current = status(session, self.now)
        if current == "expired":
            raise Problem(410, "expired", "This QR code has expired. Please contact your faculty.")
        if current != "active":
            raise Problem(409, "closed", "This attendance session is no longer accepting submissions.")
        return session

    def check_in(self):
        body = self.body()
        self.rate(f"check-in-ip:{self.ip}", 180, 60)
        session = self.check_qr(body)
        roll = field(body, "rollNumber", minimum=3, maximum=24).upper()
        credential = field(body, "credential", maximum=128, strip=False)
        if not ROLL.fullmatch(roll):
            raise invalid_student()
        self.rate(f"check-in-roll:{session['courseId']}:{roll}", 8, 300)
        student = self.store.get(session["pk"], f"STUDENT#{roll}")
        verified = matches(credential, student["credentialHash"] if student else DUMMY_HASH)
        if not verified or not student or not any(row["rollNumber"] == roll for row in session["roster"]):
            raise invalid_student()
        for attempt in range(3):
            self.now = now_seconds()
            self.check_qr(body)
            mark = {
                "pk": f"MARK#{session['id']}", "sk": f"STUDENT#{roll}", "rollNumber": roll,
                "markedAt": self.now, "verifiedHash": student["credentialHash"],
            }
            result = self.store.mark(session, mark, self.now)
            if result != "retry":
                break
            time.sleep(0.025 * (attempt + 1))
        if result == "session":
            self.now = now_seconds()
            self.check_qr(body)
        if result == "student":
            raise invalid_student()
        if result == "duplicate":
            raise Problem(409, "duplicate", "Your attendance has already been recorded for this session.")
        if result != "written":
            raise Problem(503, "retry", "Attendance could not be saved. Please try again.")
        return response(201, {
            "rollNumber": roll, "course": session["course"],
            "startsAt": stamp(session["startsAt"]), "markedAt": stamp(self.now),
        })

    def sessions(self, course):
        return sorted(
            (s for s in self.store.query(course["pk"], "SESSION#") if s["facultyId"] == self.email),
            key=lambda s: (s["startsAt"], s["id"]), reverse=True,
        )

    def selected_courses(self):
        course_id = self.params.get("courseId")
        return [self.course(course_id)] if course_id else self.courses()

    def dashboard(self):
        courses = self.selected_courses()
        sessions = sorted(
            (session for course in courses for session in self.sessions(course)),
            key=lambda s: (s["startsAt"], s["id"]), reverse=True,
        )
        completed = [s for s in sessions if status(s, self.now) in ("closed", "expired") and s["completeRoster"]]
        totals = [
            (s, len(self.marks(s))) for s in completed
        ]
        eligible = sum(len(s["roster"]) for s, _ in totals)
        present = sum(count for _, count in totals)
        people = {student["rollNumber"] for course in courses for student in self.roster(course)}
        active = [s for s in sessions if status(s, self.now) == "active"]
        return {
            "totalStudents": len(people), "totalSessions": len(sessions),
            "average": integer_pct(present, eligible), "present": present, "absent": eligible - present,
            "active": [self.session_view(s) for s in active],
            "recent": [self.session_view(s) for s in sessions[:6]],
            "trend": [
                {"id": s["id"], "date": stamp(s["startsAt"]), "title": s["title"],
                 "percentage": integer_pct(count, len(s["roster"]))}
                for s, count in reversed(totals[:12])
            ],
        }

    def attendance(self, session):
        current = status(session, self.now)
        marks = self.marks(session)
        verified_absences = current in ("closed", "expired") and session["completeRoster"]
        rows = []
        for student in session["roster"]:
            record = marks.get(student["rollNumber"])
            if record or verified_absences or session["completeRoster"]:
                rows.append({
                    **student, "status": "Present" if record else ("Absent" if verified_absences else "Pending"),
                    "markedAt": stamp(record["markedAt"]) if record else None,
                    "source": record.get("source", "qr") if record else None,
                })
        return {
            "session": self.session_view(session), "present": len(marks),
            "absent": len(rows) - len(marks) if verified_absences else None, "rows": rows,
        }

    def summaries(self, course):
        students = {row["rollNumber"]: {**row, "eligible": 0, "attended": 0} for row in self.roster(course)}
        for session in self.sessions(course):
            if status(session, self.now) not in ("closed", "expired"):
                continue
            marks = self.marks(session)
            for student in session["roster"]:
                roll = student["rollNumber"]
                row = students.setdefault(roll, {**student, "eligible": 0, "attended": 0})
                row["eligible"] += 1
                row["attended"] += roll in marks
        return [
            {**row, "course": course["name"], "percentage": integer_pct(row["attended"], row["eligible"])}
            for _, row in sorted(students.items())
        ]

    def correction_view(self, item):
        result = {key: item[key] for key in (
            "id", "sessionId", "title", "rollNumber", "name", "reason", "decision",
        )}
        result["submittedAt"] = stamp(item["submittedAt"])
        result["history"] = [
            {"action": event["action"], "actor": event["actor"], "at": stamp(event["at"]),
             "note": event["note"], "before": event["before"], "after": event["after"]}
            for event in self.store.query(item["pk"], f"AUDIT#{item['id']}#")
        ]
        return result

    def student_portal(self, route):
        self.authenticate("student")
        if route == ["logout"] and self.method == "POST":
            self.store.delete(self.auth["pk"], self.auth["sk"])
            return response(200, {"ok": True})
        course_id, roll = self.auth["courseId"], self.auth["rollNumber"]
        pk, student_key = f"COURSE#{course_id}", f"STUDENT#{roll}"
        enrollment = self.store.get(pk, student_key)
        course = self.store.get(pk, "META")
        if not enrollment or not course:
            raise Problem(401, "unauthorized", "This student enrollment is unavailable.")
        if route == ["attendance"] and self.method == "GET":
            return response(200, self.student_attendance(course, enrollment))
        if route == ["corrections"] and self.method == "POST":
            return self.submit_correction(course, enrollment)
        raise missing()

    def student_attendance(self, course, enrollment):
        pk, roll = course["pk"], enrollment["rollNumber"]
        rows = []
        sessions = sorted(self.store.query(pk, "SESSION#"), key=lambda session: session["startsAt"], reverse=True)
        for session in sessions:
            if status(session, self.now) not in ("closed", "expired") or not any(
                student["rollNumber"] == roll for student in session["roster"]
            ):
                continue
            mark = self.store.get(f"MARK#{session['id']}", f"STUDENT#{roll}")
            correction = self.store.get(pk, f"CORRECTION#{session['id']}#{roll}")
            absent = not mark and session["completeRoster"]
            rows.append({
                "id": session["id"], "title": session["title"], "startsAt": stamp(session["startsAt"]),
                "status": "Present" if mark else "Absent" if absent else "Unverified",
                "source": mark.get("source", "qr") if mark else None,
                "canRequest": absent and not correction,
                "correction": self.correction_view(correction) if correction else None,
            })
        return {
            "name": enrollment["name"], "rollNumber": roll,
            "course": {key: course[key] for key in ("id", "code", "name")},
            "attended": sum(row["status"] == "Present" for row in rows),
            "eligible": sum(row["status"] != "Unverified" for row in rows), "sessions": rows,
        }

    def submit_correction(self, course, enrollment):
        body = self.body()
        pk, roll = course["pk"], enrollment["rollNumber"]
        session = self.read_session(field(body, "sessionId", maximum=64))
        reason = field(body, "reason", minimum=10, maximum=500)
        if not session or session["pk"] != pk or not any(
            row["rollNumber"] == roll for row in session["roster"]
        ):
            raise missing()
        if status(session, self.now) not in ("closed", "expired") or not session["completeRoster"]:
            raise Problem(409, "ineligible_correction", "Only a verified absence in a completed session can be corrected.")
        if self.store.get(f"MARK#{session['id']}", f"STUDENT#{roll}"):
            raise Problem(409, "already_present", "You are already marked present for this session.")
        case_id = f"{session['id']}#{roll}"
        request = {
            "pk": pk, "sk": f"CORRECTION#{case_id}", "id": case_id, "sessionId": session["id"],
            "title": session["title"], "rollNumber": roll, "name": enrollment["name"],
            "reason": reason, "submittedAt": self.now, "decision": "pending",
        }
        event = {
            "pk": pk, "sk": f"AUDIT#{case_id}#1", "at": self.now, "actor": enrollment["name"],
            "actorId": roll, "action": "submitted", "note": reason, "before": "Absent", "after": "Absent",
        }
        if not self.store.write_correction(request, event):
            raise Problem(409, "correction_exists", "A correction already exists or attendance changed. Refresh and try again.")
        return response(201, self.correction_view(request))

    def review_correction(self):
        body = self.body()
        session = self.owned_session(field(body, "sessionId", maximum=64))
        roll = field(body, "rollNumber", maximum=24).upper()
        if not ROLL.fullmatch(roll):
            raise missing()
        decision = field(body, "decision", maximum=8)
        note = field(body, "note", minimum=5, maximum=500)
        if decision not in ("approved", "rejected"):
            raise Problem(400, "validation", "Choose approve or reject.")
        case_id = f"{session['id']}#{roll}"
        request = self.store.get(session["pk"], f"CORRECTION#{case_id}")
        if not request:
            raise missing()
        if request["decision"] != "pending":
            raise Problem(409, "correction_reviewed", "This request has already been reviewed.")
        event = {
            "pk": session["pk"], "sk": f"AUDIT#{case_id}#2", "at": self.now,
            "actor": self.auth["name"], "actorId": self.email, "action": decision, "note": note,
            "before": "Absent", "after": "Present" if decision == "approved" else "Absent",
        }
        mark = None
        if decision == "approved":
            mark = {
                "pk": f"MARK#{session['id']}", "sk": f"STUDENT#{roll}", "rollNumber": roll,
                "markedAt": self.now, "source": "correction",
            }
        request["decision"] = decision
        if not self.store.write_correction(request, event, mark=mark, review=True):
            raise Problem(409, "correction_changed", "This request or attendance record changed. Refresh and try again.")
        return response(200, self.correction_view(request))

    def export(self, session):
        def csv_safe(value):
            return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")) else value

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["Roll number", "Student", "Course", "Session", "Status", "Class start (UTC)", "Marked at (UTC)", "Source"])
        for row in self.attendance(session)["rows"]:
            writer.writerow([
                csv_safe(row["rollNumber"]), csv_safe(row["name"]), csv_safe(session["course"]),
                csv_safe(session["title"]), row["status"], stamp(session["startsAt"]), row["markedAt"] or "", row["source"] or "",
            ])
        result = response(200, output.getvalue(), "text/csv; charset=utf-8")
        result["headers"]["Content-Disposition"] = "attachment; filename=attendance.csv"
        return result

    def dispatch(self):
        if not self.path or self.path[0] != "api":
            raise missing()
        route = self.path[1:]
        if route and route[0] == "admin":
            return self.admin_portal(route[1:])
        if route == ["auth", "login"] and self.method == "POST":
            return self.login()
        if route == ["check-in", "session"] and self.method == "GET":
            self.rate(f"qr-read:{self.ip}", 180, 60)
            session = self.check_qr({
                "id": self.params.get("id"), "token": self.headers.get("x-check-in-token"),
            })
            view = self.session_view(session)
            return response(200, {k: view[k] for k in ("course", "title", "startsAt", "expiresAt")})
        if route == ["check-in"] and self.method == "POST":
            return self.check_in()

        if route == ["student", "login"] and self.method == "POST":
            return self.student_login()
        if route and route[0] == "student":
            return self.student_portal(route[1:])

        self.authenticate()
        if route == ["corrections"] and self.method == "GET":
            course = self.course(field(self.params, "courseId", maximum=30))
            requests = sorted(
                self.store.query(course["pk"], "CORRECTION#"),
                key=lambda item: (item["decision"] != "pending", -item["submittedAt"]),
            )
            return response(200, [self.correction_view(item) for item in requests])
        if route == ["corrections", "review"] and self.method == "POST":
            return self.review_correction()
        if route == ["auth", "me"] and self.method == "GET":
            return response(200, {"name": self.auth["name"], "email": self.email})
        if route == ["auth", "logout"] and self.method == "POST":
            self.store.delete(self.auth["pk"], self.auth["sk"])
            return response(200, {"ok": True})
        if route == ["courses"] and self.method == "GET":
            return response(200, [
                {k: course[k] for k in ("id", "code", "name")} for course in self.courses()
            ])
        if route == ["dashboard"] and self.method == "GET":
            return response(200, self.dashboard())
        if route == ["sessions"]:
            if self.method == "POST":
                return self.create()
            if self.method == "GET":
                items = [
                    self.session_view(s)
                    for course in self.selected_courses() for s in self.sessions(course)
                ]
                return response(200, sorted(items, key=lambda s: (s["startsAt"], s["id"]), reverse=True))
        if route and route[0] == "sessions" and 2 <= len(route) <= 3:
            session = self.owned_session(route[1])
            if len(route) == 2 and self.method == "GET":
                return response(200, self.session_view(session, count=len(self.marks(session)), qr=True))
            if route[2:] == ["attendance"] and self.method == "GET":
                return response(200, self.attendance(session))
            if route[2:] in (["close"], ["refresh-qr"]) and self.method == "POST":
                return response(200, self.change_session(session, route[2]))
        if route == ["students", "summary"] and self.method == "GET":
            return response(200, self.summaries(self.course(field(self.params, "courseId", maximum=30))))
        if len(route) == 3 and route[0] == "students" and route[2] == "attendance" and self.method == "GET":
            course = self.course(field(self.params, "courseId", maximum=30))
            row = next((r for r in self.summaries(course) if r["rollNumber"] == route[1].upper()), None)
            if not row:
                raise missing()
            return response(200, row)
        if route == ["reports", "export"] and self.method == "GET":
            return self.export(self.owned_session(field(self.params, "sessionId", maximum=64)))
        raise missing()


def handler(event, context):
    try:
        return API(event, Store()).dispatch()
    except Problem as error:
        return response(error.status, {"code": error.code, "message": str(error)})
    except Exception as error:
        LOG.error(json.dumps({
            "event": "request_failed", "type": type(error).__name__,
            "requestId": event.get("requestContext", {}).get("requestId"),
            "awsError": getattr(error, "response", {}).get("Error", {}).get("Code"),
        }))
        return response(503, {"code": "unavailable", "message": "The service is temporarily unavailable. Please try again."})
