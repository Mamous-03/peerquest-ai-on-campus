"""Validate the chapter content, verifier cases, and model-facing behavior."""

from io import BytesIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from botocore.exceptions import ClientError

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.agent.bedrock_client import PeerQuestBedrockClient
from backend.contracts.schemas import HintStepSchema, PeerResponseSchema, PresetCaseSchema
from backend.grading.verifier import can_peer_concede, verify_counterexample

PACK = json.loads((ROOT / "content" / "chapters.json").read_text(encoding="utf-8"))


def preset_results():
    for chapter in PACK["chapters"]:
        for preset_data in chapter["presets"]:
            preset = PresetCaseSchema.model_validate(preset_data, strict=True)
            result = verify_counterexample(chapter["algorithm"], preset.array, preset.target)
            yield chapter, preset, result


def generate_pin(client):
    return client.generate_pin_reaction(
        chapter_title=PACK["chapters"][0]["title"],
        line_number=3,
        pin_correct=True,
        diagnosis_quality="sharp",
        concept_tool="Boundary / Termination",
        reason="The loop skips the last item when both bounds meet.",
        conviction_pct=80,
    )


class ContentAndPromptTests(unittest.TestCase):
    def test_chapter_content(self):
        self.assertEqual(
            PACK["course"], "TUM CIT · Grundlagen: Algorithmen und Datenstrukturen (IN0007)"
        )
        for chapter in PACK["chapters"]:
            with self.subTest(chapter=chapter["chapter_id"]):
                self.assertTrue(chapter["mission_brief"].strip())
                self.assertTrue(chapter["practical_example"].strip())
                hints = [HintStepSchema.model_validate(hint) for hint in chapter["hint_ladder"]]
                self.assertEqual([hint.step for hint in hints], [1, 2, 3])
                self.assertTrue(any(preset["expected_to_break"] for preset in chapter["presets"]))
                self.assertTrue(any(not preset["expected_to_break"] for preset in chapter["presets"]))

    def test_every_preset_and_fixed_code(self):
        for chapter, preset, result in preset_results():
            algorithm = chapter["algorithm"]
            with self.subTest(chapter=algorithm, preset=preset.label):
                self.assertTrue(result.valid_input, result.error)
                self.assertTrue(result.reference_valid)
                self.assertFalse(result.budget_exceeded)
                self.assertEqual(result.bug_confirmed, preset.expected_to_break)
                self.assertEqual(can_peer_concede(result), preset.expected_to_break)
                self.assertEqual(result.passed_buggy_code, not preset.expected_to_break)

                fixed = verify_counterexample(
                    algorithm, preset.array, preset.target, run_fixed_version=True
                )
                self.assertTrue(fixed.reference_valid)
                self.assertTrue(fixed.passed_buggy_code)
                self.assertFalse(can_peer_concede(fixed))
                if algorithm == "insertion_sort":
                    self.assertEqual(fixed.actual_output, sorted(preset.array))
                elif preset.target not in preset.array:
                    self.assertEqual(fixed.actual_output, -1)
                elif algorithm == "binary_search_first_occurrence":
                    self.assertEqual(fixed.actual_output, preset.array.index(preset.target))
                else:
                    self.assertGreaterEqual(fixed.actual_output, 0)
                    self.assertEqual(preset.array[fixed.actual_output], preset.target)

    def test_rejected_inputs_and_exhausted_budget_do_not_call_the_model(self):
        chapter = PACK["chapters"][0]
        cases = [
            verify_counterexample("binary_search", [-1, -7, 0], -7),
            verify_counterexample("binary_search_first_occurrence", [1, 0, 0], 0),
            verify_counterexample("binary_search", [1], None),
            verify_counterexample("binary_search", [], True),
            verify_counterexample("insertion_sort", [1], "bad"),
            verify_counterexample("insertion_sort", [False] * 26),
        ]
        for result in cases:
            self.assertFalse(result.valid_input, result)
            self.assertFalse(can_peer_concede(result))

        budget_result = verify_counterexample("insertion_sort", [4, 3, 2, 1], step_budget=1)
        self.assertTrue(budget_result.budget_exceeded)
        self.assertFalse(can_peer_concede(budget_result))
        client = PeerQuestBedrockClient(bedrock_runtime=object())
        with patch.object(client, "generate_structured") as generate:
            for result in [*cases, budget_result]:
                reply, source, _ = client.generate_verifier_reaction(
                    chapter["title"], chapter["bug_line"], result,
                    chapter["pushback_defense"]["excuse_quote"], 80,
                )
                self.assertFalse(reply.conceded)
                self.assertEqual(source, "demo_fallback")
            generate.assert_not_called()

    def test_bedrock_failure_logs_code_without_provider_message(self):
        runtime_error = ClientError(
            {"Error": {"Code": "AccessDeniedException", "Message": "private error text"}},
            "Converse",
        )
        class FailingRuntime:
            def converse(self, **kwargs):
                raise runtime_error

        client = PeerQuestBedrockClient(bedrock_runtime=FailingRuntime())
        with self.assertLogs("backend.agent.bedrock_client", level="ERROR") as captured:
            reply, source, _ = generate_pin(client)
        logs = " ".join(captured.output)
        self.assertIn("AccessDeniedException", logs)
        self.assertIn(client.fast_model_id, logs)
        self.assertNotIn("private error text", logs)
        self.assertEqual(source, "demo_fallback")
        self.assertFalse(reply.conceded)

    def test_openrouter_opt_in_uses_shared_prompt_and_validation(self):
        with TemporaryDirectory() as directory:
            env = Path(directory) / ".env"
            env.write_text(
                "LLM_PROVIDER=openrouter\nOPENROUTER_API_KEY=test-key\n"
                "OPENROUTER_MODEL_ID=example/model\n",
                encoding="utf-8",
            )
            client = PeerQuestBedrockClient(env_path=env)

        valid = PeerResponseSchema(
            message="Let's check that with a test.", stance="skeptical", conviction_pct=80,
            conceded=False, guardrail_note="A test is still needed.",
        )
        invalid = valid.model_dump_json(exclude={"guardrail_note"})
        responses = [
            BytesIO(json.dumps({"choices": [{"message": {"content": content}}]}).encode())
            for content in [invalid, valid.model_dump_json()]
        ]
        with patch("backend.agent.bedrock_client.urlopen", side_effect=responses) as send:
            with self.assertLogs("backend.agent.bedrock_client", level="WARNING"):
                reply, source, model = generate_pin(client)
        self.assertEqual((reply, source, model), (valid, "openrouter", "example/model"))
        self.assertEqual(send.call_count, 2)
        request = send.call_args.args[0]
        self.assertEqual(request.full_url, "https://openrouter.ai/api/v1/chat/completions")
        self.assertEqual(request.get_header("Authorization"), "Bearer test-key")
        payload = json.loads(request.data)
        self.assertEqual(payload["model"], "example/model")
        messages = payload["messages"]
        self.assertIn("plain English", messages[0]["content"])
        self.assertEqual([item["role"] for item in messages], ["system", "user", "assistant", "user"])
        self.assertIn("guardrail_note: Field required", messages[-1]["content"])

    def test_bedrock_failover_to_openrouter_and_demo_fallback(self):
        with TemporaryDirectory() as directory:
            env = Path(directory) / ".env"
            env.write_text(
                "AWS_ACCESS_KEY_ID=test-ak\n"
                "AWS_SECRET_ACCESS_KEY=test-sk\n"
                "LLM_PROVIDER=bedrock\n"
                "OPENROUTER_API_KEY=test-or-key\n",
                encoding="utf-8",
            )
            client = PeerQuestBedrockClient(env_path=env)

        self.assertEqual(client._openrouter_model, "openai/gpt-4o-mini")
        self.assertTrue(client.configured)
        self.assertTrue(client.openrouter_configured)

        throttled = ClientError(
            {"Error": {"Code": "ThrottlingException", "Message": "secret"}},
            "Converse",
        )

        class FailingRuntime:
            def converse(self, **kwargs):
                raise throttled

        client._brt = FailingRuntime()

        valid = PeerResponseSchema(
            message="Let's check that with a test.",
            stance="skeptical",
            conviction_pct=80,
            conceded=False,
            guardrail_note="A test is still needed.",
        )
        ok_body = BytesIO(
            json.dumps({"choices": [{"message": {"content": valid.model_dump_json()}}]}).encode()
        )
        with patch("backend.agent.bedrock_client.urlopen", return_value=ok_body) as send:
            with self.assertLogs("backend.agent.bedrock_client", level="WARNING") as captured:
                reply, source, model = generate_pin(client)
        logs = " ".join(captured.output)
        self.assertEqual((reply, source, model), (valid, "openrouter", "openai/gpt-4o-mini"))
        self.assertEqual(send.call_count, 1)
        self.assertIn("ThrottlingException", logs)
        self.assertIn("failing over to openrouter", logs)
        self.assertNotIn("secret", logs)

        http_err = HTTPError(
            "https://openrouter.ai/api/v1/chat/completions",
            503,
            "Service Unavailable",
            {},
            None,
        )
        with patch("backend.agent.bedrock_client.urlopen", side_effect=http_err):
            with self.assertLogs("backend.agent.bedrock_client", level="WARNING") as captured_down:
                reply_fb, source_fb, model_fb = generate_pin(client)
        logs_down = " ".join(captured_down.output)
        self.assertEqual(source_fb, "demo_fallback")
        self.assertEqual(model_fb, "openai/gpt-4o-mini:fallback")
        self.assertFalse(reply_fb.conceded)
        self.assertIn("HTTP 503", logs_down)
        self.assertNotIn("secret", logs_down)

    def test_live_verifier_reaction_for_every_preset(self):
        client = PeerQuestBedrockClient()
        ready = client.openrouter_configured if client.provider == "openrouter" else client.configured
        if not ready:
            self.skipTest(f"{client.provider} credentials are missing from backend/.env")

        for chapter, preset, result in preset_results():
            reply, source, model = client.generate_verifier_reaction(
                chapter["title"], chapter["bug_line"], result,
                chapter["pushback_defense"]["excuse_quote"], 80,
            )
            label = f"{chapter['algorithm']}: {preset.label}"
            self.assertEqual(source, client.provider, f"{label} returned {source} ({model})")
            self.assertIsInstance(reply, PeerResponseSchema)
            self.assertFalse(reply.conceded, label)
            self.assertEqual(reply.conviction_pct, 80, label)
            self.assertEqual(reply.stance, "defensive" if preset.expected_to_break else "confident", label)


if __name__ == "__main__":
    unittest.main(verbosity=2)
