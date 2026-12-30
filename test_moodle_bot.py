"""End-to-end tests against a fake Moodle and a fake Telegram on localhost."""
import argparse
import email
import json
import tempfile
import threading
import unittest
import urllib.parse
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import moodle_bot as bot

NOW = 1_800_000_000
H, D = 3600, 86400


class Fake:
    def reset(self):
        self.semester = "26271"
        self.sent, self.updates, self.files, self.file_status = [], [], [], None
        self.moodle_error = self.telegram_status = None
        self.reject_html = False
        self.submission = {"lastattempt": {"submission": {"status": "new"}}}
        self.courses = [{"id": 1, "fullname": "Maths &amp; Stats"}]
        self.contents = {1: [{"name": "Week 1", "modules": [self.module(10, "Notes 1", "n1.pdf")]}]}
        self.assignments = {1: [self.assignment(5, "Old work", NOW + 20 * D)]}
        self.forums, self.posts, self.quizzes, self.attempts = [], {}, [], []
        self.broken = set()
        self.file, self.file_requests = b"123456789", []

    @staticmethod
    def module(cmid, name, *files, modname="resource", t=1, **extra):
        return {"id": cmid, "name": name, "modname": modname, "url": f"http://x/{cmid}",
                "contents": [{"type": "file", "filename": f, "filepath": "/", "filesize": 9,
                              "timemodified": t} for f in files], **extra}

    @staticmethod
    def post(did, subject, message="Hi", created=NOW, **extra):
        return {"id": did + 1000, "discussion": did, "subject": subject, "message": message,
                "created": created, "userfullname": "Dr Lee", **extra}

    @staticmethod
    def quiz(qid, name, opens, closes):
        return {"id": qid, "course": 1, "coursemodule": qid + 100, "name": name,
                "timeopen": opens, "timeclose": closes}

    @staticmethod
    def assignment(aid, name, due, **extra):
        return {"id": aid, "cmid": aid + 100, "name": name, "duedate": due, "cutoffdate": 0,
                "allowsubmissionsfromdate": 0, "intro": "<p>Do it</p>", "introattachments": [], **extra}

    def moodle(self, q):
        if self.moodle_error:
            return {"exception": "x", "errorcode": self.moodle_error, "message": "bad"}
        f = q["wsfunction"]
        if f in self.broken:
            return {"exception": "x", "errorcode": "nope", "message": "bad"}
        if f == "mod_forum_get_forums_by_courses":
            return self.forums
        if f == "mod_forum_get_forum_discussions":
            return {"discussions": self.posts[int(q["forumid"])]}
        if f == "mod_quiz_get_quizzes_by_courses":
            return {"quizzes": self.quizzes}
        if f in ("mod_quiz_get_user_quiz_attempts", "mod_quiz_get_user_attempts"):
            return {"attempts": self.attempts}
        if f == "core_calendar_get_calendar_export_token":
            return {"token": "caltok"}
        if f == "core_webservice_get_site_info":
            return {"userid": 7}
        if f == "core_enrol_get_users_courses":
            return self.courses
        if f == "core_course_get_contents":
            return self.contents[int(q["courseid"])]
        if f == "mod_assign_get_assignments":
            ids = [int(v) for k, v in q.items() if k.startswith("courseids[")]
            return {"courses": [{"id": i, "assignments": self.assignments.get(i, [])} for i in ids]}
        if f == "mod_assign_get_submission_status":
            return self.submission


FAKE = Fake()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, data, status=200):
        self.send_response(status)
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    def do_GET(self):
        if self.path == "/":
            self.send_response(303)
            self.send_header("Location", f"/{FAKE.semester}/index.php")
            self.end_headers()
        elif "/calendar/export_execute.php?" in self.path:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"BEGIN:VCALENDAR\r\n")
        else:
            self.reply({})

    def do_POST(self):
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        if self.path.endswith("/sendDocument"):
            message = email.message_from_bytes(
                b"Content-Type: " + self.headers["Content-Type"].encode() + b"\r\n\r\n" + raw)
            parts = {p.get_param("name", header="Content-Disposition"): p for p in message.get_payload()}
            q = {k: p.get_payload(decode=True).decode() for k, p in parts.items() if k != "document"}
            if FAKE.file_status or FAKE.reject_html and "parse_mode" in q:
                return self.reply({"ok": False, "description": "bad"}, FAKE.file_status or 400)
            FAKE.files.append((parts["document"].get_filename(), parts["document"].get_payload(decode=True)))
            FAKE.sent.append(q["caption"])
            return self.reply({"ok": True, "result": {}})
        raw = raw.decode()
        q = dict(urllib.parse.parse_qsl(raw))
        if self.path.endswith("/login/token.php"):
            good = q["password"] == "test-pass" and q["service"] == "moodle_mobile_app"
            self.reply({"token": "tok"} if good else {"error": "Invalid login"})
        elif self.path.endswith("/webservice/rest/server.php"):
            self.reply(FAKE.moodle(q))
        elif "/pluginfile.php/" in self.path:
            FAKE.file_requests.append((self.path, q))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(FAKE.file)
        elif self.path.endswith("/getMe"):
            self.reply({"ok": True, "result": {"username": "fake_bot"}})
        elif self.path.endswith("/getUpdates"):
            self.reply({"ok": True, "result": FAKE.updates})
        elif FAKE.telegram_status:
            self.reply({"ok": False, "description": "down"}, FAKE.telegram_status)
        elif FAKE.reject_html and "parse_mode" in q:
            self.reply({"ok": False, "description": "can't parse"}, 400)
        else:
            FAKE.sent.append(q["text"])
            self.reply({"ok": True, "result": {}})


class BotTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        bot.log.disabled = True

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        FAKE.reset()
        base = f"http://127.0.0.1:{self.server.server_port}"
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for name, value in (("HOME", base), ("TELEGRAM", base), ("DATA", Path(tmp.name) / "data")):
            p = mock.patch.object(bot, name, value)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch("builtins.print")
        p.start()
        self.addCleanup(p.stop)
        bot.save_config({"telegram": {"token": "T", "chat_id": 1}, "sites": {
            "26271": {"url": base + "/26271", "token": "tok", "userid": 7}}})

    def scan(self, now=NOW):
        FAKE.sent.clear()
        self.ok = bot.scan(now)
        return "\n---\n".join(FAKE.sent)

    def login(self, password="test-pass", semester=None):
        with mock.patch("builtins.input", return_value="u"), \
                mock.patch("getpass.getpass", return_value=password):
            bot.cmd_login(mock.Mock(semester=semester))

    def test_first_scan_only_sends_summary_then_silence(self):
        out = self.scan()
        self.assertEqual(len(FAKE.sent), 1)
        self.assertIn("Watching 1 courses for 2026/2027 Sem 1", out)
        self.assertIn("Old work", out)
        self.assertEqual(self.scan(), "")

    def test_new_and_updated_notes(self):
        self.scan()
        mods = FAKE.contents[1][0]["modules"]
        mods.append(Fake.module(11, "Notes <2>", "n2.pdf"))
        out = self.scan()
        self.assertIn("New notes: <b>Notes &lt;2&gt;</b>", out)
        self.assertIn("Maths &amp; Stats", out)
        self.assertIn("n2.pdf", out)
        mods[0] = Fake.module(10, "Notes 1", "n1.pdf", "extra.pdf", t=2)
        out = self.scan()
        self.assertIn("Updated file: n1.pdf", out)
        self.assertIn("New file: extra.pdf", out)
        self.assertEqual(self.scan(), "")

    def test_locked_item_announced_when_it_opens(self):
        self.scan()
        m = Fake.module(12, "Secret", "s.pdf", uservisible=False)
        FAKE.contents[1][0]["modules"].append(m)
        self.assertEqual(self.scan(), "")
        m["uservisible"] = True
        self.assertIn("New notes: <b>Secret</b>", self.scan())

    def test_new_assignment_and_deadline_change(self):
        self.scan()
        a = Fake.assignment(6, "Lab 1", NOW + 10 * D, cutoffdate=NOW + 12 * D)
        FAKE.assignments[1].append(a)
        out = self.scan()
        self.assertIn("New assignment: <b>Lab 1</b>", out)
        self.assertIn(bot.when(NOW + 10 * D) + " (10d 0h left)", out)
        self.assertIn("Final cut-off: " + bot.when(NOW + 12 * D), out)
        a["duedate"] = NOW + 11 * D
        out = self.scan()
        self.assertIn("Deadline changed", out)
        self.assertIn("Old due date: " + bot.when(NOW + 10 * D), out)
        self.assertIn("New due date: " + bot.when(NOW + 11 * D), out)
        self.assertEqual(self.scan(), "")

    def test_changed_instructions_show_what_changed(self):
        a = FAKE.assignments[1][0]
        a["intro"] = "<p>Work alone.</p><p>Write a report.</p><p>Maximum 10 pages.</p><p>Use APA.</p>"
        self.scan()
        a["intro"] = ('<p>Work alone.</p><p>Write a report.</p><p>Maximum 8 pages &amp; a cover.</p><p>Use APA.</p>'
                      '<a href="https://example.com/form">Form</a>')
        out = self.scan()
        self.assertIn("Instructions changed", out)
        self.assertIn("Maximum 8 pages &amp; a cover.", out)
        self.assertIn("<s>Maximum 10 pages.</s>", out)
        self.assertIn("https://example.com/form", out)
        self.assertNotIn("Work alone", out)
        self.assertEqual(self.scan(), "")
        a["intro"] = ""
        self.assertIn("Removed:", self.scan())

    def test_instructions_saved_by_an_older_version(self):
        self.scan()

        def older():
            with bot.closing(bot.Store()) as store:
                saved = store.get("26271:assign:5")
                del saved["body"]
                store.set("26271:assign:5", saved)
                store.commit()
        older()
        self.assertEqual(self.scan(), "")           # upgrading is silent
        older()
        FAKE.assignments[1][0]["intro"] = "<p>Do it by hand</p>"
        self.assertIn("Now says:\nDo it by hand", self.scan())

    def test_malaysia_time(self):
        self.assertEqual(bot.when(1_800_000_000), "Fri 15 Jan 2027, 4:00 PM")

    def test_reminders_once_each_and_not_when_submitted(self):
        self.scan()
        due = NOW + 20 * D
        self.assertEqual(self.scan(due - 73 * H), "")
        self.assertIn("Not submitted yet", self.scan(due - 71 * H))
        self.assertEqual(self.scan(due - 70 * H), "")
        FAKE.submission = {"lastattempt": {"submission": {"status": "submitted"}}}
        self.assertEqual(self.scan(due - 23 * H), "")
        FAKE.submission = {"lastattempt": {"submission": {"status": "draft"}}}
        self.assertIn("Deadline soon", self.scan(due - 22 * H))
        self.assertEqual(self.scan(due - 21 * H), "")
        self.assertEqual(self.scan(due + H), "")

    def test_personal_extension_is_used(self):
        self.scan()
        due = NOW + 20 * D
        FAKE.submission["lastattempt"]["extensionduedate"] = due + 5 * D
        self.assertEqual(self.scan(due - H), "")
        self.assertIn(bot.when(due + 5 * D), self.scan(due + 3 * D))

    def test_urgent_new_assignment_has_no_duplicate_reminder(self):
        self.scan()
        FAKE.assignments[1].append(Fake.assignment(6, "Rush", NOW + 5 * H))
        self.assertEqual(self.scan().count("Rush"), 1)
        self.assertEqual(self.scan(NOW + H), "")

    def test_new_course_does_not_flood(self):
        self.scan()
        FAKE.courses.append({"id": 2, "fullname": "Physics"})
        FAKE.contents[2] = [{"name": "W1", "modules": [Fake.module(i, f"N{i}", "a") for i in range(20, 60)]}]
        out = self.scan()
        self.assertIn("Now watching this course", out)
        self.assertNotIn("New notes", out)

    def news(self):
        FAKE.forums = [{"id": 3, "cmid": 30, "course": 1, "type": "news", "intro": ""},
                       {"id": 4, "cmid": 40, "course": 1, "type": "general", "intro": ""}]
        FAKE.posts = {3: [Fake.post(1, "Old post", created=NOW - 9 * D)],
                      4: [Fake.post(2, "Student post")]}

    def test_announcements_new_and_edited(self):
        self.news()
        self.assertNotIn("post", self.scan())
        FAKE.posts[4].append(Fake.post(5, "Student again"))
        FAKE.posts[3].append(Fake.post(
            6, "Class <moved>", '<p>Room 5 &amp; 6</p><p>Join <a href="https://meet.google.com/abc">Meet</a>'
            '<a href="javascript:x">bad</a></p>', attachments=[{"filename": "map.pdf"}]))
        out = self.scan()
        self.assertIn("New announcement: <b>Class", out)
        self.assertIn("From: Dr Lee\nRoom 5 &amp; 6\nJoin Meet", out)
        self.assertIn('<a href="https://meet.google.com/abc">Meet</a>', out)
        self.assertIn("map.pdf", out)
        self.assertIn("discuss.php?d=6", out)
        self.assertNotIn("javascript", out)
        self.assertNotIn("Student", out)
        self.assertEqual(self.scan(), "")
        FAKE.posts[3][-1]["message"] = "Room 7"
        out = self.scan()
        self.assertIn("Announcement edited", out)
        self.assertIn("Room 7", out)

    def test_old_announcement_surfacing_late_is_silent(self):
        self.news()
        self.scan()
        FAKE.posts[3].append(Fake.post(7, "Ancient", created=NOW - 30 * D))
        self.assertEqual(self.scan(), "")

    def test_upgrading_does_not_flood(self):
        self.scan()                       # state from before these features
        bot_state = bot.Store()
        bot_state.db.execute("DELETE FROM seen WHERE key LIKE '%:base:news:%' OR key LIKE '%:base:quiz:%'")
        bot_state.commit()
        bot_state.close()
        self.news()
        FAKE.quizzes = [Fake.quiz(8, "Far quiz", NOW + 9 * D, NOW + 9 * D + H)]
        self.assertEqual(self.scan(), "")

    def test_new_forum_shows_its_text(self):
        self.scan()
        FAKE.forums = [{"id": 4, "cmid": 40, "course": 1, "type": "general",
                        "intro": '<p>Class at 8</p><a href="https://meet.google.com/x">Join</a>'}]
        FAKE.contents[1][0]["modules"].append(Fake.module(40, "Meet link", modname="forum"))
        out = self.scan()
        self.assertIn("Class at 8", out)
        self.assertIn("https://meet.google.com/x", out)

    def test_short_quiz_reminds_before_it_opens(self):
        opens = NOW + 20 * D
        FAKE.quizzes = [Fake.quiz(8, "Quiz 1", opens, opens + 11 * 60)]
        self.scan()
        self.assertEqual(self.scan(opens - 73 * H), "")
        out = self.scan(opens - 71 * H)
        self.assertIn("Quiz soon: <b>Quiz 1</b>", out)
        self.assertIn("Opens: " + bot.when(opens), out)
        self.assertIn("Not taken yet", out)
        self.assertEqual(self.scan(opens - 70 * H).count("Quiz 1"), 0)
        self.assertIn("Quiz 1", self.scan(opens - 23 * H))
        self.assertNotIn("Quiz 1", self.scan(opens + 60))
        self.assertNotIn("Quiz 1", self.scan(opens + D))

    def test_long_quiz_reminds_before_it_closes(self):
        closes = NOW + 20 * D
        FAKE.quizzes = [Fake.quiz(8, "Quiz 1", NOW - D, closes)]
        self.scan()
        self.assertEqual(self.scan(closes - 80 * H), "")
        out = self.scan(closes - 71 * H)
        self.assertIn("Quiz open now", out)
        self.assertIn("2d 23h left", out)

    def test_missed_quiz_reminder_sent_while_open(self):
        opens = NOW + 9 * D
        FAKE.quizzes = [Fake.quiz(8, "Quiz 1", opens, opens + 2 * H)]
        self.scan()
        self.assertIn("Quiz open now", self.scan(opens + H))

    def test_finished_quiz_has_no_reminder(self):
        opens = NOW + 9 * D
        FAKE.quizzes = [Fake.quiz(8, "Quiz 1", opens, opens + 9 * D)]
        FAKE.attempts = [{"state": "finished"}]
        self.scan()
        self.assertNotIn("Quiz 1", self.scan(opens + 9 * D - H))

    def test_old_moodle_quiz_function_is_used_as_fallback(self):
        FAKE.broken = {"mod_quiz_get_user_quiz_attempts"}
        FAKE.quizzes = [Fake.quiz(8, "Quiz 1", 0, NOW + H)]
        self.assertIn("Not taken yet", self.scan())

    def test_quiz_date_change_and_no_duplicate_for_new_quiz(self):
        self.scan()
        FAKE.quizzes = [Fake.quiz(8, "Quiz 1", NOW + H, NOW + 2 * H)]
        self.assertEqual(self.scan(), "")      # announced by the course contents instead
        FAKE.quizzes = [Fake.quiz(8, "Quiz 1", NOW + 9 * D, NOW + 9 * D + H)]
        out = self.scan()
        self.assertIn("Quiz dates changed", out)
        self.assertIn("Now: Opens: " + bot.when(NOW + 9 * D), out)
        self.assertEqual(self.scan(), "")

    def test_broken_extras_do_not_stop_notes(self):
        FAKE.broken = {"mod_forum_get_forums_by_courses", "mod_quiz_get_quizzes_by_courses"}
        self.scan()
        FAKE.contents[1][0]["modules"].append(Fake.module(11, "Still works", "a.pdf"))
        self.assertIn("Still works", self.scan())
        self.assertTrue(self.ok)

    def test_unreadable_part_alerts_once_and_when_it_recovers(self):
        self.scan()
        FAKE.broken = {"mod_quiz_get_quizzes_by_courses"}
        out = [self.scan(NOW + n * H) for n in range(5)]
        self.assertEqual([bool(x) for x in out], [False, False, True, False, False])
        self.assertIn("• quizzes", out[2])
        status = self.ask("/status")
        self.assertIn("quizzes", status)
        self.assertIn(bot.when(NOW), status)         # since the first failure
        self.assertIn("may be incomplete", self.due()[0])
        FAKE.broken = set()
        self.assertIn("Working again", self.scan())
        self.assertNotIn("quizzes", self.ask("/status"))
        FAKE.broken = {"mod_quiz_get_quizzes_by_courses"}
        self.scan()
        FAKE.broken = set()
        self.assertEqual(self.scan(), "")            # a short failure is not worth a message

    def test_due_warns_when_only_one_semester_is_unreadable(self):
        cfg = bot.load_config()
        cfg["sites"]["26272"] = {**cfg["sites"]["26271"], "url": bot.HOME + "/26272"}
        bot.save_config(cfg)
        real = bot.get_quizzes

        def get_quizzes(site, courses):
            if site["url"].endswith("26271"):
                raise bot.MoodleError("nope", "bad")
            return real(site, courses)
        with mock.patch.object(bot, "get_quizzes", get_quizzes):
            self.assertIn("may be incomplete", self.due()[0])

    def test_unreadable_course_is_named_unless_muted(self):
        FAKE.courses.append({"id": 2, "fullname": "Physics"})
        FAKE.contents[2] = []
        self.scan()
        real = FAKE.moodle

        def moodle(q):
            if q["wsfunction"] == "core_course_get_contents" and q["courseid"] == "2":
                return {"exception": "x", "errorcode": "nope", "message": "bad"}
            return real(q)
        with mock.patch.object(FAKE, "moodle", moodle):
            out = [self.scan() for _ in range(3)]
            self.assertIn("notes in Physics", out[2])
            self.ask("/mute course:2")
            self.assertEqual(self.scan(), "")        # muted, not "working again"
            self.assertNotIn("Physics", self.ask("/status"))

    def test_unchecked_part_is_not_called_working(self):
        one, every = "mod_forum_get_forum_discussions", "mod_forum_get_forums_by_courses"
        FAKE.forums = [{"id": 3, "cmid": 103, "course": 1, "type": "news", "name": "News", "intro": ""}]
        FAKE.posts = {3: []}
        self.scan()
        FAKE.broken = {one}
        self.assertIn("announcements in Maths", [self.scan() for _ in range(3)][2])
        FAKE.broken = {one, every}
        self.assertEqual(self.scan(), "")
        self.assertIn("announcements in Maths", self.ask("/status"))
        FAKE.broken = {one}
        self.assertEqual(self.scan(), "")
        FAKE.broken = set()
        self.assertIn("Working again", self.scan())

    def test_empty_summary_is_sent_if_it_may_be_incomplete(self):
        self.scan()
        self.set_config(digest_hour=0)
        FAKE.assignments[1] = []
        self.assertEqual(self.scan(NOW + D), "")
        FAKE.broken = {"mod_quiz_get_quizzes_by_courses"}
        self.assertIn("may be incomplete", self.scan(NOW + 2 * D))

    def test_status(self):
        with mock.patch.object(bot.time, "time", return_value=NOW + 25 * 60):
            self.assertIn("No scan recorded yet", self.ask("/status"))
            self.scan()
            self.assertIn("25 min ago", self.ask("/status"))
            FAKE.moodle_error = "invalidtoken"
            self.scan(NOW + 20 * 60)
            out = self.ask("/status")                # needs no answer from Moodle
        self.assertIn("The last scan failed, 5 min ago", out)
        self.assertIn("login --semester 26271", out)
        self.assertIn("Last good scan", out)
        FAKE.moodle_error = None
        self.set_config(scan_hours=2)
        self.scan()
        with mock.patch.object(bot.time, "time", return_value=NOW + 9 * H):
            self.assertIn("probably off or asleep", self.ask("/status"))

    def retry_due(self, now):
        with bot.closing(bot.Store()) as store:
            return bot.retry_due(store, bot.load_config(), now)

    def test_network_failure_is_retried_with_growing_waits(self):
        self.scan()
        self.assertFalse(self.retry_due(NOW + D))
        with mock.patch.object(bot, "get_courses", side_effect=bot.BotError("Network problem: x")):
            bot.scan(NOW)
            self.assertFalse(self.retry_due(NOW + 2 * 60))
            self.assertTrue(self.retry_due(NOW + 3 * 60))
            bot.scan(NOW + 3 * 60, retry=True)
            self.assertFalse(self.retry_due(NOW + 8 * 60))
            self.assertTrue(self.retry_due(NOW + 9 * 60))
            FAKE.sent.clear()
            for n in range(5):
                bot.scan(NOW + n * H, retry=True)
            self.assertEqual(FAKE.sent, [])         # retries alone never raise the alarm
            self.assertIn("tries again by itself", self.ask("/status"))
        FAKE.contents[1][0]["modules"].append(Fake.module(11, "Missed notes", "a.pdf"))
        FAKE.sent.clear()
        bot.scan(NOW + 6 * H, retry=True)
        self.assertIn("Missed notes", "".join(FAKE.sent))
        self.assertFalse(self.retry_due(NOW + D))

    def test_other_failures_are_not_retried(self):
        self.scan()
        for error in (bot.MoodleError("invalidtoken", "bad"), bot.MoodleError("sitemaintenance", "bad"), KeyError("x")):
            with self.subTest(error), mock.patch.object(bot, "get_courses", side_effect=error):
                bot.scan(NOW)
                self.assertFalse(self.retry_due(NOW + D))

    def test_listener_retries_once_the_network_is_back(self):
        class Stop(Exception):
            pass
        with mock.patch.object(bot, "get_courses", side_effect=bot.BotError("Network problem: x")):
            bot.scan(NOW)
        polls = [[], bot.BotError("Network problem: x"), [], [], Stop]      # the first answers setMyCommands
        with mock.patch.object(bot, "telegram", side_effect=polls), mock.patch.object(bot.time, "sleep"), \
                mock.patch.object(bot.time, "time", return_value=NOW + H), \
                mock.patch.object(bot.subprocess, "Popen") as start, self.assertRaises(Stop):
            bot.cmd_listen(None)
        start.assert_called_once()                  # not again at the next poll
        self.assertEqual(start.call_args[0][0][-2:], ["scan", "--retry"])

    def test_unexpected_errors_are_reported_too(self):
        self.scan()
        with mock.patch.object(bot, "check_quizzes", side_effect=KeyError("secret detail")):
            FAKE.quizzes = [Fake.quiz(8, "Q", NOW + D, NOW + D + H)]
            out = [self.scan() for _ in range(3)]
        self.assertFalse(self.ok)
        self.assertIn("last 3 Moodle scans failed", out[2])
        self.assertNotIn("secret detail", out[2])

    def test_telegram_outage_loses_nothing(self):
        self.scan()
        FAKE.contents[1][0]["modules"].append(Fake.module(11, "Late", "l.pdf"))
        FAKE.telegram_status = 500
        self.assertEqual(self.scan(), "")
        FAKE.telegram_status = None
        self.assertEqual(self.scan().count("New notes"), 1)
        self.assertEqual(self.scan(), "")

    def test_rejected_formatting_falls_back_to_plain_text(self):
        FAKE.reject_html = True
        out = self.scan()
        self.assertIn("Watching 1 courses", out)
        self.assertNotIn("<b>", out)

    def test_many_changes_are_split(self):
        self.scan()
        FAKE.contents[1][0]["modules"] += [Fake.module(i, "x" * 150 + str(i), "f" * 150) for i in range(100, 140)]
        out = self.scan()
        self.assertEqual(out.count("New notes"), 40)
        self.assertGreater(len(FAKE.sent), 1)
        self.assertTrue(all(len(m) < 4096 for m in FAKE.sent))

    def test_expired_token_alerts_once(self):
        self.scan()
        FAKE.moodle_error = "invalidtoken"
        self.assertIn("login --semester 26271", self.scan())
        self.assertFalse(self.ok)
        self.assertEqual(self.scan(), "")
        FAKE.moodle_error = None
        self.scan()
        FAKE.moodle_error = "invalidtoken"
        self.assertIn("expired", self.scan())

    def test_repeated_failures_alert_once(self):
        self.scan()
        FAKE.moodle_error = "sitemaintenance"
        out = [self.scan() for _ in range(8)]
        self.assertEqual([bool(x) for x in out], [False] * 2 + [True] + [False] * 5)

    def test_new_semester(self):
        self.scan()
        FAKE.semester = "26272"
        out = self.scan(NOW + D)
        self.assertIn("2026/2027 Sem 2", out)
        self.assertEqual(self.scan(NOW + 2 * D), "")
        with mock.patch.object(bot.time, "time", return_value=NOW + 2 * D):
            self.login()
        cfg = bot.load_config()
        self.assertEqual(cfg["sites"]["26271"]["retire_at"], NOW + 30 * D)
        self.assertNotIn("retire_at", cfg["sites"]["26272"])
        out = self.scan(NOW + 3 * D)
        self.assertEqual(len(FAKE.sent), 1)
        self.assertIn("Watching 1 courses for 2026/2027 Sem 2", out)
        FAKE.contents[1][0]["modules"].append(Fake.module(11, "Both", "b.pdf"))
        self.assertEqual(self.scan(NOW + 4 * D).count("New notes"), 2)
        FAKE.contents[1][0]["modules"].append(Fake.module(12, "One", "c.pdf"))
        self.assertEqual(self.scan(NOW + 31 * D).count("New notes"), 1)

    def test_login_never_saves_password(self):
        self.login()
        for f in bot.DATA.iterdir():
            self.assertNotIn(b"test-pass", f.read_bytes())
        with self.assertRaisesRegex(bot.BotError, "Invalid login"):
            self.login("wrong")

    def test_telegram_setup_ignores_strangers(self):
        FAKE.updates = [{"update_id": i, "message": {"chat": {"id": i, "type": "private", "first_name": n}}}
                        for i, n in ((50, "Stranger"), (51, "Me"))]
        with mock.patch("getpass.getpass", return_value="T2"), \
                mock.patch("builtins.input", side_effect=["n", "y"]):
            bot.cmd_telegram(None)
        self.assertEqual(bot.load_config()["telegram"], {"token": "T2", "chat_id": 51})

    def test_list_changes_nothing(self):
        bot.cmd_list(None)
        self.assertFalse((bot.DATA / "state.db").exists())
        self.assertEqual(FAKE.sent, [])

    def test_schedule_interval(self):
        for argv, hours in ((["schedule"], 2), (["schedule", "--hours", "6"], 6)):
            with mock.patch.object(bot, "powershell") as ps, mock.patch.object(bot, "setup_logging"):
                with mock.patch.object(bot.sys, "platform", "win32"):
                    self.assertEqual(bot.main(argv), 0)
            self.assertIn(f"New-TimeSpan -Hours {hours})", ps.call_args[0][0])

    # ---- mute, summary and Telegram commands ----

    def ask(self, text, chat=1):
        FAKE.sent.clear()
        bot.handle_updates(bot.load_config(), [{"update_id": 1, "message": {"chat": {"id": chat}, "text": text}}])
        return "\n".join(FAKE.sent)

    def set_config(self, **values):
        bot.save_config({**bot.load_config(), **values})

    def test_mute_assignment_stops_reminders_only(self):
        self.scan()
        self.assertIn("Muted: <b>Old work</b>", self.ask("/mute old WORK"))
        self.assertIn("assign:5", self.ask("/muted"))
        due = NOW + 20 * D
        self.assertEqual(self.scan(due - 10 * H), "")
        FAKE.assignments[1][0]["duedate"] = due + D
        self.assertIn("Deadline changed", self.scan(due - 9 * H))
        self.assertIn("Unmuted", self.ask("/unmute old work"))
        self.assertIn("Deadline soon", self.scan(due))
        self.assertIn("Nothing is muted", self.ask("/muted"))

    def test_mute_course_silences_it(self):
        self.scan()
        self.ask("/mute maths & stats")
        FAKE.contents[1][0]["modules"].append(Fake.module(11, "Quiet", "q.pdf"))
        self.assertEqual(self.scan(), "")
        self.ask("/unmute course:1")
        self.assertEqual(self.scan(), "")

    def test_mute_same_names_asks_for_id(self):
        FAKE.assignments[1].append(Fake.assignment(6, "Old work", NOW + 9 * D))
        out = self.ask("/mute old work")
        self.assertIn("assign:5", out)
        self.assertIn("assign:6", out)
        self.assertIn("Muted", self.ask("/mute assign:6"))
        self.assertIn("Nothing matches", self.ask("/mute zzz"))
        self.assertIn("Add a name", self.ask("/mute"))

    def test_mute_quiz(self):
        FAKE.quizzes = [Fake.quiz(8, "Quiz 1", NOW + 9 * D, NOW + 9 * D + H)]
        self.scan()
        self.ask("/mute quiz 1")
        self.assertNotIn("Quiz 1", self.scan(NOW + 8 * D + H))

    def due(self, now=NOW, days=14):
        with bot.closing(bot.Store()) as store:
            return bot.due_report(store, bot.load_config(), now, days, "T")

    def test_due_groups(self):
        # NOW is 4:00 PM on 15 January in Malaysia
        FAKE.assignments[1] = [
            Fake.assignment(1, "Late", NOW - D), Fake.assignment(2, "Ancient", NOW - 9 * D),
            Fake.assignment(3, "Midnight", NOW + 8 * H), Fake.assignment(4, "Next", NOW + 20 * H),
            Fake.assignment(5, "Week", NOW + 6 * D), Fake.assignment(6, "Far", NOW + 60 * D)]
        FAKE.quizzes = [Fake.quiz(8, "Quizzy", NOW + 3 * D, NOW + 3 * D + H)]
        text, count = self.due()
        self.assertEqual(count, 5)
        past, rest = text.split("Today")
        today, rest = rest.split("Tomorrow")
        tomorrow, later = rest.split("🟡", 1)
        self.assertIn("Late", past)
        self.assertIn("Midnight", today)
        self.assertIn("midnight tonight, <b>8h left</b> · Maths &amp; Stats", today)
        self.assertIn("was due Thu 14 Jan, 4:00 PM", past)
        self.assertIn("Quiz opens 4:00 PM", later)
        self.assertIn("(in 3 days)", later)
        self.assertIn("Next", tomorrow)
        self.assertLess(later.index("Quizzy"), later.index("Week"))
        self.assertNotIn("Ancient", text)
        self.assertNotIn("Far", text)

    def test_due_shows_a_double_post_once(self):
        FAKE.assignments[1] = [Fake.assignment(i, "Report", NOW + 3 * D) for i in (1, 2)]
        FAKE.assignments[1].append(Fake.assignment(3, "Report", NOW + 4 * D))
        text, count = self.due()
        self.assertEqual((count, text.count("• ")), (3, 2))
        self.assertIn("view.php?id=102\">copy 2</a>", text)
        self.assertIn("<b>T</b> (2)", text)

    def test_short_names(self):
        def name(full):
            return bot.course_name({"fullname": full})
        self.assertEqual(name("ABCD1234-01 KALKULUS LANJUTAN (ADVANCED CALCULUS)"), "Advanced Calculus")
        self.assertEqual(name("ABCD1235-03 X (SCIENCE AND SOCIETY)"), "Science and Society")
        self.assertEqual(name("ABCD1236 Kalkulus"), "Kalkulus")
        self.assertEqual(name("Maths &amp; Stats"), "Maths & Stats")
        self.assertEqual(bot.course_name({"shortname": "ABC1234"}), "ABC1234")
        course = {"shortname": "ABCD1237-01"}
        self.assertEqual(bot.short_title("ASSIGNMENT ABCD 1237 (SAMPLE TEST ON X)", course), "Assignment (sample test on x)")
        self.assertEqual(bot.short_title("ABCD1237", course), "ABCD1237")
        self.assertEqual(bot.short_title("Lab 1 MCQ", course), "Lab 1 MCQ")

    def test_due_hides_submitted(self):
        FAKE.submission = {"lastattempt": {"submission": {"status": "submitted"}}}
        text, count = self.due(days=30)
        self.assertEqual(count, 0)
        self.assertIn("Nothing unfinished", text)

    def test_digest_once_a_day_after_the_hour(self):
        self.set_config(digest_hour=8)
        FAKE.assignments[1] = [Fake.assignment(5, "Essay", NOW + 6 * D)]
        self.scan()
        midnight = NOW - 16 * H + D
        self.assertEqual(self.scan(midnight + 7 * H), "")
        out = self.scan(midnight + 9 * H)
        self.assertIn("Your UTM deadlines", out)
        self.assertIn("Essay", out)
        self.assertEqual(self.scan(midnight + 11 * H), "")
        self.assertIn("Essay", self.scan(midnight + D + 8 * H))

    def test_empty_digest_is_not_sent(self):
        self.set_config(digest_hour=0)
        FAKE.assignments = {}
        self.scan()
        self.assertEqual(self.scan(NOW + D), "")

    def test_commands_only_from_owner(self):
        self.assertEqual(self.ask("/due", chat=999), "")
        self.assertIn("/mute", self.ask("hello"))
        with mock.patch.object(bot.time, "time", return_value=NOW + 10 * D):
            self.assertIn("Old work", self.ask("/due@my_bot"))

    def test_command_errors_are_reported(self):
        FAKE.moodle_error = "invalidtoken"
        self.assertIn("❗", self.ask("/due"))

    def test_scan_from_telegram_runs_in_the_background(self):
        with mock.patch.object(bot.subprocess, "Popen") as start:
            self.assertIn("Checking Moodle", self.ask("/scan"))
        self.assertEqual(start.call_args[0][0][-2:], ["scan", "--telegram"])
        self.assertEqual(FAKE.file_requests, [])

    def background_scan(self):
        with mock.patch.object(bot, "setup_logging"):
            return bot.main(["scan", "--telegram"])

    def test_background_scan_reports_before_downloading(self):
        self.prepare_files()
        self.assertEqual(self.background_scan(), 0)
        done = next(i for i, t in enumerate(FAKE.sent) if "Moodle checked" in t)
        saved = next(i for i, t in enumerate(FAKE.sent) if "Saved 1 file" in t)
        self.assertLess(done, saved)
        FAKE.sent.clear()
        self.set_config(auto_download=False)
        self.assertEqual(self.background_scan(), 0)
        self.assertEqual(FAKE.sent, ["✅ Moodle checked. Nothing new."])

    def test_background_scan_reports_problems(self):
        with bot.closing(bot.sqlite3.connect(bot.DATA / "lock.db")) as lock:
            lock.execute("BEGIN EXCLUSIVE")
            self.assertEqual(self.background_scan(), 1)
        self.assertIn("already running", FAKE.sent[-1])
        with mock.patch.object(bot, "scan", side_effect=ValueError("secret detail")):
            self.assertEqual(self.background_scan(), 1)
        self.assertIn("Something went wrong", FAKE.sent[-1])
        self.assertNotIn("secret detail", FAKE.sent[-1])

    def test_settings_from_telegram(self):
        self.assertIn("Videos: <b>on</b>", self.ask("/settings"))
        self.assertIn("Videos: <b>off</b>", self.ask("/videos off"))
        self.assertIs(bot.load_config()["download_videos"], False)
        self.assertIn("downloads: <b>on</b>", self.ask("/autodownload ON"))
        self.assertIs(bot.load_config()["auto_download"], True)
        before = bot.load_config()
        self.assertIn("/videos on", self.ask("/videos maybe"))
        self.assertEqual(self.ask("/videos on", chat=999), "")
        self.assertEqual(bot.load_config(), before)

    def test_folder_is_only_shown_in_telegram(self):
        before = bot.load_config()
        out = self.ask(f"/folder {bot.DATA.parent}")
        self.assertIn("savefolder", out)
        self.assertEqual(bot.load_config(), before)

    def test_bot_files_are_never_searched_or_sent(self):
        root = bot.DATA.parent
        (root / "notes.txt").write_text("contour")
        self.set_config(download_folder=str(root))          # the bot is inside the download folder
        out = self.find("config")
        self.assertIn("nothing found", out)
        self.assertIn("notes.txt", self.find("contour"))
        with bot.closing(bot.open_index()) as db:           # not even if it was listed before
            db.execute("INSERT INTO files(id,path) VALUES(99,?)", (str(bot.DATA / "config.json"),))
            db.commit()
        self.assertIn("no longer there", self.find("--send", "99"))
        self.assertEqual(FAKE.files, [])
        self.set_config(course_folders={"26271": {"1": str(bot.DATA)}}, download_folder=str(root / "none"))
        self.assertIn("no course files", self.find("config"))
        for private in (bot.DATA, bot.DATA / "x", Path(bot.__file__).parent):
            self.assertIn("Nothing was changed", bot.change_folder(str(private)))

    def test_change_the_download_folder(self):
        old, new = bot.DATA.parent / "old", bot.DATA.parent / "My Notes" / "Sem 1"
        self.set_config(download_folder=str(old), auto_download=True)
        old.mkdir()
        self.assertIn(str(old.name), self.ask("/folder"))
        out = bot.change_folder(f'"{new}"')
        self.assertIn("did not exist, so I made it", out)
        self.assertIn("move what is inside", out)
        self.assertEqual(Path(bot.load_config()["download_folder"]), new.resolve())
        self.assertEqual(list(new.iterdir()), [])
        self.assertIn("Sem 1", self.ask("/settings"))
        self.assertIn("Already set", bot.change_folder(str(new)))
        before = bot.load_config()
        (bot.DATA.parent / "file.txt").write_text("x")
        for bad in ("Notes", "../x", str(bot.DATA.parent / "file.txt"), str(bot.DATA.parent / "file.txt" / "x"), "/a\0b"):
            with self.subTest(bad):
                self.assertIn("Nothing was changed", bot.change_folder(bad))
        self.assertEqual(bot.load_config(), before)

    def test_moved_course_folder_is_used(self):
        self.prepare_files()
        root = bot.DATA.parent / "notes"
        cfg, course = bot.load_config(), {"id": 1, "fullname": "Maths &amp; Stats"}
        usual = root / "2026-2027 Sem 1" / "Maths & Stats"

        def home():
            return bot.course_home(cfg, "26271", course)
        self.assertEqual(home(), usual)                 # nothing there yet
        (root / "2025-2026 Sem 1" / "Maths & Stats").mkdir(parents=True)
        self.assertEqual(home(), usual)                 # an earlier semester
        (root / "Year 3" / "Maths & Stats").mkdir(parents=True)
        self.assertEqual(home(), root / "Year 3" / "Maths & Stats")
        self.scan()
        self.assertEqual(self.downloads(), ["Year 3/Maths & Stats/Week 1/n1.pdf"])
        (root / "Backup" / "Maths & Stats").mkdir(parents=True)
        self.assertEqual(home(), usual)                 # not clear which one
        usual.mkdir(parents=True)
        (root / "Backup" / "Maths & Stats").rmdir()
        self.assertEqual(home(), usual)
        (root / "Maths & Stats").mkdir()
        self.assertEqual(home(), root / "Maths & Stats")

    def test_new_folder_gets_the_next_files(self):
        self.prepare_files()
        self.scan()
        new = bot.DATA.parent / "new"
        with mock.patch.object(bot, "setup_logging"):
            self.assertEqual(bot.main(["savefolder", str(new)]), 0)
        self.assertEqual(self.scan(), "")
        FAKE.contents[1][0]["modules"].append(Fake.module(11, "More", "n2.pdf"))
        FAKE.contents[1][0]["modules"][1]["contents"][0]["fileurl"] = (
            bot.HOME + "/26271/webservice/pluginfile.php/1/b")
        self.scan()
        self.assertEqual([p.name for p in new.rglob("*.pdf")], ["n2.pdf"])

    def listen(self, *polls, terminal=False):
        """Run the listener until the polls are used up. A function is called before its poll returns nothing."""
        class Stop(Exception):
            pass
        calls, polls = [], iter(polls)

        def telegram(token, method, **params):
            calls.append(method)
            if method != "getUpdates":
                return {}
            step = next(polls, Stop)
            if step is Stop:
                raise Stop
            return step() or [] if callable(step) else step
        with mock.patch.object(bot, "telegram", telegram), mock.patch.object(bot.sys, "stdout") as out:
            out.isatty.return_value = terminal
            try:
                bot.cmd_listen(None)
                return "restarted", calls
            except Stop:
                return "running", calls

    def test_listener_restarts_after_an_update(self):
        program = bot.DATA.parent / "program.py"
        program.write_text("a = 1")
        message = [{"update_id": 1, "message": {"chat": {"id": 1}, "text": "/help"}}]
        with mock.patch.object(bot, "__file__", str(program)):
            self.assertEqual(self.listen([], [], [])[0], "running")
            state, calls = self.listen([], lambda: program.write_text("a = 22") and None, [], [], [])
            self.assertEqual((state, calls.count("getUpdates")), ("restarted", 3))
            state, calls = self.listen([])                       # the new version says so, once
            self.assertEqual(calls.count("sendMessage"), 1)
            self.assertNotIn("sendMessage", self.listen([])[1])
            # Half-written code is left alone, and a command is confirmed to Telegram first.
            self.assertEqual(self.listen(lambda: program.write_text("a = (") and None, [], [])[0], "running")
            state, calls = self.listen(lambda: program.write_text("a = 333") and None, message, [], [], [])
            self.assertEqual((state, calls.count("getUpdates")), ("restarted", 3))
            self.assertEqual(self.listen(lambda: program.write_text("a = 4444") and None, [], [], terminal=True)[0],
                             "running")

    def test_switches_keep_changes_made_on_the_computer(self):
        old = bot.load_config()
        self.set_config(download_folder="/new")
        bot.answer(old, "/videos off")
        self.assertEqual(bot.load_config()["download_folder"], "/new")

    def test_settings_apply_during_a_download(self):
        for change, expected in (({"download_videos": False}, ["a.pdf", "c.pdf"]), ({"auto_download": False}, ["a.pdf"])):
            with self.subTest(change), tempfile.TemporaryDirectory() as folder:
                self.set_config(auto_download=True, download_videos=True, download_folder=folder)
                url = bot.HOME + "/26271/webservice/pluginfile.php/1/a"
                files = [({"id": 1, "fullname": "C"}, "S", 77, {"filename": n, "filesize": 9, "timemodified": 1,
                         "fileurl": url}) for n in ("a.pdf", "b.mp4", "c.pdf")]
                real = bot.fetch_file

                def fetch(*a):
                    real(*a)
                    self.set_config(**change)
                cfg = bot.load_config()
                with bot.closing(bot.Store()) as store, mock.patch.object(bot, "fetch_file", fetch):
                    store.db.execute("DELETE FROM seen")
                    saved, _ = bot.download_files(store, "26271", cfg["sites"]["26271"], cfg, files, 60)
                self.assertEqual([p.name for p in saved], expected)

    def test_busy_database_is_reported(self):
        with mock.patch.object(bot, "mute", side_effect=bot.sqlite3.OperationalError("database is locked")):
            self.assertIn("Try again in a minute", self.ask("/mute x"))

    def test_config_survives_a_brief_windows_lock(self):
        tries = mock.Mock(side_effect=[PermissionError, PermissionError, "ok"])
        self.assertEqual(bot.patiently(tries), "ok")

    def test_long_replies_are_split(self):
        parts = bot.split_lines("\n".join(["<b>" + "x" * 90 + "</b>"] * 200))
        self.assertGreater(len(parts), 1)
        self.assertTrue(all(len(p) <= bot.MESSAGE_LIMIT and p.count("<b>") == p.count("</b>") for p in parts))

    # ---- downloads and calendar ----

    def downloads(self):
        root = bot.DATA.parent / "notes"
        return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())

    def prepare_files(self, url="{site}/webservice/pluginfile.php/1/a?forcedownload=1", **extra):
        self.set_config(auto_download=True, download_folder=str(bot.DATA.parent / "notes"))
        f = FAKE.contents[1][0]["modules"][0]["contents"][0]
        f.update(fileurl=url.format(site=bot.HOME + "/26271"), **extra)
        return f

    def test_auto_download_update_and_no_overwrite(self):
        f = self.prepare_files()
        self.scan()
        base = "2026-2027 Sem 1/Maths & Stats/Week 1/"
        self.assertEqual(self.downloads(), [base + "n1.pdf"])
        path, q = FAKE.file_requests[0]
        self.assertNotIn("tok", path)              # the token is not in the address
        self.assertEqual(q["token"], "tok")
        self.scan()
        self.assertEqual(len(FAKE.file_requests), 1)
        (bot.DATA.parent / "notes" / base / "n1.pdf").write_text("my own notes")
        f["timemodified"] = NOW
        self.scan()
        self.assertEqual(self.downloads(), [base + "n1 (updated 2027-01-15).pdf", base + "n1.pdf"])
        self.assertEqual((bot.DATA.parent / "notes" / base / "n1.pdf").read_text(), "my own notes")

    def link_course(self):
        """A user's own course folder with one large, one small and one annotated file."""
        mine = bot.DATA.parent / "My Maths"
        mine.mkdir()
        self.set_config(auto_download=True, course_folders={"26271": {"1": str(mine)}})
        (mine / "renamed by me.pdf").write_bytes(b"x" * 30_000)
        (mine / "Small_data (1).txt").write_bytes(b"123456789")
        (mine / "slides.pdf").write_bytes(b"my annotated copy")
        files = [("big.pdf", 30_000), ("small data.txt", 9), ("other.txt", 9), ("slides.pdf", 9), ("clip.MP4", 9)]
        url = bot.HOME + "/26271/webservice/pluginfile.php/1/a"
        FAKE.contents[1][0]["modules"] = [Fake.module(10, "Files", modname="folder")]
        FAKE.contents[1][0]["modules"][0]["contents"] = [
            {"type": "file", "filename": n, "filepath": "/", "filesize": z, "timemodified": 1, "fileurl": url}
            for n, z in files]
        return mine

    def tree(self, folder):
        return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())

    def test_linked_folder_gets_only_missing_files(self):
        mine = self.link_course()
        self.set_config(download_videos=False)
        out = self.scan()
        added = ["Moodle/Week 1/other.txt", "Moodle/Week 1/slides.pdf"]
        self.assertEqual(self.tree(mine), sorted(added + ["renamed by me.pdf", "Small_data (1).txt", "slides.pdf"]))
        self.assertEqual((mine / "slides.pdf").read_bytes(), b"my annotated copy")
        self.assertIn("Saved 2 file(s)", out)
        self.assertEqual(self.scan(), "")
        self.set_config(download_videos=True)
        self.scan()
        self.assertIn("Moodle/Week 1/clip.MP4", self.tree(mine))

    def test_missing_linked_folder_is_not_created(self):
        mine = self.link_course()
        self.set_config(course_folders={"26271": {"1": str(mine / "gone")}})
        self.scan()
        self.assertFalse((mine / "gone").exists())
        self.assertEqual(FAKE.file_requests, [])

    def test_dry_run_changes_nothing(self):
        mine = self.link_course()
        before = self.tree(mine)
        with mock.patch.object(bot, "setup_logging"):
            self.assertEqual(bot.main(["download", "--dry-run"]), 0)
        self.assertEqual(self.tree(mine), before)
        self.assertEqual(FAKE.file_requests, [])
        with bot.closing(bot.Store()) as store:
            self.assertEqual(store.items(""), {})

    def test_folder_command(self):
        folder = bot.DATA.parent
        bot.cmd_folder(mock.Mock(course="maths", path=str(folder)))
        self.assertEqual(bot.load_config()["course_folders"]["26271"], {"1": str(folder.resolve())})
        with self.assertRaisesRegex(bot.BotError, "does not exist"):
            bot.cmd_folder(mock.Mock(course="maths", path=str(folder / "nope")))
        with self.assertRaisesRegex(bot.BotError, "0 courses"):
            bot.cmd_folder(mock.Mock(course="zzz", path=str(folder)))
        bot.cmd_folder(mock.Mock(course="maths", path="off"))
        self.assertEqual(bot.load_config()["course_folders"]["26271"], {})

    def test_token_never_goes_to_another_site(self):
        for url in ("http://evil.example/webservice/pluginfile.php/1/a", bot.HOME + "/other/page",
                    bot.HOME + "/26271.evil.example/webservice/pluginfile.php/1"):
            with self.subTest(url), self.assertRaisesRegex(bot.BotError, "not a file"):
                bot.fetch_file({"url": bot.HOME + "/26271", "token": "tok"}, url, 1, bot.DATA / "x")
        self.assertEqual(FAKE.file_requests, [])

    def test_incomplete_and_oversized_files(self):
        f = self.prepare_files()
        FAKE.file = b"123"
        self.scan()
        self.assertEqual(self.downloads(), [])
        FAKE.file = b"123456789"
        self.scan()
        self.assertEqual(len(self.downloads()), 1)
        f.update(filesize=(bot.MAX_FILE_MB << 20) + 1, timemodified=5)
        self.scan()
        self.assertEqual(len(self.downloads()), 1)

    def test_hostile_names_stay_inside_the_folder(self):
        self.prepare_files(filename="..\\..\\evil?.pdf", filepath="/../../CON/")
        self.scan()
        found = self.downloads()
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].startswith("2026-2027 Sem 1/Maths & Stats/Week 1/Untitled/Untitled/_CON/"))
        self.assertTrue(found[0].endswith("/evil.pdf"), found[0])

    def test_calendar_link(self):
        with mock.patch("builtins.print") as out:
            bot.cmd_calendar(None)
        self.assertIn("authtoken=caltok", out.call_args_list[0][0][0])

    # ---- setup and scheduling ----

    def test_setup_from_nothing(self):
        (bot.DATA / "config.json").unlink()
        FAKE.updates = [{"update_id": 1, "message": {"chat": {"id": 9, "type": "private", "first_name": "Me"}}}]
        with mock.patch("getpass.getpass", side_effect=["T", "wrong", "test-pass"]), \
                mock.patch("builtins.input", side_effect=["y", "u", "u", "7", "n", "y"]), \
                mock.patch.object(bot, "install_job") as install, mock.patch.object(bot, "remove_job"):
            bot.cmd_setup(None)
        cfg = bot.load_config()
        self.assertEqual((cfg["digest_hour"], cfg["auto_download"], cfg["scan_hours"]), (7, False, 2))
        self.assertIn("26271", cfg["sites"])
        self.assertEqual([c[0][0]["command"] for c in install.call_args_list], ["scan", "listen"])

    def test_listener_has_its_own_log(self):
        for command, name in (("listen", "listener.log"), ("muted", "bot.log")):
            with mock.patch.object(bot, "setup_logging") as log, mock.patch.object(bot, "cmd_listen"):
                bot.main([command])
            log.assert_called_once_with(name)

    def test_windows_tasks(self):
        text = bot.windows_task(bot.job("N", "scan", hours=2, daily=8))[0]
        self.assertIn("-Daily -At '08:00'", text)
        text = bot.windows_task(bot.job("N", "listen", always=True))[0]
        self.assertIn("-Minutes 5", text)
        self.assertIn("[TimeSpan]::Zero", text)

    def test_mac_plist(self):
        data = bot.plistlib.loads(bot.mac_plist(bot.job("UTM Moodle Bot", "scan", hours=2, daily=8)))
        self.assertEqual((data["StartInterval"], data["StartCalendarInterval"]["Hour"]), (7200, 8))
        self.assertEqual(data["ProgramArguments"][-1], "scan")
        self.assertTrue(bot.plistlib.loads(bot.mac_plist(bot.job("L", "listen", always=True)))["KeepAlive"])

    def test_linux_units(self):
        units = bot.linux_units(bot.job("UTM Moodle Bot", "scan", hours=3, daily=8))
        self.assertIn("OnUnitActiveSec=3h", units["timer"])
        self.assertIn("OnCalendar=*-*-* 08:00:00", units["timer"])
        units = bot.linux_units({**bot.job("L", "listen", always=True), "script": "/home/a b/100%/m.py"})
        self.assertNotIn("timer", units)
        self.assertIn('"/home/a b/100%%/m.py" listen', units["service"])

    def draft(self, *name, answer=r"\section*{Questions as I read them}", linked=True, kind="draft", latex=None):
        """Run draft or guide with a fake Claude and LaTeX. Returns (course folder, files Claude saw).

        answer: one reply or a list of replies. latex: the log of each run, or None if LaTeX is missing."""
        folder, seen = Path(bot.DATA).parent / "My course", {"prompts": [], "tex": []}
        folder.mkdir(exist_ok=True)
        if linked:
            cfg = bot.load_config()
            cfg["course_folders"] = {"26271": {"1": str(folder)}}
            bot.save_config(cfg)
        answers, logs = list(answer) if isinstance(answer, list) else [answer], list(latex or [])

        def run(command, **kw):
            root = Path(kw["cwd"])
            self.assertEqual(str(root), bot.os.path.realpath(root))     # never a short Windows path
            if command[0] == "xelatex":
                self.assertIn("-no-shell-escape", command)
                self.assertEqual(kw["env"]["openin_any"], "p")
                seen["tex"].append((root / "document.tex").read_text("utf-8"))
                text = logs.pop(0) if logs else ""
                (root / "document.log").write_text(text, "utf-8")
                if "no pdf" not in text:
                    (root / "document.pdf").write_bytes(b"%PDF " + str(len(seen["tex"])).encode())
                return mock.Mock(returncode=int(text.startswith("! ")))
            seen.setdefault("files", {p.relative_to(root).as_posix(): p.read_bytes()
                                      for p in root.rglob("*") if p.is_file()})
            seen["command"] = command
            seen["prompts"].append(kw["input"])
            reply = answers.pop(0)
            if isinstance(reply, Exception):
                raise reply
            return mock.Mock(stdout=reply if reply.startswith("{") else json.dumps({"result": reply}), stderr="")
        with mock.patch.object(bot, "claude_program", return_value="claude"), \
                mock.patch.object(bot, "pdf_path", return_value=None), \
                mock.patch.object(bot.shutil, "which", return_value=None if latex is None else "xelatex"), \
                mock.patch.object(bot.subprocess, "run", run):
            bot.cmd_document(argparse.Namespace(command=kind, name=list(name), telegram=True, note="group 1"))
        return folder, seen

    def test_draft_uses_brief_and_notes_and_never_overwrites(self):
        folder = Path(bot.DATA).parent / "My course"
        (folder / "Week 1").mkdir(parents=True)
        (folder / "Week 1" / "n.pdf").write_bytes(b"notes")
        (folder / "film.mp4").write_bytes(b"no")
        (folder / "AI Drafts").mkdir()
        (folder / "AI Drafts" / "old.md").write_text("old")
        with zipfile.ZipFile(folder / "w.docx", "w") as z:
            z.writestr("word/document.xml", "<w:p><w:t>A &amp; B</w:t></w:p><w:p>C</w:p>")
        FAKE.assignments[1][0]["introattachments"] = [
            {"filename": "../Q 1.pdf", "filesize": 9, "fileurl": bot.HOME + "/26271/webservice/pluginfile.php/1/q.pdf"},
            {"filename": "data.xyz", "filesize": 9, "fileurl": bot.HOME + "/26271/webservice/pluginfile.php/1/d"}]
        _, run = self.draft("old", "work")
        seen = run["files"]
        self.assertEqual(seen["assignment/1-Q 1.pdf"], b"123456789")
        self.assertIn(b"Do it", seen["assignment/moodle-page.txt"])
        self.assertEqual(seen["notes/Week 1/n.pdf"], b"notes")
        self.assertEqual(seen["notes/w.docx.txt"].decode().splitlines()[:2], ["A & B", "C"])
        self.assertEqual(seen["assignment/student-note.txt"], b"group 1")
        self.assertEqual(len(seen), 5)              # nothing else, including videos and old drafts
        self.assertEqual(run["command"][run["command"].index("--tools") + 1], "Read,Glob,Grep")
        self.assertIn("--restricted", run["command"])
        self.assertIn("Draft ready: Old work", FAKE.sent[-1])
        self.assertIn("could not read data.xyz", FAKE.sent[-1])
        first = folder / "AI Drafts" / "Old work - AI draft.tex"
        self.assertIn("AI-generated", first.read_text("utf-8"))
        first.write_text("mine")
        self.draft("assign:5")
        self.assertEqual(first.read_text(), "mine")
        self.assertTrue((folder / "AI Drafts" / "Old work - AI draft (2).tex").exists())

    def test_draft_failures_are_reported_and_save_nothing(self):
        for answer, words in ((json.dumps({"is_error": True, "result": "Please log in"}), "Please log in"),
                              (json.dumps({"result": ""}), "empty answer"),
                              ("{broken", "could not write"),
                              ("CANNOT READ: the PDF is empty", "the PDF is empty"),
                              (bot.subprocess.TimeoutExpired("claude", 1), "did not finish")):
            folder, _ = self.draft("Old work", answer=answer)
            self.assertIn("No draft was written", FAKE.sent[-1])
            self.assertIn(words, FAKE.sent[-1])
            self.assertFalse((folder / "AI Drafts").exists())

    def test_draft_stops_if_the_brief_cannot_be_downloaded(self):
        FAKE.assignments[1][0]["introattachments"] = [
            {"filename": "q.pdf", "filesize": 5, "fileurl": bot.HOME + "/26271/webservice/pluginfile.php/1/q.pdf"}]
        _, seen = self.draft("Old work")
        self.assertEqual(seen["prompts"], [])
        self.assertIn("Could not download q.pdf", FAKE.sent[-1])

    def test_draft_notes_limit_prefers_documents(self):
        folder = Path(bot.DATA).parent / "My course"
        folder.mkdir()
        (folder / "a.pdf").write_bytes(b"1")
        (folder / "newer.csv").write_bytes(b"2")
        with mock.patch.object(bot, "DRAFT_NOTES", (1, 100)):
            _, seen = self.draft("Old work")
        self.assertEqual([k for k in seen["files"] if k.startswith("notes/")], ["notes/a.pdf"])

    def test_pdf_tool_without_jpeg_is_passed_over(self):
        sep = bot.os.pathsep
        help_text = {"bad/pdftoppm": b"-png : x", "good/pdftoppm": b"-jpeg : x"}
        with mock.patch.dict(bot.os.environ, {"PATH": f"none{sep}bad{sep}good"}), \
                mock.patch.object(bot.shutil, "which", lambda n, path: None if path == "none" else f"{path}/{n}"), \
                mock.patch.object(bot.subprocess, "run",
                                  lambda c, **k: mock.Mock(stdout=b"", stderr=help_text[c[0]])):
            self.assertEqual(bot.pdf_path(), f"good{sep}none{sep}bad{sep}good")
            help_text["good/pdftoppm"] = b""
            self.assertIsNone(bot.pdf_path())

    def test_notice_text_is_shown(self):
        self.scan()
        quiz = Fake.module(30, "Quiz MCQ", modname="label", description=(
            '<h4>Quiz (10%)</h4><p>Date: 19 January, <a href="https://x.my/a">map</a></p><p>A &lt; B</p>'))
        FAKE.contents[1][0]["modules"].append(quiz)
        out = self.scan()
        for words in ("New notice", "Quiz (10%)\nDate: 19 January, map\nA &lt; B", "https://x.my/a"):
            self.assertIn(words, out)
        self.assertEqual(self.scan(), "")
        quiz["description"] = "<p>Quiz (10%)</p><p>Date: 26 January &amp; later</p><p>A &lt; B</p>"
        out = self.scan()
        self.assertIn("Now says:\nQuiz (10%)\nDate: 26 January &amp; later\n", out)
        self.assertIn("<s>Date: 19 January, map</s>", out)
        self.assertNotIn("A &lt; B", out)

    def test_notice_saved_by_an_older_version(self):
        text = Fake.module(30, "Quiz", modname="label", description="<p>Date: 1</p>")
        FAKE.contents[1][0]["modules"].append(text)
        self.scan()

        def older():
            with bot.closing(bot.Store()) as store:
                old = store.get("26271:mod:30")
                del old["body"]
                store.set("26271:mod:30", old)
                store.commit()
        older()
        self.assertEqual(self.scan(), "")
        older()
        text["description"] = "<p>Date: 2</p>"
        self.assertIn("Now says:\nDate: 2", self.scan())

    def test_section_text(self):
        week = FAKE.contents[1][0]
        week.update(id=70, section=3, summary="<p>Hypothesis tests</p>")
        FAKE.contents[1].append({"id": 71, "section": 4, "name": "Week 2", "summary": "", "modules": []})
        self.assertNotIn("Hypothesis", self.scan())
        week["summary"] = "<p>Hypothesis   tests</p>"             # only spacing
        self.assertEqual(self.scan(), "")
        week["summary"] += "<p>QUIZ 2 (5%)<br>TUESDAY 29 DEC</p>"
        FAKE.contents[1][1]["summary"] = "<p>Bring a calculator</p>"
        out = self.scan()
        self.assertIn("Section text updated: <b>Week 1</b>\nNow says:\nHypothesis tests\nQUIZ 2 (5%)\nTUESDAY 29 DEC\n", out)
        self.assertIn("New section text: <b>Week 2</b>\nBring a calculator", out)
        self.assertIn("#section-3", out)
        self.assertEqual(self.scan(), "")
        week["summary"] = "<p>Hypothesis tests</p>"
        self.assertIn("<s>QUIZ 2 (5%)\nTUESDAY 29 DEC</s>", self.scan())
        week["summary"] = "<p>x</p>"
        week["uservisible"] = False
        self.assertEqual(self.scan(), "")

    def test_section_text_starts_silently_after_an_upgrade(self):
        self.scan()
        FAKE.contents[1][0].update(id=70, summary="<p>Old text</p>")
        with bot.closing(bot.Store()) as store:
            store.db.execute("DELETE FROM seen WHERE key LIKE '%:base:sections:%'")
            store.commit()
        self.assertEqual(self.scan(), "")

    def test_latex_body_is_cleaned(self):
        self.assertEqual(bot.latex_body("I read it; here it is.\n\n\\section*{T}\nBody"), "\\section*{T}\nBody")
        self.assertEqual(bot.latex_body("```latex\n\\airule{No AI}\nBody\n```"), "\\airule{No AI}\nBody")
        self.assertEqual(bot.latex_body("\\documentclass{x}\\begin{document}\nA\n\\end{document}\nBye"), "A")
        self.assertEqual(bot.tex_escape("A_1 50% & {x} \\y"), r"A\_1 50\% \& \{x\} \textbackslash{}y")

    def test_draft_pdf_is_sent_to_telegram(self):
        folder, seen = self.draft("Old work", latex=["", ""])
        name = "Old work - AI draft.pdf"
        self.assertEqual(FAKE.files, [(name, b"%PDF 2")])
        self.assertEqual((folder / "AI Drafts" / name).read_bytes(), b"%PDF 2")
        self.assertTrue((folder / "AI Drafts" / "Old work - AI draft.tex").exists())
        self.assertIn("Draft ready: Old work", FAKE.sent[-1])
        self.assertEqual(len(FAKE.sent), 1)
        self.assertIn(r"Maths \& Stats", seen["tex"][0])
        self.assertEqual(len(seen["prompts"]), 1)

    def test_latex_errors_are_repaired_by_claude(self):
        bad, good = r"\section*{A} \oops and more text", r"\section*{A} fixed and more text"
        _, seen = self.draft("Old work", answer=[bad, good], latex=["! Undefined control sequence.\nl.9 \\oops", "", ""])
        self.assertIn("Undefined control sequence", seen["prompts"][1])
        self.assertIn(bad, seen["prompts"][1])
        self.assertIn("fixed", seen["tex"][-1])
        self.assertEqual(FAKE.files[-1][1], b"%PDF 3")
        self.assertNotIn("LaTeX reported", FAKE.sent[-1])

    def test_repair_that_drops_content_is_ignored(self):
        long = r"\section*{A} " + "text " * 50
        missing = "Missing character: There is no X"
        _, seen = self.draft("Old work", answer=[long, r"\section*{A}"], latex=[missing, missing])
        self.assertIn("text text", (Path(bot.DATA).parent / "My course/AI Drafts/Old work - AI draft.tex").read_text())
        self.assertIn("LaTeX reported problems", FAKE.sent[-1])
        self.assertEqual(len(FAKE.files), 1)

    def test_latex_source_is_sent_if_no_pdf_can_be_made(self):
        folder, seen = self.draft("Old work", answer=[r"\section*{A}"] * 3, latex=["! Bad. no pdf"] * 3)
        self.assertEqual(len(seen["prompts"]), 3)
        self.assertEqual(FAKE.files[0][0], "Old work - AI draft.tex")
        self.assertIn("PDF could not be made", FAKE.sent[-1])
        self.assertFalse(list((folder / "AI Drafts").glob("*.pdf")))

    def test_latex_cannot_read_other_files(self):
        for bad in (r"\input{C:/x}", r"\lstinputlisting {x}", r"\includegraphics[a]{x}", r"\csname in\endcsname", "^^5cinput"):
            _, problems = bot.make_pdf("xelatex", "\\input ok\\begin{document}" + bad, Path(bot.DATA))
            self.assertIn("not allowed", problems)
        self.assertFalse(bot.BANNED.search(r"\inputs \readable \writes \frac{a}{b}^2"))

    def test_draft_file_refused_by_telegram(self):
        FAKE.file_status = 500
        self.draft("Old work", latex=[])
        self.assertIn("Telegram did not accept", FAKE.sent[-1])
        self.assertIn("AI Drafts", FAKE.sent[-1])
        FAKE.file_status, FAKE.reject_html = None, True
        self.draft("Old work", latex=[])
        self.assertEqual(len(FAKE.files), 1)
        self.assertIn("Draft ready: Old work", FAKE.sent[-1])

    def test_long_caption_is_sent_separately(self):
        path = Path(bot.DATA) / "a.pdf"
        path.write_bytes(b"\x00\xff\r\n%")
        bot.send_file(bot.load_config(), path, "<b>x</b>" + "y" * 1100)
        self.assertEqual(FAKE.files, [("a.pdf", b"\x00\xff\r\n%")])
        self.assertEqual((FAKE.sent[0], FAKE.sent[1][:8]), ("", "<b>x</b>"))

    def test_guide_shows_difficulty_and_time(self):
        answer = ("DIFFICULTY: 3/5 - two proofs & a plot\n**TIME:** 4-6 hours\nSTART BY: Mon 4 Jan\n\n"
                  "\\section*{What you have to do}\nTIME: stays")
        folder, seen = self.draft("Old work", answer=answer, kind="guide", latex=["", ""])
        self.assertEqual(FAKE.files[0][0], "Old work - AI guide.pdf")
        for words in ("Guide ready", "Difficulty: 3/5 - two proofs &amp; a plot", "Time: 4-6 hours", "Start by: Mon 4 Jan"):
            self.assertIn(words, FAKE.sent[-1])
        self.assertNotIn("DIFFICULTY", seen["tex"][0])
        self.assertIn("TIME: stays", seen["tex"][0])
        self.assertIn("Do not solve", seen["prompts"][0])
        self.assertIn(b"Today: ", seen["files"]["assignment/moodle-page.txt"])
        self.draft("Old work", answer=r"\section*{No facts}", kind="guide", latex=["", ""])
        self.assertIn("Guide ready", FAKE.sent[-1])
        self.assertNotIn("Difficulty:", FAKE.sent[-1])

    def test_draft_without_notes_warns(self):
        with mock.patch.object(bot, "download_folder", return_value=Path(bot.DATA).parent / "dl"):
            self.draft("Old work", linked=False)
        self.assertIn("No course notes were found", FAKE.sent[-1])

    def test_guide_and_draft_are_offered_only_with_claude(self):
        for found, offered in (("claude", True), (None, False)):
            with mock.patch.object(bot.shutil, "which", return_value=found):
                self.assertEqual("/draft" in bot.answer(bot.load_config(), "/help"), offered)
                self.assertEqual("guide" in [c["command"] for c in bot.command_menu()], offered)

    @unittest.skipUnless(bot.os.name == "posix", "Windows uses its own permissions")
    def test_data_folder_is_private(self):
        bot.DATA.chmod(0o755)
        bot.save_config(bot.load_config())
        self.assertEqual(bot.DATA.stat().st_mode & 0o777, 0o700)

    def test_claude_gets_the_full_instructions(self):
        FAKE.assignments[1][0]["intro"] = (
            "<p>Show that x &lt; y &amp; z.</p>" + "<p>Explain every step.</p>" * 200 + "<p>Maximum 8 pages.</p>"
            + "".join(f'<a href="https://example.com/{n}?a=1&amp;b=2">Data {n}</a>' for n in range(8)))
        for kind in ("draft", "guide"):
            page = self.draft("assign:5", kind=kind)[1]["files"]["assignment/moodle-page.txt"].decode()
            self.assertIn("Show that x < y & z.", page)
            self.assertEqual(page.count("Explain every step."), 200)
            self.assertIn("Maximum 8 pages.", page)
            self.assertIn("Link: Data 7 https://example.com/7?a=1&b=2", page)
            self.assertNotIn("<a", page)

    def test_draft_command_from_telegram(self):
        FAKE.assignments[1] += [Fake.assignment(6, "Old work 2", 4_000_000_000)]
        cfg = bot.load_config()
        with mock.patch.object(bot, "claude_program"), mock.patch.object(bot.subprocess, "Popen") as start:
            self.assertIn("Several assignments", bot.answer(cfg, "/draft old work"))
            self.assertIn("No assignment matches", bot.answer(cfg, "/draft zzz & del"))
            self.assertIn("/draft assign:6", bot.answer(cfg, "/draft"))
            start.assert_not_called()
            self.assertIn("Drafting <b>Old work 2", bot.answer(cfg, "/draft assign:6 | group 1 & --x"))
            self.assertEqual(start.call_args[0][0][-4:], ["draft", "assign:6", "--telegram", "--note=group 1 & --x"])
            self.assertIn("/guide assign:6", bot.answer(cfg, "/guide"))
            self.assertIn("Writing a guide for", bot.answer(cfg, "/guide assign:6"))
            self.assertEqual(start.call_args[0][0][-4:], ["guide", "assign:6", "--telegram", "--note="])

    def test_draft_without_claude_or_when_busy(self):
        with mock.patch.object(bot.shutil, "which", return_value=None):
            with self.assertRaisesRegex(bot.BotError, "need Claude Code"):
                bot.answer(bot.load_config(), "/draft old")
        with bot.closing(bot.sqlite3.connect(bot.DATA / "draft.db")) as lock:
            lock.execute("BEGIN EXCLUSIVE")
            _, seen = self.draft("Old work")
        self.assertEqual(seen["prompts"], [])
        self.assertIn("Another draft", FAKE.sent[-1])

    # ---- searching course files ----

    def course_library(self):
        """A download folder with a PDF, a presentation, a Word file and files that can only be found by name."""
        root = bot.DATA.parent / "notes"
        self.set_config(download_folder=str(root))
        maths = root / "2026-2027 Sem 1" / "SSCM3503-01 KOMPLEKS (COMPLEX VARIABLES)"
        (maths / "Week 1").mkdir(parents=True)
        (maths / "AI Drafts").mkdir()
        (maths / "Week 1" / "ch5.pdf").write_bytes(b"pdf")
        (maths / "Week 1" / "Residue tutorial.ppt").write_bytes(b"old")
        (maths / "AI Drafts" / "draft.md").write_text("residue theorem")
        with zipfile.ZipFile(maths / "Week 1" / "slides.pptx", "w") as z:
            for n, text in ((1, "Welcome"), (2, "Poles &amp; residues")):
                z.writestr(f"ppt/slides/slide{n}.xml", f"<a:p>{text}</a:p>")
        with zipfile.ZipFile(maths / "Week 1" / "plan.docx", "w") as z:
            z.writestr("word/document.xml", "<w:p>The string theory of A&lt;B</w:p>")
        return maths / "Week 1"

    PDF = ["Intro", "By the resi-\r\ndue\r\ntheorem, a ﬁnite sum <of> terms", "", "Residue theorem again"]

    def find(self, *argv, reader="pypdf", pages=None):
        FAKE.sent.clear()
        with mock.patch.object(bot, "pdf_reader", return_value=reader), mock.patch.object(bot, "setup_logging"), \
                mock.patch.object(bot, "pdf_pages", side_effect=pages or (lambda *a: self.PDF)) as self.read:
            bot.main(["find", "--telegram", *argv])
        return "\n".join(FAKE.sent)

    def test_find_shows_file_page_and_text(self):
        self.course_library()
        out = self.find("residue", "theorem")
        self.assertIn("<b>Complex Variables</b>", out)
        self.assertRegex(out, r"ch5\.pdf, p\. 2, 4 - /get_\d+")
        self.assertIn("By the <b>residue theorem</b>, a finite sum &lt;of&gt; terms", out)
        self.assertNotIn("draft.md", out)
        out = self.find("--query=RESIDUE")
        self.assertIn("slides.pptx, slide 2", out)
        self.assertIn("Residue tutorial.ppt", out)              # by its name
        self.assertIn("1 old .doc or .ppt", out)
        self.assertEqual(self.read.call_count, 0)               # nothing changed, so nothing is read again

    def test_find_names_the_course_after_folders_were_moved(self):
        week = self.course_library()
        week.parent.rename(bot.DATA.parent / "notes" / week.parent.name)
        self.assertIn("<b>Complex Variables</b>", self.find("theorem"))

    def test_find_words_apart_and_word_starts(self):
        self.course_library()
        self.assertIn("ch5.pdf, p. 2", self.find("terms finite"))
        self.assertIn("nothing found", self.find("ring"))       # not inside "string"
        self.assertIn("plan.docx - /get_", self.find("a<b"))
        self.assertIn("nothing found", self.find("--query=--x (["))

    def test_find_follows_changed_and_deleted_files(self):
        week = self.course_library()
        self.find("theorem")
        (week / "ch5.pdf").write_bytes(b"new pdf")
        self.assertIn("nothing found", self.find("theorem", pages=lambda *a: ["Other"]))
        (week / "ch5.pdf").unlink()
        self.assertIn("nothing found", self.find("other"))
        with bot.closing(bot.open_index()) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM files WHERE path LIKE '%ch5%'").fetchone()[0], 0)

    def test_find_without_a_pdf_reader(self):
        self.course_library()
        out = self.find("theorem", reader=None)
        self.assertIn("1 PDF file(s) were searched by name only", out)
        self.assertIn("pip install pypdf", out)
        self.assertIn("ch5.pdf, p. 2", self.find("theorem"))    # read as soon as there is one

    def test_find_survives_damaged_and_scanned_files(self):
        week = self.course_library()
        (week / "broken.pptx").write_bytes(b"not a zip")
        out = self.find("poles", pages=lambda *a: ["", " "])
        self.assertIn("slides.pptx", out)
        self.assertIn("1 scanned or without text", out)
        self.assertIn("1 damaged", out)

    def test_find_in_a_linked_folder(self):
        mine = bot.DATA.parent / "My Maths"
        mine.mkdir()
        (mine / "past paper.txt").write_text("Evaluate the contour integral")
        self.set_config(course_folders={"26271": {"1": str(mine)}}, download_folder=str(bot.DATA.parent / "none"))
        self.assertIn("My Maths", self.find("contour"))
        self.set_config(course_folders={})
        self.assertIn("no course files", self.find("contour"))

    def test_found_file_is_sent(self):
        week = self.course_library()
        number = bot.re.search(r"ch5\.pdf.*?/get_(\d+)", self.find("theorem"))[1]
        self.find("--send", number)
        self.assertEqual(FAKE.files, [("ch5.pdf", b"pdf")])
        with mock.patch.object(bot, "SEND_LIMIT_MB", 0):
            self.assertIn("does not accept", self.find("--send", number))
        (week / "ch5.pdf").unlink()
        self.assertIn("no longer there", self.find("--send", number))
        self.assertIn("no longer there", self.find("--send", "999"))
        self.assertEqual(len(FAKE.files), 1)

    def test_find_from_telegram(self):
        with mock.patch.object(bot.subprocess, "Popen") as start:
            self.assertIn("Send what to look for", self.ask("/find"))
            self.assertEqual(self.ask("/find x y", chat=999), "")
            self.ask("/get_1x")
            start.assert_not_called()
            self.assertIn("Searching", self.ask("/find --send 3"))
            self.assertEqual(start.call_args[0][0][-3:], ["find", "--telegram", "--query=--send 3"])
            self.assertIn("Sending", self.ask("/get_12"))
            self.assertEqual(start.call_args[0][0][-3:], ["find", "--telegram", "--send=12"])

    def test_second_search_waits(self):
        self.course_library()
        with bot.closing(bot.sqlite3.connect(bot.DATA / "find.db")) as lock:
            lock.execute("BEGIN EXCLUSIVE")
            self.assertIn("still running", self.find("theorem"))

    def test_second_scan_is_blocked(self):
        with bot.closing(bot.sqlite3.connect(bot.DATA / "lock.db")) as lock:
            lock.execute("BEGIN EXCLUSIVE")
            with self.assertRaisesRegex(bot.BotError, "already running"):
                bot.cmd_scan(None)
        bot.cmd_scan(None)


if __name__ == "__main__":
    unittest.main()
