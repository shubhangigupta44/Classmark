"""Run the Lambda handler against an isolated, real DynamoDB Local table."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import csv
import io
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local import configure
from seed import ensure_table

configure()
os.environ["TABLE_NAME"] = "classmark-test-" + uuid4().hex
from app import handler, hash_credential
from store import Store

PASSWORD = "Faculty test phrase 2026"
STUDENT_PASSWORD = "a-private-test-code"
OWNER = "owner@example.test"
OTHER = "other@example.test"
NOW = int(datetime(2026, 8, 31, 9, tzinfo=timezone.utc).timestamp())


class AttendanceAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = Store()
        ensure_table(cls.store)
        cls.addClassCleanup(cls.store.table.delete)
        cls.faculty_hash = hash_credential(PASSWORD)
        cls.student_hash = hash_credential(STUDENT_PASSWORD)

    def setUp(self):
        self.ip = uuid4().hex
        epoch = NOW + 1000 * (int(self.ip[:8], 16) % 10000)
        self.clock = self.enterContext(patch("app.now_seconds", return_value=epoch))
        self.course_id = "course-" + self.ip[:12]
        self.course_pk = f"COURSE#{self.course_id}"
        self.owner = self.ip[:12] + OWNER
        self.other = self.ip[:12] + OTHER
        for email in (self.owner, self.other):
            self.store.put({
                "pk": f"FACULTY#{email}", "sk": "PROFILE", "name": "Test Instructor",
                "passwordHash": self.faculty_hash,
            })
        self.store.put({
            "pk": self.course_pk, "sk": "META", "id": self.course_id, "code": "UCS531",
            "name": "Cloud Computing", "facultyId": self.owner, "completeRoster": True,
        })
        self.store.put({"pk": f"FACULTY#{self.owner}", "sk": self.course_pk})
        for roll, name in (("DEMO001", "Fictional Student"), ("DEMO002", "Second Student")):
            self.store.put({
                "pk": self.course_pk, "sk": f"STUDENT#{roll}", "name": name,
                "rollNumber": roll, "credentialHash": self.student_hash,
            })
        self.auth = self.login(self.owner)

    def request(self, path, *, body=None, token=None, params=None, check_in_token=None, method=None, ip=None):
        headers = {}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if check_in_token:
            headers["X-Check-In-Token"] = check_in_token
        result = handler({
            "rawPath": f"/api{path}", "headers": headers, "queryStringParameters": params,
            "body": json.dumps(body) if body is not None else None,
            "requestContext": {"http": {"method": method or ("POST" if body is not None else "GET"), "sourceIp": ip or self.ip}},
        }, None)
        payload = result["body"]
        if result["headers"]["Content-Type"] == "application/json":
            payload = json.loads(payload)
        return result["statusCode"], payload

    def faculty(self, path, **kwargs):
        return self.request(path, token=self.auth, **kwargs)

    def login(self, email, password=PASSWORD):
        code, result = self.request("/auth/login", body={"email": email, "password": password})
        self.assertEqual(code, 200, result)
        return result["token"]

    def create(self, title="Serverless lab", minutes=10, request_id=None):
        code, result = self.faculty("/sessions", body={
            "courseId": self.course_id, "title": title, "duration": minutes, "requestId": request_id or uuid4().hex,
        })
        self.assertIn(code, (200, 201), result)
        return result

    def details(self, session, token=None):
        return self.request("/check-in/session", params={"id": session["id"]}, check_in_token=token or session["qrToken"])

    def submit(self, session, credential=STUDENT_PASSWORD, roll="DEMO001", token=None, ip=None):
        return self.request("/check-in", body={
            "id": session["id"], "token": token or session["qrToken"], "rollNumber": roll,
            "credential": credential,
        }, ip=ip)

    def assert_error(self, result, status, expected):
        code, payload = result
        self.assertEqual(code, status, payload)
        self.assertEqual(payload["code"], expected)

    def admin(self):
        email = self.ip[:12] + "@admin.example.test"
        self.assertTrue(self.store.put({
            "pk": f"ADMIN#{email}", "sk": "PROFILE", "name": "Test Admin",
            "passwordHash": self.faculty_hash,
        }, unique=True))
        code, result = self.request("/admin/login", body={"email": email, "password": PASSWORD})
        self.assertEqual(code, 200, result)
        return result["token"]

    def test_admin_isolation_and_revocation(self):
        credentials = {"email": self.owner, "password": PASSWORD}
        self.assert_error(self.request("/admin/login", body=credentials), 401, "invalid_login")
        self.assert_error(self.request("/admin/directory"), 401, "unauthorized")
        self.assert_error(self.faculty("/admin/faculty", body={}), 401, "unauthorized")
        self.assert_error(self.request("/admin/directory", token=self.student_token()), 401, "unauthorized")
        admin = self.admin()
        self.assert_error(self.request("/dashboard", token=admin), 401, "unauthorized")
        self.assertEqual(self.request("/admin/logout", body={}, token=admin)[0], 200)
        self.assert_error(self.request("/admin/directory", token=admin), 401, "unauthorized")

    def test_admin_provisions_faculty_course_and_enrollment(self):
        token = self.admin()
        email = self.ip[:12] + "@new.example.test"
        course_id = "lab-" + self.ip[:12]
        profile = {"email": email.upper(), "name": "New Professor", "password": PASSWORD}
        course = {"courseId": course_id, "name": "Lab", "code": "LAB101", "email": email}
        student = {"courseId": course_id, "name": "New Student", "rollNumber": "lab-001",
                   "credential": STUDENT_PASSWORD}
        for path, body in (("faculty", profile), ("courses", course), ("students", student)):
            code, result = self.request(f"/admin/{path}", body=body, token=token)
            self.assertEqual(code, 201, result)
            self.assertNotIn("Hash", json.dumps(result))
            self.assert_error(self.request(f"/admin/{path}", body=body, token=token), 409, "already_exists")
        code, data = self.request("/admin/directory", token=token)
        self.assertEqual(code, 200, data)
        self.assertIn({"email": email, "name": "New Professor"}, data["faculty"])
        self.assertIn({"email": self.owner, "name": "Test Instructor"}, data["faculty"])
        self.assertIn({"id": course_id, "code": "LAB101", "name": "Lab", "facultyId": email}, data["courses"])
        self.assertIn({"courseId": course_id, "rollNumber": "LAB-001", "name": "New Student"}, data["students"])
        self.assertNotIn("Hash", json.dumps(data))
        faculty = self.login(email)
        self.assertEqual(self.request("/courses", token=faculty)[1], [
            {"id": course_id, "code": "LAB101", "name": "Lab"},
        ])
        status, session = self.request("/sessions", token=faculty, body={
            "courseId": course_id, "title": "First lab", "duration": 10, "requestId": uuid4().hex,
        })
        self.assertEqual(status, 201, session)
        self.assertEqual(session["rosterSize"], 1)
        status, account = self.request("/student/login", body={
            "courseId": course_id, "rollNumber": "LAB-001", "credential": STUDENT_PASSWORD,
        })
        self.assertEqual(status, 200, account)
        self.assertEqual(self.submit(session, roll="LAB-001")[0], 201)

    def test_faculty_login_protection_and_logout(self):
        self.assert_error(self.request("/dashboard"), 401, "unauthorized")
        self.assert_error(self.request("/auth/login", body={"email": self.owner, "password": "wrong"}), 401, "invalid_login")
        self.assertEqual(self.faculty("/auth/me")[1]["email"], self.owner)
        self.assertEqual(self.faculty("/auth/logout", body={})[0], 200)
        self.assert_error(self.faculty("/dashboard"), 401, "unauthorized")

    def test_expired_faculty_session_is_rejected_even_before_ttl_deletion(self):
        self.clock.return_value += 8 * 3600
        self.assert_error(self.faculty("/dashboard"), 401, "unauthorized")

    def test_create_session_retries_and_reloads_preserve_session(self):
        request_id = uuid4().hex
        session = self.create(request_id=request_id)
        same = self.create(request_id=request_id)
        self.assertEqual(same["id"], session["id"])
        self.assertEqual(same["qrToken"], session["qrToken"])
        self.assertEqual(len(self.faculty("/sessions")[1]), 1)
        self.assertEqual(self.faculty(f"/sessions/{session['id']}")[1]["qrToken"], session["qrToken"])
        self.assertEqual(session["status"], "active")
        self.assertEqual(len(session["qrToken"]), 43)
        self.assertEqual(session["checkInUrl"], f"/#/check-in/{session['id']}?token={session['qrToken']}")

    def test_qr_validation_and_safe_public_session(self):
        session = self.create()
        code, result = self.details(session)
        self.assertEqual(code, 200)
        self.assertEqual(set(result), {"course", "title", "startsAt", "expiresAt"})
        self.assert_error(self.details(session, "A" * 43), 404, "invalid_qr")
        self.assert_error(self.submit(session, token="A" * 43), 404, "invalid_qr")

    def test_expiry_is_enforced_at_boundary(self):
        session = self.create(minutes=1)
        self.clock.return_value += 60
        self.assert_error(self.details(session), 410, "expired")
        self.assert_error(self.submit(session), 410, "expired")
        self.assertEqual(self.faculty(f"/sessions/{session['id']}")[1]["status"], "expired")

    def test_close_immediately_rejects_submissions(self):
        session = self.create()
        path = f"/sessions/{session['id']}/close"
        self.assertEqual(self.faculty(path, body={})[1]["status"], "closed")
        self.assertEqual(self.faculty(path, body={})[0], 200)
        self.assert_error(self.details(session), 409, "closed")
        self.assert_error(self.submit(session), 409, "closed")

    def test_rotating_qr_invalidates_previous_qr_and_keeps_expiry(self):
        session = self.create()
        path = f"/sessions/{session['id']}/refresh-qr"
        rotated = self.faculty(path, body={})[1]
        self.assertNotEqual(rotated["qrToken"], session["qrToken"])
        self.assertEqual(rotated["expiresAt"], session["expiresAt"])
        self.assert_error(self.submit(session), 404, "invalid_qr")
        self.assertEqual(self.submit(rotated)[0], 201)

    def test_unknown_and_invalid_students_have_same_response(self):
        session = self.create()
        unknown = self.submit(session, roll="OTHER001")
        wrong = self.submit(session, credential="incorrect")
        self.assertEqual(unknown, wrong)
        self.assert_error(wrong, 401, "invalid_student")

    def test_student_rate_limit_applies_across_ips(self):
        session = self.create()
        for _ in range(8):
            self.assert_error(self.submit(session, credential="incorrect", ip=uuid4().hex), 401, "invalid_student")
        self.assert_error(self.submit(session, ip=uuid4().hex), 429, "rate_limited")

    def test_mark_is_persisted_and_duplicate_rejected(self):
        session = self.create()
        result = self.submit(session)
        self.assertEqual(result[0], 201, result)
        self.assert_error(self.submit(session), 409, "duplicate")
        actual = self.store.get(f"MARK#{session['id']}", "STUDENT#DEMO001")
        self.assertTrue(actual)
        self.assertNotIn("verifiedHash", actual)
        report = self.faculty(f"/sessions/{session['id']}/attendance")[1]
        self.assertEqual((report["present"], report["absent"]), (1, None))
        self.assertEqual([r["status"] for r in report["rows"]], ["Present", "Pending"])

    def test_concurrent_requests_write_only_once(self):
        session = self.create()
        with ThreadPoolExecutor(max_workers=2) as workers:
            results = list(workers.map(lambda _: self.submit(session), range(2)))
        self.assertEqual(sorted(result[0] for result in results), [201, 409], results)
        self.assertEqual(len(list(self.store.query(f"MARK#{session['id']}", "STUDENT#"))), 1)

    def test_close_and_rotation_after_validation_are_atomic_with_check_in(self):
        for action, status, error in (("close", 409, "closed"), ("refresh-qr", 404, "invalid_qr")):
            with self.subTest(action=action):
                session = self.create()
                real_write = Store.mark

                def race(store, *args):
                    result = self.faculty(f"/sessions/{session['id']}/{action}", body={})
                    self.assertEqual(result[0], 200, result)
                    return real_write(store, *args)

                with patch.object(Store, "mark", race):
                    self.assert_error(self.submit(session), status, error)
                self.assertFalse(list(self.store.query(f"MARK#{session['id']}", "STUDENT#")))

    def test_stats_and_student_percentages_use_completed_eligibility(self):
        done = self.create()
        self.assertEqual(self.submit(done)[0], 201)
        self.assertEqual(self.faculty(f"/sessions/{done['id']}/close", body={})[0], 200)
        active = self.create()
        self.assertEqual(self.submit(active, roll="DEMO002")[0], 201)
        cancelled = self.create()
        match = cancelled["id"].split(".")[1]
        row = self.store.get(self.course_pk, f"SESSION#{match}")
        self.store.put({**row, "state": "cancelled"})
        dashboard = self.faculty("/dashboard")[1]
        self.assertEqual((dashboard["totalStudents"], dashboard["totalSessions"]), (2, 3))
        self.assertEqual((dashboard["present"], dashboard["absent"], dashboard["average"]), (1, 1, 50.0))
        self.assertEqual(len(dashboard["active"]), 1)
        self.assertEqual(dashboard["trend"][0]["percentage"], 50)
        students = self.faculty("/students/summary", params={"courseId": self.course_id})[1]
        self.assertEqual([(row["eligible"], row["percentage"]) for row in students], [(1, 100.0), (1, 0.0)])
        self.store.put({
            "pk": self.course_pk, "sk": "STUDENT#DEMO003", "name": "New Student",
            "rollNumber": "DEMO003", "credentialHash": self.student_hash,
        })
        third = self.faculty("/students/DEMO003/attendance", params={"courseId": self.course_id})[1]
        self.assertEqual(third["eligible"], 0)
        self.assertIsNone(third["percentage"])

    def test_incomplete_roster_never_reports_verified_absences(self):
        course = self.store.get(self.course_pk, "META")
        self.store.put({**course, "completeRoster": False})
        session = self.create()
        self.assertEqual(self.submit(session)[0], 201)
        self.faculty(f"/sessions/{session['id']}/close", body={})
        result = self.faculty(f"/sessions/{session['id']}/attendance")[1]
        self.assertIsNone(result["absent"])
        self.assertEqual([row["status"] for row in result["rows"]], ["Present"])
        self.assertIsNone(self.faculty("/dashboard")[1]["average"])

    def test_csv_and_faculty_course_isolation(self):
        session = self.create(title="=spreadsheet formula")
        self.assertEqual(self.submit(session)[0], 201)
        self.faculty(f"/sessions/{session['id']}/close", body={})
        code, data = self.faculty("/reports/export", params={"sessionId": session["id"]})
        self.assertEqual(code, 200)
        rows = list(csv.DictReader(io.StringIO(data)))
        self.assertEqual([r["Status"] for r in rows], ["Present", "Absent"])
        self.assertEqual(rows[0]["Session"], "'=spreadsheet formula")
        other = self.login(self.other)
        self.assert_error(self.request(f"/sessions/{session['id']}", token=other), 404, "not_found")
        self.assert_error(self.request(f"/sessions/{session['id']}/attendance", token=other), 404, "not_found")
        self.assert_error(self.request("/reports/export", token=other, params={"sessionId": session["id"]}), 404, "not_found")
        self.assert_error(self.request("/dashboard", token=other, params={"courseId": self.course_id}), 404, "not_found")

    def test_request_validation_and_size(self):
        self.assert_error(self.faculty("/sessions", body={"title": 'x' * 5000}), 413, "body_too_large")
        self.assert_error(self.faculty("/sessions", body={
            "courseId": self.course_id, "title": "Invalid duration", "requestId": uuid4().hex, "duration": True,
        }), 400, "validation")
        self.assert_error(self.faculty("/sessions", body={
            "courseId": self.course_id, "title": "   ", "requestId": uuid4().hex, "duration": 10,
        }), 400, "validation")


    def student_token(self, roll="DEMO001"):
        code, payload = self.request("/student/login", body={
            "courseId": self.course_id, "rollNumber": roll, "credential": STUDENT_PASSWORD,
        })
        self.assertEqual(code, 200, payload)
        return payload["token"]

    def request_correction(self, session, token):
        return self.request("/student/corrections", token=token, body={
            "sessionId": session["id"], "reason": "I attended the lab and my network disconnected.",
        })

    def review(self, session, decision="approved", token=None):
        return self.request("/corrections/review", token=token or self.auth, body={
            "sessionId": session["id"], "rollNumber": "DEMO001",
            "decision": decision, "note": "I verified the lab sign-in record.",
        })

    def closed_session(self):
        session = self.create()
        self.assertEqual(self.faculty(f"/sessions/{session['id']}/close", body={})[0], 200)
        return session

    def test_student_sign_in_is_enrollment_scoped_and_revocable(self):
        self.assert_error(self.request("/student/login", body={
            "courseId": self.course_id, "rollNumber": "DEMO001", "credential": "incorrect",
        }), 401, "invalid_student")
        student = self.student_token()
        self.assert_error(self.faculty("/student/attendance"), 401, "unauthorized")
        self.assert_error(self.request("/dashboard", token=student), 401, "unauthorized")
        self.assertEqual(self.request("/student/attendance", token=student)[1]["rollNumber"], "DEMO001")
        self.assertEqual(self.request("/student/logout", token=student, body={})[0], 200)
        self.assert_error(self.request("/student/attendance", token=student), 401, "unauthorized")

    def test_correction_approval_updates_attendance_and_preserves_audit(self):
        session = self.closed_session()
        student = self.student_token()
        status, case = self.request_correction(session, student)
        self.assertEqual(status, 201, case)
        self.assertEqual(case["history"][0]["action"], "submitted")
        self.assert_error(self.request_correction(session, student), 409, "correction_exists")
        other = self.login(self.other)
        self.assert_error(self.review(session, token=other), 404, "not_found")
        self.assert_error(self.request("/corrections", token=other, params={"courseId": self.course_id}), 404, "not_found")
        code, approved = self.review(session)
        self.assertEqual(code, 200, approved)
        self.assertEqual([event["action"] for event in approved["history"]], ["submitted", "approved"])
        self.assertEqual((approved["history"][1]["before"], approved["history"][1]["after"]), ("Absent", "Present"))
        self.assert_error(self.review(session), 409, "correction_reviewed")
        code, student_view = self.request("/student/attendance", token=student)
        self.assertEqual(code, 200, student_view)
        self.assertEqual((student_view["attended"], student_view["eligible"]), (1, 1))
        self.assertEqual(student_view["sessions"][0]["source"], "correction")
        other_student = self.request("/student/attendance", token=self.student_token("DEMO002"))[1]
        self.assertIsNone(other_student["sessions"][0]["correction"])
        csv_data = self.faculty("/reports/export", params={"sessionId": session["id"]})[1]
        self.assertEqual(list(csv.DictReader(io.StringIO(csv_data)))[0]["Source"], "correction")

    def test_rejected_correction_does_not_create_a_mark(self):
        session = self.closed_session()
        student = self.student_token()
        self.assertEqual(self.request_correction(session, student)[0], 201)
        code, rejected = self.review(session, "rejected")
        self.assertEqual(code, 200, rejected)
        self.assertEqual(rejected["history"][1]["after"], "Absent")
        result = self.request("/student/attendance", token=student)[1]
        self.assertEqual((result["attended"], result["eligible"]), (0, 1))
        self.assertEqual(result["sessions"][0]["correction"]["decision"], "rejected")

    def test_correction_requires_a_completed_verified_absence(self):
        session = self.create()
        student = self.student_token()
        self.assert_error(self.request_correction(session, student), 409, "ineligible_correction")
        self.assertEqual(self.submit(session)[0], 201)
        self.assertEqual(self.faculty(f"/sessions/{session['id']}/close", body={})[0], 200)
        self.assert_error(self.request_correction(session, student), 409, "already_present")
        course = self.store.get(self.course_pk, "META")
        self.store.put({**course, "completeRoster": False})
        incomplete = self.closed_session()
        self.assert_error(self.request_correction(incomplete, student), 409, "ineligible_correction")
        self.assertEqual(self.request("/student/attendance", token=student)[1]["eligible"], 1)

    def test_two_reviewers_cannot_write_two_decisions(self):
        session = self.closed_session()
        self.assertEqual(self.request_correction(session, self.student_token())[0], 201)
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda decision: self.review(session, decision), ["approved", "rejected"]))
        self.assertEqual(sorted(code for code, _ in outcomes), [200, 409], outcomes)
        cases = self.faculty("/corrections", params={"courseId": self.course_id})[1]
        self.assertEqual(len(cases[0]["history"]), 2)
        mark = self.store.get(f"MARK#{session['id']}", "STUDENT#DEMO001")
        self.assertEqual(mark is not None, cases[0]["decision"] == "approved")

if __name__ == "__main__":
    unittest.main()
