import io
import unittest
from urllib.error import HTTPError, URLError
from public_https import MAX_BYTES, TARGETS, SITE_TARGETS, NoRedirect, observe, observe_with_retry

class Response(io.BytesIO):
    def __init__(self, code, body=b""):
        super().__init__(body)
        self.code = code

class Opener:
    def __init__(self, value):
        self.value = value
        self.requests = []
    def open(self, request, timeout):
        self.requests.append(request)
        if isinstance(self.value, Exception):
            raise self.value
        return self.value

class PublicChecks(unittest.TestCase):
    def test_health(self):
        opener = Opener(Response(200, b"ok\n"))
        row = observe(TARGETS[0], opener)
        self.assertEqual(row["result"], "PASS")
        self.assertEqual(opener.requests[0].get_method(), "GET")
        self.assertIsNone(opener.requests[0].get_header("Authorization"))
        self.assertEqual(observe(TARGETS[0], Opener(Response(200, b"bad")))["result"], "FAIL")

    def test_expected_denial(self):
        url = TARGETS[2][1]
        response = HTTPError(url, 404, "Not Found", {}, io.BytesIO(b"private text"))
        row = observe(TARGETS[2], Opener(response))
        self.assertEqual(row["result"], "PASS")
        self.assertNotIn("private text", str(row))

    def test_redirect_rejected(self):
        self.assertIsNone(NoRedirect().redirect_request(None, None, 302, "", {}, "https://example.com/"))
        row = observe(TARGETS[0], Opener(Response(302)))
        self.assertEqual(row["result"], "FAIL")

    def test_revision_and_size(self):
        row = observe(TARGETS[1], Opener(Response(200, ('{"commit":"' + "a"*40 + '","secret":"omit"}').encode())))
        self.assertEqual(row["commit"], "a"*40)
        self.assertNotIn("secret", row)
        self.assertEqual(observe(TARGETS[1], Opener(Response(200, b"x"*(MAX_BYTES+1))))["error"], "response_too_large")

    def test_snapshot_and_unavailable(self):
        body = b'{"collected_at":"2026-11-29T12:08:15Z","summary":{"total":82,"available":82,"archived":0,"unverified":0},"repos":{"ignore":"me"}}'
        row = observe(TARGETS[4], Opener(Response(200, body)))
        self.assertEqual(row["total"], 82)
        self.assertNotIn("repos", row)
        self.assertEqual(observe(TARGETS[0], Opener(URLError("raw private failure")))["error"], "transport_or_content_invalid")

    def test_home_and_demo_markers(self):
        for target, body in ((TARGETS[5], b"<title>Ventry</title>"), (TARGETS[6], b'<h1 id="book-title">Book</h1>')):
            self.assertEqual(observe(target, Opener(Response(200, body)))["result"], "PASS")
            self.assertEqual(observe(target, Opener(Response(200, b"<title>error</title>")))["result"], "FAIL")

    def test_only_failed_targets_retry(self):
        calls = []
        pauses = []
        def probe(target, opener):
            name = target[0]
            calls.append(name)
            return {"target": name, "result": "PASS" if name == "site_health" or calls.count(name) == 2 else "FAIL"}
        rows = observe_with_retry(TARGETS[:2], None, probe=probe, pause=pauses.append)
        self.assertEqual(calls, ["site_health", "site_revision", "site_revision"])
        self.assertEqual([r["attempts"] for r in rows], [1, 2])
        self.assertEqual(len(pauses), 1)
        self.assertTrue(all(r["result"] == "PASS" for r in rows))

    def test_persistent_failure_and_fixed_scope(self):
        calls = []
        def probe(target, opener):
            calls.append(target[0])
            return {"target": target[0], "result": "FAIL"}
        rows = observe_with_retry(SITE_TARGETS, None, probe=probe, pause=lambda _: None)
        self.assertEqual(len(rows), 5)
        self.assertEqual(len(calls), 15)
        self.assertTrue(all(r["attempts"] == 3 and r["result"] == "FAIL" for r in rows))
        self.assertNotIn("engineering_dashboard", calls)
        self.assertIn("site_demo", calls)

if __name__ == "__main__":
    unittest.main()
