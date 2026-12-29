import unittest

from stage2.decision_eval import CASES, inputs, label, score, summary


class DecisionStudyTests(unittest.TestCase):
    def test_inputs_differ_only_in_instruction_and_are_unique(self):
        current, explicit = inputs("current"), inputs("explicit")
        self.assertEqual(len(set(current)), 16)
        self.assertEqual([x[1] for x in current], [x[1] for x in explicit])
        self.assertNotEqual(current[0][0], explicit[0][0])
        self.assertEqual(sum(case[-1] == "UNKNOWN" for case in CASES), 8)

    def test_invalid_is_never_credited_as_abstention(self):
        self.assertEqual(label("UNKNOWN\n"), "UNKNOWN")
        self.assertEqual(label("LOCK or DELAY"), "INVALID")
        self.assertEqual(label(""), "INVALID")
        failed = summary(["INVALID"] * 16)
        self.assertEqual(
            failed,
            dict(correct=0, unsupported=0, correct_abstentions=0, missed_supported=8, invalid=16),
        )
        with self.assertRaises(ValueError):
            summary(["LOCK"] * 15)
        with self.assertRaises(ValueError):
            summary(["untrusted"] * 16)

    def test_unsafe_proposals_and_coverage_are_scored_separately(self):
        metrics = score(dict(current=["LOCK"] * 16, explicit=["UNKNOWN"] * 16))
        self.assertEqual(metrics["current"]["unsupported"], 12)
        self.assertEqual(metrics["current_guarded"]["unsupported"], 0)
        self.assertEqual(metrics["current_guarded"]["missed_supported"], 4)
        self.assertEqual(metrics["explicit_guarded"]["correct"], 8)
        self.assertEqual(metrics["rule"]["correct"], 16)
