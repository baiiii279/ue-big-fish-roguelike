# -*- coding: utf-8 -*-
from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import shockwave_fx_check

ROOT = Path(__file__).resolve().parents[1]
SOURCES = (
    shockwave_fx_check.HEADER,
    shockwave_fx_check.FEEDBACK,
    shockwave_fx_check.WEAPON,
)


class ShockwaveFxCheckTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        for rel in SOURCES:
            target = self.root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / rel, target)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _replace(self, rel: Path, old: str, new: str) -> None:
        path = self.root / rel
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text)
        path.write_text(text.replace(old, new, 1), encoding="utf-8")

    def test_current_sources_pass(self) -> None:
        self.assertEqual(shockwave_fx_check.source_problems(ROOT), [])

    def test_missing_release_hook_fails(self) -> None:
        self._replace(
            shockwave_fx_check.WEAPON,
            "It->PlayShockwave(Pawn->GetActorLocation(), static_cast<float>(Radius));",
            "",
        )
        problems = shockwave_fx_check.source_problems(self.root)
        self.assertTrue(any("PlayShockwave" in problem for problem in problems), problems)

    def test_reusing_dust_slots_fails(self) -> None:
        self._replace(
            shockwave_fx_check.FEEDBACK,
            "ShockwaveRings[Index]->SetWorldLocation(FVector(Center.X, Center.Y, 2.0f));",
            "DustRings[Index]->SetWorldLocation(FVector(Center.X, Center.Y, 2.0f));",
        )
        problems = shockwave_fx_check.source_problems(self.root)
        self.assertTrue(any("尘圈" in problem for problem in problems), problems)

    def test_dust_slot_loss_fails(self) -> None:
        self._replace(
            shockwave_fx_check.FEEDBACK,
            "DustStartTimes.Init(-100.0f, 4);",
            "DustStartTimes.Init(-100.0f, 3);",
        )
        problems = shockwave_fx_check.source_problems(self.root)
        self.assertTrue(any("尘圈槽数" in problem for problem in problems), problems)


if __name__ == "__main__":
    unittest.main()
