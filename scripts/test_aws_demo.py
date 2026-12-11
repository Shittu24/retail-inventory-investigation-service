"""Check retry boundaries without making any AWS calls."""

import unittest
from unittest.mock import patch

import aws_demo


class AwsRetryTests(unittest.TestCase):
    @patch("aws_demo.time.sleep")
    @patch("aws_demo.run")
    def test_status_observation_recovers_from_transient_timeout(self, run, sleep):
        run.side_effect = [RuntimeError("Read timeout on endpoint URL"), '{"Status":"Success"}']
        result = aws_demo.aws("ssm", "get-command-invocation")
        self.assertEqual("Success", result["Status"])
        self.assertEqual(2, run.call_count)

    @patch("aws_demo.time.sleep")
    @patch("aws_demo.run")
    def test_mutation_is_not_replayed_after_uncertain_response(self, run, sleep):
        run.side_effect = RuntimeError("Read timeout on endpoint URL")
        with self.assertRaises(RuntimeError):
            aws_demo.aws("ssm", "send-command")
        self.assertEqual(1, run.call_count)
        sleep.assert_not_called()

    @patch("aws_demo.time.sleep")
    @patch("aws_demo.run")
    def test_access_denied_is_not_treated_as_network_failure(self, run, sleep):
        run.side_effect = RuntimeError("AccessDeniedException")
        with self.assertRaises(RuntimeError):
            aws_demo.aws("ssm", "get-command-invocation")
        self.assertEqual(1, run.call_count)
        sleep.assert_not_called()


if __name__ == "__main__":
    unittest.main()
