import random
import unittest

import n170_emotion_task as task

FACES = task.FACE_CONDITION_NAMES


class N170EmotionDesignTests(unittest.TestCase):
    def test_bids_labels_remove_prefixes_and_invalid_characters(self):
        self.assertEqual(task.sanitize_bids_label("sub-P 001", "sub", "anonymous"), "P001")
        self.assertEqual(task.sanitize_bids_label("run-01", "run", "01"), "01")

    def test_design_matches_erp_core_defaults(self):
        report = task.validate_design(seed=170)
        self.assertEqual(report["practice_trials"], 10)
        self.assertEqual(report["main_trials"], 320)
        self.assertEqual(report["blocks"], 8)
        self.assertEqual(report["trials_per_block"], 40)
        self.assertEqual(report["condition_trial_counts"], task.EXPECTED_MAIN_TRIALS)
        self.assertEqual(report["stimulus_frames"], 18)
        self.assertEqual(report["isi_frame_range"], [66, 78])
        self.assertEqual(report["minimum_break_duration_s"], 20)

    def test_every_main_block_is_balanced(self):
        for seed in range(50):
            trials = task.build_main_trials(random.Random(seed), "up", "down")
            for block_number in range(1, task.BLOCKS + 1):
                block = [t for t in trials if t.block_number == block_number]
                self.assertEqual(len(block), task.TRIALS_BETWEEN_BREAKS)
                counts = {c.condition_name: 0 for c in task.CONDITIONS}
                for t in block:
                    counts[t.condition_name] += 1
                for name, n in counts.items():
                    if name not in FACES:
                        self.assertEqual(n, 10)
                self.assertEqual(sum(counts[n] for n in FACES), 10)
                self.assertEqual(counts["Neutral Faces"], 5)
                self.assertIn(counts["Fearful Faces"], (2, 3))
            # every pair of blocks: 5 fearful and 5 angry
            for first in range(1, task.BLOCKS + 1, 2):
                pair = [t for t in trials if t.block_number in (first, first + 1)]
                self.assertEqual(sum(t.condition_name == "Fearful Faces" for t in pair), 5)
                self.assertEqual(sum(t.condition_name == "Angry Faces" for t in pair), 5)

    def test_main_images_each_repeat_twice(self):
        trials = task.build_main_trials(random.Random(170), "up", "down")
        for condition in task.CONDITIONS:
            ct = [t for t in trials if t.condition_name == condition.condition_name]
            counts = {
                path: sum(t.stimulus_path == path for t in ct)
                for path in task.condition_files(condition)
            }
            self.assertEqual(set(counts.values()), {2})

    def test_each_image_appears_once_before_the_second_cycle(self):
        trials = task.build_main_trials(random.Random(170), "up", "down")
        blocks_per_cycle = task.BLOCKS // 2
        for cycle_number in (0, 1):
            first_block = cycle_number * blocks_per_cycle + 1
            cycle = [
                t for t in trials
                if first_block <= t.block_number < first_block + blocks_per_cycle
            ]
            for condition in task.CONDITIONS:
                ct = [t for t in cycle if t.condition_name == condition.condition_name]
                self.assertEqual(len(ct), len(task.condition_files(condition)))
                self.assertEqual(
                    {t.stimulus_path for t in ct}, set(task.condition_files(condition))
                )

    def test_trigger_code_ranges(self):
        trials = task.build_main_trials(random.Random(170), "up", "down")
        expected = {
            "Neutral Faces": (1, 20),
            "Fearful Faces": (81, 90),
            "Angry Faces": (91, 100),
            "Cars": (41, 80),
            "Scrambled Faces": (101, 140),
            "Scrambled Cars": (141, 180),
        }
        for name, expected_range in expected.items():
            codes = [t.port_code for t in trials if t.condition_name == name]
            self.assertEqual((min(codes), max(codes)), expected_range)
            self.assertEqual(len(set(codes)), expected_range[1] - expected_range[0] + 1)

    def test_emotional_faces_are_objects(self):
        trials = task.build_main_trials(random.Random(170), "up", "down")
        for t in trials:
            if t.condition_name in FACES:
                self.assertEqual(t.correct_key, "up")

    def test_face_stimulus_folders(self):
        names = {
            c.condition_name: {p.name for p in task.condition_files(c)}
            for c in task.CONDITIONS
        }
        self.assertTrue(all(n.startswith("KDEF_") and n.endswith("AFS.bmp") for n in names["Fearful Faces"]))
        self.assertTrue(all(n.startswith("KDEF_") and n.endswith("ANS.bmp") for n in names["Angry Faces"]))
        self.assertTrue(all(n.startswith("back_") for n in names["Neutral Faces"]))


if __name__ == "__main__":
    unittest.main()
