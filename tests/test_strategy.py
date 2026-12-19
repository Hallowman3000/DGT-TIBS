"""Synthetic executable quotes. ATR snapshots are injected to isolate order logic."""
from unittest import TestCase

from strategy import Config, DAY_MS, Engine, layout
from tib import Tick


def quote(engine, ms, bid=2000., ask=None, *, short=4., long=4., flow=False, seq=0):
    engine.on_tick(Tick(ms, seq, bid, round(bid+.1, 2) if ask is None else ask),
                   short, long, flow)


def active(**options):
    engine = Engine(Config(**options))
    for ms in range(0, 3707, 218):
        quote(engine, ms)
    return engine


class TestReplay(TestCase):
    def test_delayed_fill_snapshot_and_no_duplicate(self):
        e = Engine()
        quote(e, 0)
        quote(e, 217, 2001.)
        self.assertFalse(e.positions)
        quote(e, 218, 1998., short=6)
        quote(e, 218, 1998.1, seq=1)
        self.assertEqual(e.positions[(1, 0)].entry, 1998)
        self.assertEqual(e.positions[(1, 0)].stop, 2009)
        self.assertFalse(e.pending)
        quote(e, 500, 1998., short=3)
        self.assertEqual(e.positions[(1, 0)].stop, 2007)
        for i in range(1, 17):
            quote(e, 500+i*218, 1998., short=3)
            self.assertEqual(len(e.pending), i)
        self.assertEqual((len(e.positions), len(e.pending)), (1, 16))
        self.assertEqual(e.pending[(1, -8)].price, 1990)
        self.assertEqual(e.pending[(1, 8)].price, 2006)

    def test_absolute_rounding(self):
        g, orders = layout(Config(tick_size=.05), 1, 2000, 4.1)
        self.assertEqual([o.price for o in orders[:4]], [2001.05, 1999., 2002.05, 1997.95])
        self.assertEqual((g.lower, g.upper), (1990.8, 2009.25))

    def test_flow_volatility_risk(self):
        for kwargs in [dict(short=None), dict(long=None), dict(flow=True),
                       dict(short=8.01), dict(ask=2000.51), dict(short=.01)]:
            e = Engine()
            quote(e, 0, **kwargs)
            self.assertEqual(e.state, "idle")
        for options in [dict(max_exposure=.16), dict(deposit=80), dict(leverage=1)]:
            e = Engine(Config(**options))
            quote(e, 0)
            self.assertEqual(e.state, "idle")
        e = Engine(Config(block_flow=False))
        quote(e, 0, short=8., flow=True)
        self.assertEqual(e.state, "placing")
        self.assertEqual(e.events[0]["event"], "flow")
        for options in [dict(lots=.015), dict(lots=.001), dict(lots=101.)]:
            with self.assertRaises(ValueError):
                Config(**options)

    def test_first_eligible_quote_after_session_gap(self):
        e = Engine(session=lambda ms: 100 <= ms < 300 or ms >= 1000)
        quote(e, 0)
        self.assertFalse(e.requests)
        quote(e, 100)
        quote(e, 318, 2001.)
        self.assertFalse(e.positions)
        quote(e, 1040, 2003.)
        self.assertEqual(e.grid.center, 2003.)

    def test_stop_orders_use_opposite_side_to_limits(self):
        e = active(center_buy=True, upper_buy_stop=True, lower_sell_stop=True)
        self.assertEqual(e.grid.center, 2000.1)
        quote(e, 4500, 2001.)
        self.assertEqual(e.positions[(1, 1)].entry, 2001.1)
        quote(e, 4510, 1999.1)
        self.assertEqual(e.positions[(1, -1)].entry, 1999.1)
        self.assertEqual(e.positions[(1, -1)].side, -1)

    def test_sell_trail_frozen_atr_exact_minimum_and_no_loosen(self):
        e = active()
        p = e.positions[(1, 0)]
        quote(e, 4500, 1997.91, short=None)
        self.assertFalse(e.requests)
        quote(e, 4501, 1997.9, short=None)
        quote(e, 4718, 1997.9)
        self.assertEqual(p.stop, 2009.)
        quote(e, 4719, 1997.9)
        self.assertEqual(p.stop, 1999.)
        quote(e, 4720, 1997.71)
        quote(e, 4938, 1997.71)
        self.assertEqual(p.stop, 1999.)
        quote(e, 4939, 1997.7)
        quote(e, 5157, 1997.7)
        self.assertEqual(p.stop, 1998.8)
        quote(e, 5400, 1997.9)
        quote(e, 5700, 1997.9)
        self.assertEqual(p.stop, 1998.8)

    def test_rejected_modification_then_retry(self):
        e = active()
        quote(e, 4500, 1997.9)
        quote(e, 4718, 1999.)
        self.assertEqual(e.positions[(1, 0)].stop, 2009.)
        self.assertTrue(any(x["event"] == "reject" for x in e.events))
        quote(e, 4800, 1997.9)
        quote(e, 5018, 1997.9)
        self.assertEqual(e.positions[(1, 0)].stop, 1999.)

    def test_break_keeps_winner_defers_replacement_and_keeps_trailing(self):
        e = active()
        quote(e, 4500, 1991., flow=True)
        self.assertEqual(e.state, "retiring")
        self.assertAlmostEqual(e.metrics()["grid_break_losses"], .8)
        self.assertEqual(len(e.pending), 8)
        quote(e, 4718, 1991., flow=True)
        self.assertFalse(e.pending)
        self.assertEqual(e.state, "idle")
        self.assertEqual(set(e.positions), {(1, 0)})
        self.assertEqual(e.positions[(1, 0)].stop, 1992.1)
        quote(e, 4900, 1990., short=9.)
        quote(e, 5118, 1990., short=9.)
        self.assertEqual(e.positions[(1, 0)].stop, 1991.1)
        self.assertEqual(e.state, "idle")
        quote(e, 5200, 1990.)
        quote(e, 5418, 1990.)
        self.assertEqual(set(e.positions), {(1, 0), (2, 0)})

    def test_fill_beats_cancel_requires_second_close(self):
        e = active()
        quote(e, 4500, 1991.)
        quote(e, 4718, 2001.)
        self.assertIn((1, 1), e.positions)
        self.assertEqual(e.state, "retiring")
        quote(e, 4936, 2001.)
        self.assertFalse(e.positions)
        self.assertEqual(e.grid_id, 2)

    def test_abort_partial_placement(self):
        e = Engine()
        quote(e, 0)
        quote(e, 218)
        quote(e, 436)
        quote(e, 654, 1998.9)  # upper accepted, lower already touched
        self.assertEqual(e.state, "retiring")
        self.assertEqual(len(e.pending), 1)
        quote(e, 872, 1998.9, flow=True)
        self.assertFalse(e.positions or e.pending)
        self.assertEqual(e.metrics()["grid_breaks"], 0)

    def test_costs_and_drawdown_gate(self):
        e = active(commission=3, swap_short=-10, max_drawdown=.0001)
        quote(e, DAY_MS, 2008.9)
        quote(e, DAY_MS+218, 2008.9)
        result = e.metrics()
        self.assertEqual(result["trade_count"], 9)
        self.assertAlmostEqual(result["net_profit"], -(9 + .1 + 8*.1 + 9*.06))
        self.assertAlmostEqual(result["grid_break_losses"], -result["net_profit"])
        self.assertAlmostEqual(result["max_equity_drawdown"], -result["net_profit"])
        self.assertAlmostEqual(result["peak_exposure_lots"], .09)
        self.assertEqual(e.state, "idle")

    def test_exhausted_grid_retires_without_break(self):
        e = active(levels=1, trail_start=.1, trail_distance=.05)
        quote(e, 4000, 2001.)
        quote(e, 4100, 1998.9)
        quote(e, 4318, 1998.9)
        quote(e, 4500, 1999.5)
        quote(e, 4718, 1999.5)
        quote(e, 4800, 1999.3, flow=True)
        self.assertFalse(e.pending or e.positions)
        self.assertEqual(e.metrics()["trade_count"], 3)
        self.assertEqual(e.metrics()["grid_breaks"], 0)
        self.assertEqual(e.state, "idle")

    def test_boundary_while_placing_forces_abort(self):
        e = Engine()
        for ms in (0, 218, 436):
            quote(e, ms)
        quote(e, 654, 1991.)
        self.assertTrue(e.abort)
        quote(e, 872, 1991., short=None)
        self.assertFalse(e.pending or e.positions or e.requests)
        self.assertEqual(e.state, "idle")

    def test_freeze_distance_blocks_order_before_center(self):
        e = Engine(Config(freeze_distance=.9, upper_buy_stop=True))
        quote(e, 0)
        self.assertFalse(e.requests)

    def test_slippage_cannot_loosen_provisional_stop(self):
        for buy, fill_bid, expected in [(False, 2001., 2009.), (True, 1999., 1991.1)]:
            e = Engine(Config(center_buy=buy))
            quote(e, 0)
            quote(e, 218, fill_bid)
            quote(e, 436, fill_bid)
            self.assertEqual(e.positions[(1, 0)].stop, expected)
            self.assertEqual(len(e.pending), 1)
