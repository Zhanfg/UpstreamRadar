import unittest
from scripts.p0_evaluate import generate, evaluate, pack
from upstreamradar.engine import RepositorySignal

class P0EvaluationTests(unittest.TestCase):
    def test_dataset_reproducible(self):
        first=generate()
        self.assertEqual(first,generate())
        self.assertEqual(len(first["cases"]),20)
        for case in first["cases"]:
            self.assertEqual(set(case["holdout"]),{r["name"] for r in case["records"]})
            self.assertTrue(all("event" not in r and "impact" not in r for r in case["records"]))
    def test_budget_and_deterministic_selection(self):
        case=generate()["cases"][0]
        one=evaluate(case)
        two=evaluate(case)
        self.assertEqual([{k:v for k,v in r.items() if k!="elapsed_ms"} for r in one],
                         [{k:v for k,v in r.items() if k!="elapsed_ms"} for r in two])
        self.assertTrue(all(r["cost"]<=case["budget"] for r in one))
        oracle=next(r for r in one if r["method"]=="holdout_oracle")
        self.assertTrue(all(r["impact"]<=oracle["impact"]+1e-6 for r in one))
    def test_pack_skips_unaffordable(self):
        records=[RepositorySignal("a","x",3,1),RepositorySignal("b","x",1,1)]
        self.assertEqual(pack(records,1),("b",))

