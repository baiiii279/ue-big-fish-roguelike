# -*- coding: utf-8 -*-
from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import upgrade_audit_check
from formal_defaults import FORMAL_CFG

ROOT = Path(__file__).resolve().parents[1]


class UpgradeAuditCheckTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        target = self.root / upgrade_audit_check.WEAPON
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / upgrade_audit_check.WEAPON, target)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _replace(self, old: str, new: str) -> None:
        path = self.root / upgrade_audit_check.WEAPON
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text)
        path.write_text(text.replace(old, new, 1), encoding="utf-8")

    def test_current_sources_pass(self) -> None:
        self.assertEqual(upgrade_audit_check.source_problems(ROOT), [])

    def test_missing_spread_gate_fails(self) -> None:
        self._replace("&& MultiShot > 0\n\t\t\t\t&& ReadDoubleField(ConfigCDO, TEXT(\"UpgradeSpreadAdd\")",
                      "&& ReadDoubleField(ConfigCDO, TEXT(\"UpgradeSpreadAdd\")")
        problems = upgrade_audit_check.source_problems(self.root)
        self.assertTrue(any("扩散" in problem for problem in problems), problems)

    def test_missing_attack_speed_saturation_fails(self) -> None:
        self._replace("return Next < Current - 1e-9;", "return Next <= Current;")
        problems = upgrade_audit_check.source_problems(self.root)
        self.assertTrue(any("攻速" in problem for problem in problems), problems)

    def test_missing_lifesteal_saturation_fails(self) -> None:
        self._replace("return Next > Current + 1e-9;", "return Next >= Current;")
        problems = upgrade_audit_check.source_problems(self.root)
        self.assertTrue(any("吸血" in problem for problem in problems), problems)

    def test_default_saturation_thresholds(self) -> None:
        self.assertEqual(upgrade_audit_check.lifesteal_saturation_level(
            FORMAL_CFG, upgrade_audit_check.missile_hits(FORMAL_CFG)), 13)
        self.assertEqual(upgrade_audit_check.lifesteal_saturation_level(
            FORMAL_CFG, upgrade_audit_check.blade_hits(FORMAL_CFG)), 2)
        self.assertEqual(upgrade_audit_check.lifesteal_saturation_level(
            FORMAL_CFG, upgrade_audit_check.missile_hits(FORMAL_CFG, multi_shot=1)), 7)
        self.assertEqual(upgrade_audit_check.lifesteal_saturation_level(
            FORMAL_CFG, upgrade_audit_check.missile_hits(FORMAL_CFG, fire_level=10)), 7)
        self.assertEqual(upgrade_audit_check.lifesteal_saturation_level(
            FORMAL_CFG, upgrade_audit_check.missile_hits(FORMAL_CFG, damage_bonus=18.0)), 2)

    def test_tower_attack_speed_saturation(self) -> None:
        self.assertTrue(upgrade_audit_check.attack_speed_still_benefits(FORMAL_CFG, 0))
        self.assertTrue(upgrade_audit_check.attack_speed_still_benefits(FORMAL_CFG, 0, 2))
        self.assertFalse(upgrade_audit_check.attack_speed_still_benefits(FORMAL_CFG, 0, 3))
        self.assertEqual(upgrade_audit_check.attack_speed_interval(FORMAL_CFG, 0, 3), 0.2)
        self.assertEqual(upgrade_audit_check.attack_speed_interval(FORMAL_CFG, 1, 3), 0.2)

    def test_tower_lifesteal_saturation(self) -> None:
        self.assertEqual(upgrade_audit_check.lifesteal_saturation_level(
            FORMAL_CFG, upgrade_audit_check.missile_hits(FORMAL_CFG), tower_lifesteal_stacks=9), 0)
        self.assertEqual(upgrade_audit_check.lifesteal_saturation_level(
            FORMAL_CFG, upgrade_audit_check.missile_hits(FORMAL_CFG), tower_lifesteal_stacks=5), 5)
        self.assertEqual(upgrade_audit_check.lifesteal_saturation_level(
            FORMAL_CFG, upgrade_audit_check.blade_hits(FORMAL_CFG), tower_lifesteal_stacks=1), 0)
        self.assertEqual(upgrade_audit_check.lifesteal_saturation_level(
            FORMAL_CFG, upgrade_audit_check.missile_hits(FORMAL_CFG, tower_attack_speed_stacks=1)), 9)

    def test_missing_tower_attack_speed_factor_fails(self) -> None:
        self._replace("const double TowerFactor = TowerPct > 0.0 && State && State->TowerBuffAttackSpeedStacks > 0",
                      "const double TowerFactor = 1.0")
        problems = upgrade_audit_check.source_problems(self.root)
        self.assertTrue(any("塔攻速" in problem for problem in problems), problems)

    def test_missing_tower_lifesteal_factor_fails(self) -> None:
        self._replace("LifestealAdd * Level + TowerFraction", "LifestealAdd * Level")
        problems = upgrade_audit_check.source_problems(self.root)
        self.assertTrue(any("塔吸血" in problem for problem in problems), problems)

    def test_attack_speed_floor(self) -> None:
        self.assertGreater(upgrade_audit_check.attack_speed_interval(FORMAL_CFG, 18), 0.2)
        self.assertEqual(upgrade_audit_check.attack_speed_interval(FORMAL_CFG, 19), 0.2)
        self.assertEqual(upgrade_audit_check.attack_speed_interval(FORMAL_CFG, 20), 0.2)


if __name__ == "__main__":
    unittest.main()
