"""Offline tests for the session and mode routes.

Mode switches, name memory, the session list and session deletion are handled
locally by the app, so none of these tests reach the OpenRouter API. The one
test that does fall through to the model mocks the outbound call.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app as agent_app


def _fake_ai_reply(text):
    resp = mock.Mock()
    resp.json.return_value = {"choices": [{"message": {"content": text}}]}
    return resp


class RouteTestBase(unittest.TestCase):
    def setUp(self):
        agent_app.user_sessions.clear()
        agent_app.app.testing = True
        self.client = agent_app.app.test_client()

    def tearDown(self):
        agent_app.user_sessions.clear()


class TestModeSwitch(RouteTestBase):
    def test_each_slash_command_switches_mode(self):
        for mode in ("fast", "deep", "code", "dark", "normal"):
            resp = self.client.post(
                "/api/chat", json={"message": f"/{mode}", "session_id": "modes"}
            )
            self.assertEqual(resp.status_code, 200, mode)
            body = resp.get_json()
            self.assertEqual(body["mode"], mode)
            self.assertIn(mode, body["response"])

    def test_switching_mode_rebuilds_the_system_prompt(self):
        self.client.post("/api/chat", json={"message": "/code", "session_id": "rebuild"})
        session = agent_app.user_sessions["rebuild"]
        self.assertEqual(len(session.messages), 1)
        self.assertEqual(session.messages[0]["role"], "system")
        self.assertIn("Provide correct code", session.messages[0]["content"])

    def test_unknown_slash_command_goes_to_the_model(self):
        with mock.patch.object(
            agent_app.requests, "post", return_value=_fake_ai_reply("hello")
        ):
            resp = self.client.post(
                "/api/chat", json={"message": "/help", "session_id": "fallthrough"}
            )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()["response"], "hello")


class TestNameMemory(RouteTestBase):
    def test_saves_the_name_it_is_told(self):
        resp = self.client.post(
            "/api/chat",
            json={"message": "my name is Sourav", "session_id": "memory"},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()
        self.assertEqual(body["memory"]["name"], "Sourav")
        self.assertEqual(agent_app.user_sessions["memory"].memory["name"], "Sourav")


class TestSessionRoutes(RouteTestBase):
    def test_listing_includes_created_sessions(self):
        self.client.post("/api/chat", json={"message": "/fast", "session_id": "one"})
        self.client.post("/api/chat", json={"message": "/deep", "session_id": "two"})
        body = self.client.get("/api/sessions").get_json()
        self.assertCountEqual(body["sessions"], ["one", "two"])

    def test_delete_removes_the_session(self):
        self.client.post("/api/chat", json={"message": "/fast", "session_id": "gone"})
        resp = self.client.delete("/api/session/gone")
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn("gone", agent_app.user_sessions)
        self.assertNotIn("gone", self.client.get("/api/sessions").get_json()["sessions"])

    def test_delete_of_unknown_session_returns_404(self):
        resp = self.client.delete("/api/session/never-created")
        self.assertEqual(resp.status_code, 404)
        self.assertIn("error", resp.get_json())


if __name__ == "__main__":
    unittest.main()
