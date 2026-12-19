import tempfile
import unittest
from pathlib import Path

from replay import run, sessions
from strategy import Config
from synthetic import START, rows
from tib import Tick


class Integration(unittest.TestCase):
    def test_history_only_then_delayed_live(self):
        summary, events = run((Tick(*r) for r in rows()), START, START+3707, Config())
        self.assertEqual(summary['warmup']['bars'], 100)
        self.assertEqual(summary['warmup']['tick_count'], 65001)
        self.assertEqual(summary['live_ticks'], 35)
        self.assertEqual(summary['results']['pending_orders'], 16)
        self.assertTrue(all(e['time_msc'] >= START for e in events))
        fill = next(e for e in events if e['event'] == 'fill')
        self.assertEqual(fill['time_msc'], START + 218)
        self.assertEqual(fill['price'], 2599.95)

    def test_sessions_and_cold_start(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'hours.csv'
            path.write_text('open_msc,close_msc\n1,4\n6,9\n')
            active = sessions(path)
            self.assertEqual([i for i in range(11) if active(i)], [1,2,3,6,7,8])
            summary, events = run([Tick(0,0,2000.,2000.1), Tick(1,0,2001.,2001.1)],
                                  1, 2, Config(), session=active)
            self.assertFalse(summary['ready'])
            self.assertEqual(summary['warmup']['tick_count'], 1)
            self.assertFalse(any(e['event'] == 'request' for e in events))
