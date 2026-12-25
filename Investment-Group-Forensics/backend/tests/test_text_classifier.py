import unittest

from train_text_classifier import (
    MultinomialNBTextClassifier,
    _evaluate,
    _stratified_split,
)


class MultinomialNBTextClassifierTests(unittest.TestCase):
    def setUp(self):
        self.classifier = MultinomialNBTextClassifier().fit(
            [
                "refund successful bank transaction",
                "normal account payment received",
                "urgent account suspended click link",
                "verify password immediately",
            ],
            ["0", "0", "1", "1"],
        )

    def test_learns_distinguishing_terms(self):
        self.assertEqual(
            self.classifier.predict("successful payment received"),
            "0",
        )
        self.assertEqual(
            self.classifier.predict("urgent password verify account"),
            "1",
        )

    def test_probabilities_are_normalized_and_model_round_trips(self):
        probabilities = self.classifier.predict_proba("verify account now")
        self.assertAlmostEqual(sum(probabilities.values()), 1.0)

        restored = MultinomialNBTextClassifier.from_dict(self.classifier.to_dict())
        self.assertEqual(
            restored.predict("successful payment received"),
            self.classifier.predict("successful payment received"),
        )

    def test_stratified_split_is_repeatable_and_keeps_all_classes(self):
        labels = ["0"] * 10 + ["1"] * 5 + ["2"] * 4
        first_train, first_test = _stratified_split(
            labels,
            test_fraction=0.2,
            random_seed=42,
        )
        second_train, second_test = _stratified_split(
            labels,
            test_fraction=0.2,
            random_seed=42,
        )

        self.assertEqual((first_train, first_test), (second_train, second_test))
        self.assertFalse(set(first_train) & set(first_test))
        self.assertEqual(set(first_train) | set(first_test), set(range(len(labels))))
        self.assertEqual({labels[index] for index in first_test}, {"0", "1", "2"})

    def test_evaluation_reports_macro_metrics_and_confusion_matrix(self):
        metrics = _evaluate(
            ["0", "1", "1"],
            ["0", "0", "1"],
            ["0", "1"],
        )
        self.assertEqual(metrics["accuracy"], 0.6667)
        self.assertIn("macro_f1", metrics)
        self.assertEqual(metrics["confusion_matrix"]["1"]["0"], 1)

    def test_rejects_invalid_training_data(self):
        with self.assertRaises(ValueError):
            MultinomialNBTextClassifier().fit(["text"], [])
        with self.assertRaises(ValueError):
            MultinomialNBTextClassifier(alpha=0)


if __name__ == "__main__":
    unittest.main()
