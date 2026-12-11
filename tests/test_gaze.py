import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
try:
    import numpy as np
    import gaze
except ImportError:  # the gaze step lives in .venv: run with .venv/bin/python
    np = None

ON_MAC = sys.platform == 'darwin' and shutil.which('xcrun') and shutil.which('ffmpeg')


def fake_eye(cx=100.0, cy=100.0, width=60.0, open_=0.3, gaze_xy=(0.0, 0.0)):
    return {'center': np.array([cx, cy]), 'u': np.array([1.0, 0.0]), 'v': np.array([0.0, 1.0]),
            'width': width, 'open': open_, 'gaze': np.array(gaze_xy, float),
            'iris': np.array([cx + gaze_xy[0] * width, cy + gaze_xy[1] * width])}


def track(gazes, opens=None):
    opens = opens or [0.3] * len(gazes)
    return [[fake_eye(gaze_xy=g, open_=o), fake_eye(cx=200, gaze_xy=g, open_=o)]
            for g, o in zip(gazes, opens)]


@unittest.skipIf(np is None, 'numpy missing: run with .venv/bin/python')
class PlanTests(unittest.TestCase):
    def test_glance_is_pulled_back_and_lens_frames_untouched(self):
        g = [(0, 0)] * 30 + [(0.08, 0)] * 30 + [(0, 0)] * 30
        fixes, summary = gaze.plan(track(g))
        self.assertTrue(np.allclose(fixes[:28], 0) and np.allclose(fixes[62:], 0))
        self.assertTrue(np.allclose(fixes[35:55], [-0.08, 0], atol=1e-6))
        self.assertEqual(summary['target'], [0.0, 0.0])

    def test_small_flicker_is_left_alone(self):
        g = [(0.01 * ((t % 3) - 1), 0) for t in range(60)]
        fixes, _ = gaze.plan(track(g))
        self.assertTrue(np.allclose(fixes, 0))

    def test_deliberate_look_away_is_left_alone(self):
        g = [(0, 0)] * 30 + [(0.3, 0)] * 30 + [(0, 0)] * 30
        fixes, _ = gaze.plan(track(g))
        self.assertTrue(np.allclose(fixes[35:55], 0))

    def test_pull_never_jumps_at_the_deadzone(self):
        sizes = np.linspace(0.0, 0.3, 61)
        pulls = []
        for s in sizes:
            fixes, _ = gaze.plan(track([(0, 0)] * 40 + [(float(s), 0)] * 9 + [(0, 0)] * 40))
            pulls.append(float(np.linalg.norm(fixes[44])))
        self.assertLess(max(np.abs(np.diff(pulls))), 0.04)
        self.assertEqual(pulls[0], 0.0)
        self.assertEqual(pulls[-1], 0.0)

    def test_a_short_blink_carries_the_pull_across(self):
        g = [(0, 0)] * 20 + [(0.08, 0)] * 20
        opens = [0.3] * 25 + [0.05] * 3 + [0.3] * 12
        fixes, summary = gaze.plan(track(g, opens))
        self.assertTrue(np.allclose(fixes[23:31], [-0.08, 0], atol=1e-6))
        self.assertEqual(summary['blinks'], 5)

    def test_eyes_closed_a_long_time_are_left_alone(self):
        g = [(0.08, 0)] * 10 + [(0, 0)] * 40
        opens = [0.3] * 15 + [0.05] * 10 + [0.3] * 25
        fixes, _ = gaze.plan(track(g, opens))
        self.assertTrue(np.allclose(fixes[14:26], 0))

    def test_head_turn_fades_the_pull(self):
        g = [(0, 0)] * 40 + [(0.08, 0)] * 20
        still = [np.array([0.0, 0.5])] * 60
        fixes, _ = gaze.plan(track(g), heads=still)
        self.assertTrue(np.allclose(fixes[45:58], [-0.08, 0], atol=1e-6))
        turned = still[:40] + [np.array([0.12, 0.5])] * 20
        fixes, summary = gaze.plan(track(g), heads=turned)
        self.assertTrue(np.allclose(fixes[45:58], 0))
        self.assertGreaterEqual(summary['head_turned'], 20)
        half = still[:40] + [np.array([0.075, 0.5])] * 20
        fixes, _ = gaze.plan(track(g), heads=half)
        self.assertTrue(np.allclose(fixes[45:58], [-0.04, 0], atol=1e-6))

    def test_no_nose_found_means_no_pull(self):
        g = [(0, 0)] * 40 + [(0.08, 0)] * 20
        heads = [np.array([0.0, 0.5])] * 40 + [None] * 20
        fixes, _ = gaze.plan(track(g), heads=heads)
        self.assertTrue(np.allclose(fixes[40:], 0))

    def test_head_pose_reads_the_nose_against_the_eyes(self):
        eyes = [fake_eye(cx=100), fake_eye(cx=200)]
        pose = gaze.head_pose({'ns': [[150, 140], [145, 150], [155, 150]]}, eyes)
        self.assertTrue(np.allclose(pose, [0.0, 0.4667], atol=1e-3))
        self.assertIsNone(gaze.head_pose({'ns': []}, eyes))
        self.assertIsNone(gaze.head_pose({'ns': [[1, 1]] * 3}, eyes[:1]))

    def test_lift_raises_the_target(self):
        fixes, summary = gaze.plan(track([(0, 0)] * 30), lift=0.05)
        self.assertAlmostEqual(summary['target'][1], -0.05)
        self.assertTrue(np.all(fixes[5:25, 1] < 0))  # the eyes move up

    def test_no_face_means_no_change(self):
        fixes, summary = gaze.plan([[] for _ in range(10)])
        self.assertTrue(np.allclose(fixes, 0))
        self.assertEqual(summary['moved'], 0)


@unittest.skipIf(np is None, 'numpy missing: run with .venv/bin/python')
class WarpTests(unittest.TestCase):
    def frame_with_iris(self, dx):
        img = np.full((200, 300, 3), 235, np.uint8)
        ys, xs = np.mgrid[0:200, 0:300]
        img[(xs - (100 + dx)) ** 2 + (ys - 100) ** 2 <= 9 ** 2] = 30
        return img

    def dark_center(self, img):
        ys, xs = np.nonzero(img[..., 0] < 100)
        return xs.mean(), ys.mean()

    def test_iris_moves_and_far_pixels_do_not(self):
        img = self.frame_with_iris(5)
        e = fake_eye(width=60, open_=0.35)
        before = img.copy()
        moved = gaze.warp_eye(img, e, np.array([-5 / 60, 0.0]))
        self.assertGreater(moved, 4.0)
        x, _ = self.dark_center(img)
        self.assertLess(abs(x - 100), 1.5)
        self.assertTrue(np.array_equal(img[:, 160:], before[:, 160:]))
        self.assertTrue(np.array_equal(img[:40], before[:40]))

    def test_warp_never_folds(self):
        img = self.frame_with_iris(0)
        moved = gaze.warp_eye(img, fake_eye(width=60, open_=0.3), np.array([0.5, 0.5]))
        self.assertLess(moved, 0.5 * 60 * np.sqrt(2))

    def test_tiny_fix_is_a_no_op(self):
        img = self.frame_with_iris(0)
        before = img.copy()
        self.assertEqual(gaze.warp_eye(img, fake_eye(), np.array([1e-4, 0])), 0.0)
        self.assertTrue(np.array_equal(img, before))

    def test_eye_geometry_and_iris_finder(self):
        img = self.frame_with_iris(6)
        contour = [[70, 100], [85, 91], [115, 91], [130, 100], [115, 109], [85, 109]]
        e = gaze.eye(contour, [[100, 100]], img)
        self.assertAlmostEqual(e['width'], 60)
        self.assertGreater(e['u'][0], 0.99)
        self.assertGreater(e['v'][1], 0.99)
        self.assertAlmostEqual(e['open'], 0.3)
        found = gaze.iris(img, e)
        self.assertLess(abs(found[0] - 106), 1.5)
        self.assertIsNone(gaze.eye(contour[:3], [[100, 100]]))


@unittest.skipIf(np is None or not ON_MAC, 'needs a Mac with Xcode tools, ffmpeg and numpy')
class MacTests(unittest.TestCase):
    def test_helper_answers_once_per_frame(self):
        blank = bytes(64 * 48 * 4) * 3
        out = subprocess.run([str(gaze.helper()), '64', '48'], input=blank,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout
        self.assertEqual(out.decode().split(), ['{"i":0}', '{"i":1}', '{"i":2}'])
        self.assertGreater(gaze.HELPER.stat().st_mtime, gaze.SWIFT.stat().st_mtime - 1)

    def test_no_face_take_comes_back_frame_for_frame(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp) / 'in.mp4', Path(tmp) / 'out.mp4'
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                            'testsrc=size=320x240:rate=30:duration=1', '-f', 'lavfi', '-i',
                            'sine=frequency=300:duration=1', '-c:v', 'libx264', '-pix_fmt',
                            'yuv420p', '-c:a', 'aac', '-shortest', str(src)], check=True)
            summary = gaze.correct(src, dst)
            self.assertEqual(summary['frames'], 30)
            self.assertEqual(summary['written'], 30)
            self.assertEqual(summary['moved'], 0)
            probe = subprocess.run(['ffprobe', '-v', 'error', '-count_frames', '-show_entries',
                                    'stream=codec_type,nb_read_frames', '-of', 'csv=p=0',
                                    str(dst)], capture_output=True, text=True).stdout.split()
            self.assertIn('video,30', probe)
            self.assertTrue(any(line.startswith('audio') for line in probe))


if __name__ == '__main__':
    unittest.main()
