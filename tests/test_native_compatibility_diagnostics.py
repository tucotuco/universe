"""Safe server-side diagnostics for strict native checkpoint refusals."""
import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


class TestNativeCompatibilityDiagnostics(unittest.TestCase):
    def test_refusal_logs_component_details_without_checkpoint_content(self):
        from arena_native_snapshot import _validate_inventory
        from checkpoint_inventory import _compatibility

        compatibility = list(_compatibility())
        implementation_index = next(index for index, row in enumerate(compatibility)
                                    if type(row) is tuple and row[0] == "implementation-source")
        compatibility[implementation_index] = ("implementation-source", "0" * 64)
        envelope = (tuple(compatibility), ("checkpoint-inventory",))

        with self.assertLogs("universe.persistence", level="WARNING") as captured:
            with self.assertRaisesRegex(ValueError, "native inventory compatibility mismatch"):
                _validate_inventory(envelope)

        diagnostic = "\n".join(captured.output)
        self.assertIn("mismatched_fields=['implementation-source']", diagnostic)
        self.assertIn("native checkpoint compatibility refusal", diagnostic)
        self.assertNotIn("checkpoint-inventory body", diagnostic)
        self.assertNotIn("hidden Encounter", diagnostic)


if __name__ == "__main__":
    unittest.main()
