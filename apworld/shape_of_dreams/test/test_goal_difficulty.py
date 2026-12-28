from collections import Counter
import unittest

from BaseClasses import LocationProgressType
from Fill import distribute_items_restrictive
from test.general import setup_multiworld

from .. import NIGHTMARE_DREAM_ACHIEVEMENT, ShapeOfDreamsWorld
from ..items import STARDUST, curse_item_weights, in_run_item_weights, mastery_item_names
from ..locations import location_table
from ..pool import condense_mastery
from .test_tracker import _tracker_world

GOALS = ("deep_sleep", "ominous_dream", "nightmare")


def _world(goal: str, seed: int = 7, **options):
    return setup_multiworld(ShapeOfDreamsWorld, seed=seed, options={"goal_difficulty": goal, **options}).worlds[1]


class TestGoalDifficultyLocations(unittest.TestCase):
    def test_checks_above_the_goal_are_absent(self):
        for rank, (goal, total) in enumerate(zip(GOALS, (211, 256, 302))):
            with self.subTest(goal=goal):
                world = _world(goal)
                absent = {name for name, data in location_table.items()
                          if (data.kind == "world_clear" and data.difficulty.lower() in GOALS[rank + 1:]) or
                          (data.key == NIGHTMARE_DREAM_ACHIEVEMENT and goal != "nightmare") or
                          (data.kind == "ware" and data.number > 30)}
                present = {location.name for location in world.get_locations() if location.address is not None}
                self.assertEqual(present, set(location_table) - absent)
                self.assertEqual(len(present), total)
                self.assertEqual(len(world.multiworld.itempool), total)


class TestGoalDifficultyPool(unittest.TestCase):
    def test_condensed_total_never_drops(self):
        self.assertEqual(condense_mastery(8, 5, 9), (8, 5))
        self.assertEqual(condense_mastery(8, 5, 6), (6, 7))
        self.assertEqual(condense_mastery(15, 40, 6), (6, 100))
        self.assertEqual(condense_mastery(0, 5, 6), (0, 5))

    def test_mastery_condenses_only_when_needed(self):
        for goal, wares, packs, value, expected in (
                ("deep_sleep", 30, 8, 5, (8, 5)), ("deep_sleep", 13, 8, 5, (8, 5)), ("deep_sleep", 12, 8, 5, (7, 6)),
                ("deep_sleep", 0, 8, 5, (6, 7)), ("deep_sleep", 0, 15, 40, (6, 100)), ("deep_sleep", 30, 15, 5, (9, 9)),
                ("ominous_dream", 30, 15, 5, (14, 6)), ("ominous_dream", 0, 8, 5, (8, 5)),
                ("nightmare", 0, 15, 5, (15, 5))):
            with self.subTest(goal=goal, wares=wares, packs=packs, value=value):
                world = _world(goal, jonas_wares=wares, mastery_packs_per_traveler=packs, mastery_pack_value=value)
                slot_data = world.fill_slot_data()
                self.assertEqual((slot_data["mastery_packs_per_traveler"], slot_data["mastery_pack_value"]), expected)
                pool = Counter(item.name for item in world.multiworld.itempool)
                self.assertEqual({pool[name] for name in mastery_item_names}, {expected[0]})
                # Universal Tracker keeps the condensed values, even above the options' ranges.
                self.assertEqual(_tracker_world(slot_data).fill_slot_data(), slot_data)

    def test_in_run_items_keep_the_nightmare_share(self):
        for goal, wares, packs, in_run, curses, stardust in (
                ("nightmare", 30, 8, 46, 11, 80), ("ominous_dream", 30, 8, 30, 8, 53), ("deep_sleep", 30, 8, 15, 4, 27),
                # Condensed to 6 packs, but the share uses the configured 8: 34 * 27 / 107 rounds to 9.
                ("deep_sleep", 0, 8, 7, 2, 25),
                # 117 * 56 / 208 = 31.5: ties go to in-run.
                ("deep_sleep", 29, 0, 26, 6, 85)):
            with self.subTest(goal=goal, wares=wares, packs=packs):
                world = _world(goal, jonas_wares=wares, mastery_packs_per_traveler=packs, in_run_items=True, traps=True)
                pool = Counter(item.name for item in world.multiworld.itempool)
                self.assertEqual(sum(pool[name] for name in in_run_item_weights), in_run)
                self.assertEqual(sum(pool[name] for name in curse_item_weights), curses)
                self.assertEqual(pool[STARDUST], stardust)

    def test_solo_fill_at_every_goal(self):
        for goal in GOALS:
            for wares in (0, 12, 13, 30):
                for packs in (0, 8, 15):
                    for passive, extras in ((True, False), (False, True)):
                        with self.subTest(goal=goal, wares=wares, packs=packs, passive=passive, extras=extras):
                            world = _world(goal, jonas_wares=wares, mastery_packs_per_traveler=packs,
                                           passive_mastery=passive, in_run_items=extras, traps=extras)
                            distribute_items_restrictive(world.multiworld)
                            self.assertTrue(world.multiworld.can_beat_game())
                            self.assertFalse(world.multiworld.get_unfilled_locations())
                            for location in world.get_locations():
                                if location.progress_type == LocationProgressType.EXCLUDED:
                                    self.assertTrue(location.item.excludable)
