import unittest

from message_classifier import LABELS, MessageClassifier, _evaluate


def annotation(**overrides):
    result = {label: 0 for label in LABELS}
    result.update(overrides)
    return result


class MessageClassifierTests(unittest.TestCase):
    def setUp(self):
        self.texts = [
            "Join the investment group now for guaranteed weekly returns.",
            "Our investors doubled their portfolio; join our stock signals group.",
            "Invest in this fund for assured monthly returns.",
            "Limited seats remain. Invest today for guaranteed profit.",
            "Hi, are we still meeting for lunch tomorrow?",
            "Your bank statement is ready in the official banking app.",
            "Good morning, I will call you after work.",
            "Normal conversation with a friend about dinner plans.",
        ]
        self.annotations = [
            annotation(**{
                "Investment promotion": 1,
                "Guaranteed-return claim": 1,
                "Urgency/pressure": 1,
            }),
            annotation(**{
                "Investment promotion": 1,
                "Suspicious social proof": 1,
            }),
            annotation(**{
                "Investment promotion": 1,
                "Guaranteed-return claim": 1,
            }),
            annotation(**{
                "Investment promotion": 1,
                "Guaranteed-return claim": 1,
                "Urgency/pressure": 1,
            }),
            annotation(**{"Normal conversation": 1}),
            annotation(**{"Normal conversation": 1}),
            annotation(**{"Normal conversation": 1}),
            annotation(**{"Normal conversation": 1}),
        ]
        self.model = MessageClassifier().fit(
            self.texts,
            self.annotations,
            epochs=150,
        )

    def test_returns_probability_for_each_agreed_label(self):
        probabilities = self.model.predict_proba(
            "Join the investment group now for guaranteed returns."
        )
        self.assertEqual(set(probabilities), set(LABELS))
        self.assertTrue(all(0.0 <= value <= 1.0 for value in probabilities.values()))

    def test_normal_prediction_is_exclusive(self):
        predictions = self.model.predict(
            "Join the investment group for guaranteed returns now."
        )
        if any(label != "Normal conversation" for label in predictions):
            self.assertNotIn("Normal conversation", predictions)

    def test_model_round_trip_preserves_probabilities(self):
        restored = MessageClassifier.from_dict(self.model.to_dict())
        sample = "Join the investment group for guaranteed returns."
        self.assertEqual(restored.predict(sample), self.model.predict(sample))
        self.assertEqual(
            restored.predict_proba(sample),
            self.model.predict_proba(sample),
        )

    def test_evaluation_reports_multilabel_metrics(self):
        expected = [
            annotation(**{
                "Investment promotion": 1,
                "Guaranteed-return claim": 1,
            }),
            annotation(**{"Normal conversation": 1}),
        ]
        predicted = [
            ["Investment promotion", "Guaranteed-return claim"],
            ["Normal conversation"],
        ]
        metrics = _evaluate(expected, predicted)
        self.assertEqual(metrics["exact_match_accuracy"], 1.0)
        self.assertEqual(metrics["micro_f1"], 1.0)

    def test_rejects_conflicting_or_single_class_annotations(self):
        with self.assertRaises(ValueError):
            MessageClassifier().fit(
                ["text"],
                [annotation(**{
                    "Investment promotion": 1,
                    "Normal conversation": 1,
                })],
            )

        one_class = [
            annotation(**{"Investment promotion": 1}),
            annotation(**{"Investment promotion": 1}),
        ]
        with self.assertRaises(ValueError):
            MessageClassifier().fit(["first text", "second text"], one_class)


if __name__ == "__main__":
    unittest.main()