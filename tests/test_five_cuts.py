import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import five_cuts as fc


class TimingTests(unittest.TestCase):
    def setUp(self):
        self.words = [{'w': w, 'start': s, 'end': e, 'p': 0.9} for w, s, e in
                      [('Hello', 1, 1.4), ('um', 1.5, 1.7), ('world.', 2, 2.5),
                       ('Thirty', 4, 4.5), ('days?', 4.6, 5)]]

    def test_keep_and_fillers(self):
        spans = fc.keep_from_words(self.words, 6, .45, .1)
        self.assertTrue(all(not (s <= 1.6 <= e) for s, e in spans))
        self.assertGreater(len(spans), 1)

    def test_remap_drops_cut_words(self):
        spans = [[.9, 1.45], [1.9, 2.6], [3.9, 5.1]]
        result = fc.remap_words(self.words, spans)
        self.assertEqual([w['w'] for w in result], ['Hello', 'world.', 'Thirty', 'days?'])
        self.assertAlmostEqual(result[1]['start'], .65)

    def test_captions_and_shift(self):
        words = fc.remap_words(self.words, [[.9, 1.45], [1.9, 2.6], [3.9, 5.1]])
        cues = fc.caption_cues(words)
        self.assertTrue(all(len(c['text'].split()) <= 3 and c['end']-c['start'] <= 1.6 for c in cues))
        self.assertAlmostEqual(fc.shift_cues(cues, 2)[0]['start'], cues[0]['start'] + 2)

    def test_srt_parse_remap(self):
        cues = fc.parse_srt('1\n00:00:01,000 --> 00:00:02,500\nHello world\n')
        result = fc.remap_cues(cues, [[1, 1.4], [2, 2.5]])
        self.assertEqual(len(result), 2)
        self.assertAlmostEqual(result[1]['start'], .4)

    def test_cold_open_text(self):
        self.assertEqual(fc.find_cold_open_text(self.words, 'thirty days'), (3.95, 5.12))

    def test_auto(self):
        words = [{'w': f'{i}? ' if i == 20 else str(i), 'start': i*.3, 'end': i*.3+.25}
                 for i in range(35)]
        s, e = fc.auto_cold_open(words, 11)
        self.assertGreaterEqual(s, 1.65)
        self.assertTrue(2.5 <= e-s <= 7)


    def test_captions_break_at_sentence_end(self):
        words = [{'w': w, 'start': i*.3, 'end': i*.3+.25} for i, w in
                 enumerate(['It', 'lasts.', 'What', 'would', 'change?'])]
        texts = [c['text'] for c in fc.caption_cues(words)]
        self.assertEqual(texts, ['It lasts', 'What would change?'])

    def test_fill_gaps_hard_swap(self):
        cues = [{'start': 0, 'end': 1, 'text': 'a'}, {'start': 1.2, 'end': 2, 'text': 'b'},
                {'start': 3, 'end': 4, 'text': 'c'}]
        out = fc.fill_gaps(cues)
        self.assertEqual(out[0]['end'], 1.2)
        self.assertEqual(out[1]['end'], 2)

    def test_number_words_match_digits(self):
        words = [{'w': w, 'start': i, 'end': i+.5} for i, w in enumerate(['In', '30', 'days,'])]
        self.assertEqual(fc.find_cold_open_text(words, 'in thirty days'), (0, 2.62))

    def test_head_and_tail_pads(self):
        spans = fc.keep_from_words(self.words, 6, .45, .1)
        self.assertAlmostEqual(spans[0][0], 1 - fc.HEAD_PAD)
        self.assertAlmostEqual(spans[-1][1], 5 + fc.TAIL_PAD)

    def test_cta_said(self):
        words = [{'w': w, 'start': i, 'end': i + .5} for i, w in
                 enumerate('so comment the word growth below'.split())]
        self.assertTrue(fc.cta_said(words, 'Comment GROWTH below', 6))
        self.assertFalse(fc.cta_said(words, 'Book a free call today', 6))
        self.assertIsNone(fc.cta_said([], 'Comment GROWTH', 6))

    def test_ass_is_pixel_units(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'c.ass'
            fc.write_ass([{'start': 0, 'end': 1, 'text': 'Hello {there}'}], path, 1238)
            text = path.read_text()
        self.assertIn('PlayResY: 1920', text)
        self.assertIn(',698,1', text)  # 1920 - 1238 + 16 border
        self.assertIn('Hello there', text)


    def test_fillers_every_spelling(self):
        for word in ('um', 'Umm,', 'uhm', 'uh', 'Uhh.', 'er', 'erm', 'ah', 'hmm', 'Hm', 'mm'):
            self.assertTrue(fc.is_filler(word), word)
        for word in ('Mom', 'her', 'ahead', 'him', 'am', 'm', 'hum', 'umbrella'):
            self.assertFalse(fc.is_filler(word), word)

    def test_remap_keeps_a_clipped_word_once(self):
        words = [{'w': 'lasts.', 'start': 1.0, 'end': 2.0}, {'w': 'Next', 'start': 2.1, 'end': 2.4}]
        result = fc.remap_words(words, [[0.5, 1.3], [2.05, 2.5]])
        self.assertEqual([w['w'] for w in result], ['lasts.', 'Next'])
        self.assertAlmostEqual(result[0]['end'], .8)
        self.assertAlmostEqual(result[1]['start'], .85)

    def test_cut_holes_trims_dead_air_inside_a_word(self):
        spans = fc.cut_holes([[0, 10]], [[4, 6], [8, 8.1]], .1)
        self.assertEqual(spans, [[0, 4.1], [5.9, 10]])

    def test_snap_to_frames(self):
        spans = fc.snap_to_frames([[0.01, 1.02], [1.5, 2.49]], 30, 2.49)
        for s, e in spans:
            self.assertAlmostEqual(s * 30, round(s * 30))
        self.assertLessEqual(spans[-1][1], 2.49)

    def test_auto_starts_on_a_sentence(self):
        text = ('So here is the thing. In 30 days the roof was done and paid. '
                'That is it. Thanks for watching.').split()
        words = [{'w': w, 'start': i * .4, 'end': i * .4 + .3} for i, w in enumerate(text)]
        s, e = fc.auto_cold_open(words, words[-1]['end'])
        first = next(w for w in words if abs(w['start'] - s - .05) < .01)
        self.assertEqual(first['w'], 'In')
        self.assertTrue(any(abs(w['end'] + .12 - e) < .01 and w['w'] == 'paid.' for w in words))

    def test_cold_open_captions_hold_only_its_words(self):
        words = fc.words_between(self.words, 3.95, 5.12)
        self.assertEqual([w['w'] for w in words], ['Thirty', 'days?'])
        self.assertAlmostEqual(words[0]['start'], .05)


    def test_filler_inside_a_phrase_stays(self):
        words = [{'w': w, 'start': a, 'end': b} for w, a, b in
                 [('First,', 0, .4), ('um', .4, .6), ('what', .6, .8), ('it', .8, 1.0),
                  ('does.', 1.0, 1.4)]]
        spans = fc.keep_from_words(words, 2, .3, .1)
        self.assertTrue(any(s <= .5 <= e for s, e in spans))
        self.assertEqual([c['text'] for c in fc.caption_cues(words)], ['First', 'what it does'])

    def test_trim_pair_takes_exact_frames(self):
        # A fine source time base (1/90000) used to let millisecond rounding pull in an
        # extra frame per cut; 60 cuts drifted 2 seconds against the captions.
        import re
        for fps in (30.0, 30000 / 1001, 60.0, 24.0):
            spans = fc.snap_to_frames([[i + 1 / 30, i + 20 / 30] for i in range(60)], fps, 61)
            frames_total, audio_total = 0, 0.0
            for i, (s, e) in enumerate(spans):
                video, audio = fc.trim_pair(s, e, fps, i)
                vs, ve = map(float, re.search(r'trim=start=([\d.]+):end=([\d.]+)', video).groups())
                a_s, a_e = map(float, re.search(r'atrim=start=([\d.]+):end=([\d.]+)', audio).groups())
                kept = [k for k in range(int(62 * fps)) if vs <= round(k / fps * 90000) / 90000 < ve]
                self.assertEqual(len(kept), round((e - s) * fps))
                self.assertAlmostEqual(a_e - a_s, e - s, places=5)
                frames_total += len(kept)
                audio_total += a_e - a_s
            self.assertAlmostEqual(frames_total / fps, audio_total, places=3)

    def test_stretched_word_keeps_its_sound(self):
        # Whisper stretched "Go." over the pause after it; the audio shows the pause.
        words = [{'w': 'Go.', 'start': 0.0, 'end': 4.0}, {'w': 'Now.', 'start': 4.0, 'end': 4.4}]
        quiet = [[0.25, 3.7]]
        placed = fc.fit_words_to_sound(words, quiet)
        self.assertTrue(placed[0].get('ambiguous'))
        spans = fc.keep_from_words(words, 5.0, 0.3, 0.1)
        spans = fc.snap_to_frames(fc.cut_holes(spans, quiet, 0.1) or spans, 30.0, 5.0)
        for a, b in ((0.0, 0.25), (3.7, 4.4)):
            self.assertTrue(any(s <= a and b <= e for s, e in spans), (a, b, spans))
        body = fc.remap_words(placed, spans)
        self.assertEqual(body[0]['start'], 0.0)
        with self.assertRaisesRegex(ValueError, 'spans a pause'):
            fc.find_cold_open_text(body, 'Go')
        s, e = fc.find_cold_open_text(body, 'Now')
        self.assertLessEqual(s, body[1]['start'])

    def test_word_split_by_a_pause_never_loses_its_sound(self):
        # Codex round 3: "Yes." stretched back over Wait's tail; its sound is after the pause.
        words = [{'w': 'Wait.', 'start': 0.0, 'end': 0.3}, {'w': 'Yes.', 'start': 0.3, 'end': 3.9}]
        quiet = [[0.4, 3.5]]
        placed = fc.fit_words_to_sound(words, quiet)
        self.assertEqual(placed[0], words[0])
        self.assertTrue(placed[1].get('ambiguous'))
        word_spans = fc.keep_from_words(words, 5.0, 0.3, 0.1)
        word_spans = fc.cut_holes(word_spans, quiet, 0.1) or word_spans
        silence_spans = [[0.0, 0.52], [3.38, 5.0]]
        for spans in (word_spans, silence_spans):
            spans = fc.snap_to_frames(spans, 30.0, 5.0)
            self.assertTrue(any(s <= 3.5 and 3.9 <= e for s, e in spans), spans)
            body = fc.remap_words(placed, spans)
            yes = body[1]
            offset, acc = None, 0.0
            for s, e in spans:
                if s <= 3.5 < e:
                    offset = acc + 3.9 - s
                acc += e - s
            self.assertGreaterEqual(yes['end'], offset - 1e-9)
            with self.assertRaisesRegex(ValueError, 'spans a pause'):
                fc.find_cold_open_text(body, 'Yes')
            fc.find_cold_open_text(body, 'Wait')

    def test_one_sided_pause_trims_the_word(self):
        words = [{'w': 'So', 'start': 0.3, 'end': 3.9}]
        placed = fc.fit_words_to_sound(words, [[0.2, 3.5]])
        self.assertEqual((placed[0]['start'], placed[0]['end']), (3.5, 3.9))
        self.assertNotIn('ambiguous', placed[0])

    def test_auto_cold_open_skips_an_unsure_edge(self):
        words = [{'w': 'Intro.', 'start': 0.0, 'end': 1.0}, {'w': 'Thirty', 'start': 2.0, 'end': 2.5},
                 {'w': 'days', 'start': 2.5, 'end': 3.0}, {'w': 'is', 'start': 3.0, 'end': 3.5},
                 {'w': 'enough.', 'start': 3.5, 'end': 6.0}]
        self.assertEqual(fc.auto_cold_open(words, 10.0), (1.95, 6.12))
        words[-1] = {**words[-1], 'ambiguous': True}
        with self.assertRaises(ValueError):
            fc.auto_cold_open(words, 10.0)

    def test_edge_holes_leave_no_sliver(self):
        # Fable review: Whisper stretched the first and last words to the file edges.
        cases = [(([[0.0, 1.3]], [[0.0, 0.8]], 2.0), [[0.72, 1.3]]),
                 (([[0.82, 2.0]], [[1.35, 2.0]], 2.0), [[0.82, 1.6]]),
                 (([[0.0, 10.0]], [[4.0, 6.0]], 10.0), [[0.0, 4.1], [5.9, 10.0]])]
        for (spans, holes, total), want in cases:
            got = fc.cut_holes(spans, holes, 0.1, total)
            self.assertEqual(len(got), len(want))
            for g, w in zip(got, want):
                self.assertAlmostEqual(g[0], w[0], places=6)
                self.assertAlmostEqual(g[1], w[1], places=6)

    def test_declick_only_inside_the_take(self):
        first = fc.trim_pair(0.0, 2.0, 30.0, 0, fade_in=False, fade_out=True)[1]
        last = fc.trim_pair(3.0, 5.0, 30.0, 1, fade_in=True, fade_out=False)[1]
        self.assertNotIn('t=in', first)
        self.assertIn('afade=t=out:st=1.996000:d=0.004', first)
        self.assertIn('afade=t=in:st=0:d=0.004', last)
        self.assertNotIn('t=out', last)


if __name__ == '__main__':
    unittest.main()
