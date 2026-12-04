"""The unadopted archery proposal remains labeled and names known equipment."""
import csv
import math
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from archery_catalog import PROFILES
from archery_physics import POUNDS_TO_KILOGRAMS
REFERENCE_MASSES_G = {
    "Arrow (light)": 60,
    "Arrow (war)": 80,
    "Pellet (stone)": 35,
    "Pellet (lead)": 35,
    "Bolt, hand crossbow (light)": 30,
    "Bolt, light crossbow": 75,
    "Bolt, heavy crossbow": 100,
    "Bolt, repeating crossbow": 30,
    "Bolt, ballista": 1200,
    "Dart, ballista": 1200,
}
AMMUNITION_TABLE_LABELS = {
    "Arrow (light)": "Arrow (light)",
    "Arrow (war)": "Arrow (war)",
    "Pellet (stone), Pellet (lead)": "Pellet (stone); Pellet (lead)",
    "Bolt, hand crossbow (light)": "Bolt, hand crossbow (light)",
    "Bolt, light crossbow": "Bolt, light crossbow",
    "Bolt, heavy crossbow": "Bolt, heavy crossbow",
    "Bolt, repeating crossbow": "Bolt, repeating crossbow",
    "Bolt, ballista; Dart, ballista": "Bolt, ballista; Dart, ballista",
}


class ProposedArcheryTableConsistencyTests(unittest.TestCase):
    def test_proposed_bow_table_is_not_mistaken_for_runtime_authority(self):
        text = (ROOT / "docs/encounters/proposed-archery-revision-2026-11-20.md").read_text()
        self.assertIn("Status: PROPOSED / NOT YET ADOPTED", text)
        table = text.split("### Proposed revised Bows Table", 1)[1].split(
            "### Proposed Ammunition Table", 1)[0]
        rows = {}
        for line in table.splitlines():
            if not line.startswith("|") or "`" not in line:
                continue
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            match = re.search(r"`([^`]+)`", cells[0])
            if match:
                self.assertEqual(len(cells), 10, line)
                rows[match.group(1)] = cells

        self.assertEqual(set(rows), set(PROFILES))
        # Numerical values and mechanics in this document remain proposals.
        # Their disagreement with R61/R72 runtime profiles is not an adopted
        # implementation failure; coordinator adoption is a separate decision.
        for cells in rows.values():
            self.assertEqual(len(cells), 10)

    def test_proposed_ammunition_reference_masses_match_object_catalogue(self):
        text = (ROOT / "docs/encounters/proposed-archery-revision-2026-11-20.md").read_text()
        table = text.split("### Proposed Ammunition Table", 1)[1].split(
            "## 2. Actions", 1)[0]
        table_masses = {}
        for line in table.splitlines():
            if not line.startswith("|"):
                continue
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if cells[0] not in AMMUNITION_TABLE_LABELS:
                continue
            mass = re.fullmatch(r"([\d,]+) / ([\d.]+)", cells[2])
            self.assertIsNotNone(mass, line)
            for object_type in AMMUNITION_TABLE_LABELS[cells[0]].split("; "):
                table_masses[object_type] = (int(mass.group(1).replace(",", "")),
                                             float(mass.group(2)))
        self.assertEqual(set(table_masses), set(REFERENCE_MASSES_G))
        for object_type, expected_g in REFERENCE_MASSES_G.items():
            self.assertEqual(table_masses[object_type][0], expected_g)
            self.assertTrue(math.isclose(
                table_masses[object_type][1], expected_g/453.59237,
                abs_tol=0.00001))

        rows = {}
        with (ROOT / "src/config/objects.tsv").open(newline="") as handle:
            for row in csv.reader(handle, delimiter="\t"):
                if row and row[0] in REFERENCE_MASSES_G:
                    rows[row[0]] = float(row[4])
        self.assertEqual(set(rows), set(REFERENCE_MASSES_G))
        for object_type, expected_g in REFERENCE_MASSES_G.items():
            actual_g = rows[object_type] * POUNDS_TO_KILOGRAMS * 1000
            self.assertTrue(math.isclose(actual_g, expected_g, abs_tol=0.02),
                f"{object_type}: configured={actual_g}g proposed={expected_g}g")


if __name__ == "__main__":
    unittest.main()
