"""Synthetic quotes only, with explicit source order."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import duckdb

from tib import Builder, LOOKBACK_MS, Tick, ticks, warmup


def bars(builder, prices):
    for seq, price in enumerate(prices):
        bar = builder.push(Tick(123, seq, price - .125, price + .125))
        if bar:
            yield bar


class Bars(unittest.TestCase):
    def test_mid_initial_unchanged_and_cross_bar_sign(self):
        b = Builder()
        # Rising bid and falling ask leave mid unchanged until the third record.
        b.push(Tick(0, 0, 1999, 2001))
        b.push(Tick(0, 1, 1999.5, 2000.5))
        self.assertEqual((b.count, b.imbalance), (2, 0))
        for i in range(2, 52):
            result = b.push(Tick(0, i, 1998, 2000))
        self.assertEqual(result[2:9], (2000, 2000, 1999, 1999, 52, -50, 50))
        b.push(Tick(0, 52, 1998, 2000))
        self.assertEqual(b.imbalance, -1)
        with self.assertRaises(ValueError):
            b.push(Tick(0, 52, 1998, 2000))
        self.assertEqual(b.count, 1)

    def test_ohlc_gap_and_wilder(self):
        # TR 2, 8, 6. Each gap occurs just after the preceding bar closes.
        prices = [2000] + [2002]*50 + [2010]*50 + [2004]*50
        a, b, c = bars(Builder(short=2, long=3), prices)
        self.assertIsNone(a.atr_short)
        self.assertEqual(b.atr_short, 5)
        self.assertIsNone(b.atr_long)
        self.assertEqual(c.atr_short, 5.5)
        self.assertAlmostEqual(c.atr_long, 16 / 3)

    def test_default_readiness(self):
        b = Builder()
        completed = list(bars(b, [2000] + [2001]*5300))
        self.assertIsNone(completed[12].atr_short)
        self.assertAlmostEqual(completed[13].atr_short, 1 / 14)
        self.assertIsNone(completed[98].atr_long)
        self.assertAlmostEqual(completed[99].atr_long, .01)
        self.assertTrue(b.ready)

    def test_strict_flow_equality(self):
        for pairs, expected in [(286, True), (287, False), (288, False)]:
            # Each pair contributes zero net imbalance. 1+574+50 = 625.
            bar, = bars(Builder(), [2000] + [1999, 2000]*pairs + [2001]*50)
            self.assertEqual(bar.flow, expected)

    def test_adaptive_frozen_then_rolls(self):
        # First 19 close on up ticks. Bar 20 takes 150 ticks to reach +50.
        prices = [2000] + [2001]*950 + [2000, 2001]*50 + [2002]*50
        b = Builder()
        first = list(bars(b, prices))
        self.assertEqual([x.threshold for x in first], [50]*20)
        self.assertEqual(first[-1].count, 150)
        self.assertEqual(b.threshold, 54)
        for i in range(53):
            self.assertIsNone(b.push(Tick(124, i, 1999, 2001)))
            self.assertEqual(b.threshold, 54)
        self.assertEqual(b.push(Tick(124, 53, 1999, 2001)).imbalance, -54)
        self.assertEqual(b.threshold, 50)

    def test_bounds_and_preset(self):
        for bounds in [(49, 500), (50, 501), (80, 80), (80, 60), (51.2, 80)]:
            with self.assertRaises(ValueError):
                Builder(*bounds)
        for low, high in [(50, 500), (150, 300)]:
            b = Builder(low, high)
            prices = [2000] + [2001]*(19*low) + [2000, 2001]*6000 + [2002]*low
            completed = list(bars(b, prices))
            self.assertEqual(completed[-1].threshold, low)
            self.assertEqual(b.threshold, high)

    def test_window_and_handoff(self):
        start = LOOKBACK_MS + 1
        before = [Tick(0, 0, 2020, 2021), Tick(1, 0, 2000, 2001)]
        before += [Tick(start-1, i, 2001, 2002) for i in range(49)]
        after = [Tick(start, i, 2001, 2002) for i in range(2)]
        b = Builder()
        coverage, live = warmup(b, before + after, start)
        self.assertEqual(coverage, dict(tick_count=50, first_msc=1,
                                        last_msc=start-1, bars=0,
                                        partial_count=50, ready=False))
        self.assertIsNone(b.last)
        self.assertEqual(b.push(next(live)).count, 51)
        self.assertEqual(list(live), after[1:])

    def test_full_warmup_then_live_matches_uninterrupted(self):
        feed = [Tick(1000 + i // 3, i % 3, 2000 + i, 2001 + i)
                for i in range(5300)]
        b = Builder()
        report, live = warmup(b, feed, 2700)
        self.assertTrue(report['ready'])
        self.assertEqual(report['tick_count'], 5100)
        expected = Builder()
        for t in feed[:5100]:
            expected.push(t)
        self.assertEqual(b.last, expected.last)
        for t in live:
            self.assertEqual(b.push(t), expected.push(t))
        self.assertEqual(b.count, expected.count)

    def test_empty_history(self):
        for feed in [[], [Tick(1000, 1, 100, 101)]]:
            report, live = warmup(Builder(), feed, 1000)
            self.assertEqual(report['tick_count'], 0)
            self.assertFalse(report['ready'])
            self.assertEqual(list(live), feed)


class Files(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.csv = Path(tmp.name) / 'feed.csv'
        self.header = 'time_msc,seq,bid,ask\n'

    def test_duckdb_csv_parquet_equivalence(self):
        self.csv.write_text(self.header + '10,0,21,22\n1,10,11,12\n1,2,11,12\n')
        parquet = self.csv.with_suffix('.parquet')
        with duckdb.connect() as con:
            con.read_csv(str(self.csv)).write_parquet(str(parquet))
        for path in [self.csv, parquet]:
            self.assertEqual(list(ticks(path)),
                             [Tick(1, 2, 11, 12), Tick(1, 10, 11, 12),
                              Tick(10, 0, 21, 22)])

    def test_reject_bad_records(self):
        for data in ['', '1,1,2,3\n1,1,2,3', '0,0,3,2', '0,0,1,inf',
                     '0,0,0,1', '1.5,0,2,3', '1,-1,2,3', '1,0,,2']:
            self.csv.write_text(self.header + data)
            with self.subTest(data=data), self.assertRaises((ValueError, duckdb.Error)):
                list(ticks(self.csv))
