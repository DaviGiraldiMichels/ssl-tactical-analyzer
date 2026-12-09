import unittest

from src.metrics.transitions import TransitionAnalyzer
from src.parser.cleaner import MatchSnapshot
from src.parser.proto_decoder import BallState, RobotState


class TestTransitionsAndPressing(unittest.TestCase):
    def _make_snapshot(
        self,
        t: float,
        bx: float,
        by: float,
        y_bots=None,
        b_bots=None,
        ref_cmd: str = "NORMAL_START",
    ) -> MatchSnapshot:
        y_dict = {
            r_id: RobotState(robot_id=r_id, team="yellow", x=x, y=y, orientation=0.0)
            for r_id, x, y in (y_bots or [])
        }
        b_dict = {
            r_id: RobotState(robot_id=r_id, team="blue", x=x, y=y, orientation=3.14)
            for r_id, x, y in (b_bots or [])
        }
        return MatchSnapshot(
            timestamp_sec=t,
            ball=BallState(x=bx, y=by, z=0.0, vx=0.0, vy=0.0),
            robots_yellow=y_dict,
            robots_blue=b_dict,
            referee_command=ref_cmd,
        )

    def test_high_press_recovery_and_recovery_time(self):
        analyzer = TransitionAnalyzer(field_length_meters=9.0, pressing_radius_m=0.75)

        # Yellow has ball in opponent half (x=2.0)
        analyzer.process_snapshot(
            self._make_snapshot(1.0, 2.0, 0.0, y_bots=[(1, 1.9, 0.0)], b_bots=[(2, 2.5, 0.0)]),
            possession_team="yellow",
            possession_robot=1,
        )
        # Yellow loses ball to Blue at t=2.0 (Blue pressing tightly at 0.5m previously, now takes it)
        analyzer.process_snapshot(
            self._make_snapshot(2.0, 2.2, 0.0, y_bots=[(1, 1.7, 0.0)], b_bots=[(2, 2.25, 0.0)]),
            possession_team="blue",
            possession_robot=2,
        )
        # Yellow wins ball back in opponent half (x=1.8) within 2.5s -> High Press Recovery!
        analyzer.process_snapshot(
            self._make_snapshot(4.5, 1.8, 0.0, y_bots=[(1, 1.75, 0.0)], b_bots=[(2, 2.9, 0.0)]),
            possession_team="yellow",
            possession_robot=1,
        )

        self.assertEqual(analyzer.yellow_stats.recovery_events_count, 1)
        self.assertAlmostEqual(analyzer.yellow_stats.avg_recovery_time_sec, 2.5, places=2)
        self.assertEqual(analyzer.yellow_stats.high_press_recoveries, 1)
        self.assertEqual(analyzer.yellow_stats.pressing_frames, 1)
        self.assertAlmostEqual(analyzer.yellow_stats.pressing_intensity_pct, 100.0, places=1)

    def test_fast_offensive_transition_counter_attack(self):
        analyzer = TransitionAnalyzer(
            field_length_meters=9.0,
            counter_attack_window_sec=4.5,
            counter_attack_min_progress_m=2.0,
        )

        # Blue holds ball in yellow defensive half (x=-2.0)
        analyzer.process_snapshot(
            self._make_snapshot(10.0, -2.0, 0.0, y_bots=[(1, -2.3, 0.0)], b_bots=[(2, -1.9, 0.0)]),
            possession_team="blue",
            possession_robot=2,
        )
        # Yellow intercepts / wins possession at x=-2.0
        analyzer.process_snapshot(
            self._make_snapshot(10.5, -2.0, 0.0, y_bots=[(1, -2.05, 0.0)], b_bots=[(2, -1.2, 0.0)]),
            possession_team="yellow",
            possession_robot=1,
        )
        # Yellow progresses ball rapidly +2.6m forward in 2.0s -> Fast Transition!
        analyzer.process_snapshot(
            self._make_snapshot(12.5, 0.6, 0.0, y_bots=[(1, 0.55, 0.0)], b_bots=[(2, 2.0, 0.0)]),
            possession_team="yellow",
            possession_robot=1,
        )

        self.assertEqual(analyzer.yellow_stats.transitions_started, 1)
        self.assertEqual(analyzer.yellow_stats.fast_transitions, 1)
        fast_events = [e for e in analyzer.events if e.event_type == "fast_transition"]
        self.assertEqual(len(fast_events), 1)
        self.assertEqual(fast_events[0].team, "yellow")
        self.assertGreaterEqual(fast_events[0].distance_progressed_m, 2.0)

    def test_referee_stoppage_resets_windows_and_ignores_halt(self):
        analyzer = TransitionAnalyzer(field_length_meters=9.0)

        # HALT frames must not accumulate pressing or transitions
        analyzer.process_snapshot(
            self._make_snapshot(0.0, 0.0, 0.0, y_bots=[(1, -0.5, 0.0)], b_bots=[(2, 0.1, 0.0)], ref_cmd="HALT"),
            possession_team="blue",
            possession_robot=2,
        )
        analyzer.process_snapshot(
            self._make_snapshot(1.0, 0.0, 0.0, y_bots=[(1, -0.1, 0.0)], b_bots=[(2, 0.5, 0.0)], ref_cmd="STOP"),
            possession_team="yellow",
            possession_robot=1,
        )

        self.assertEqual(analyzer.yellow_stats.opponent_possession_frames, 0)
        self.assertEqual(analyzer.yellow_stats.transitions_started, 0)
        self.assertEqual(len(analyzer.events), 0)


if __name__ == "__main__":
    unittest.main()
