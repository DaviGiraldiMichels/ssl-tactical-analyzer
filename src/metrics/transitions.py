"""
Tactical Metric: Transitions, Counter-Attacks, and Defensive Pressing Intensity in SSL.
Tracks ball recovery times, high-press recoveries (Gegenpressing), fast offensive
transitions (counter-attacks), and defensive pressing pressure on the ball carrier.
"""

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from src.metrics.heatmap import is_match_in_play
from src.parser.cleaner import MatchSnapshot


@dataclass
class TransitionEvent:
    """Represents a significant tactical transition or high-press recovery."""

    timestamp: float
    event_type: str  # 'fast_transition' or 'high_press_recovery'
    team: str  # 'yellow' or 'blue'
    start_x: float
    start_y: float
    end_x: float
    end_y: float
    duration_sec: float
    distance_progressed_m: float


@dataclass
class TeamTransitionStats:
    """Aggregated transition and pressing statistics for one team."""

    team: str
    transitions_started: int = 0
    fast_transitions: int = 0
    high_press_recoveries: int = 0

    recovery_events_count: int = 0
    total_recovery_time_sec: float = 0.0

    opponent_possession_frames: int = 0
    pressing_frames: int = 0
    sum_nearest_defender_dist_m: float = 0.0

    @property
    def avg_recovery_time_sec(self) -> float:
        if self.recovery_events_count == 0:
            return 0.0
        return self.total_recovery_time_sec / self.recovery_events_count

    @property
    def pressing_intensity_pct(self) -> float:
        if self.opponent_possession_frames == 0:
            return 0.0
        return (self.pressing_frames / self.opponent_possession_frames) * 100.0

    @property
    def avg_pressing_dist_m(self) -> float:
        if self.opponent_possession_frames == 0:
            return 0.0
        return self.sum_nearest_defender_dist_m / self.opponent_possession_frames


class TransitionAnalyzer:
    """Evaluates offensive transitions, counter-attacks, and defensive pressing."""

    def __init__(
        self,
        field_length_meters: float = 9.0,
        pressing_radius_m: float = 0.75,
        min_recovery_gap_sec: float = 0.4,
        high_press_window_sec: float = 5.0,
        counter_attack_window_sec: float = 4.5,
        counter_attack_min_progress_m: float = 2.0,
    ):
        self.field_length = field_length_meters
        self.pressing_radius_m = pressing_radius_m
        self.min_recovery_gap_sec = min_recovery_gap_sec
        self.high_press_window_sec = high_press_window_sec
        self.counter_attack_window_sec = counter_attack_window_sec
        self.counter_attack_min_progress_m = counter_attack_min_progress_m

        self.yellow_stats = TeamTransitionStats(team="yellow")
        self.blue_stats = TeamTransitionStats(team="blue")
        self.events: List[TransitionEvent] = []

        self._last_clear_team: Optional[str] = None
        # Pending ball loss tracking: dict per team that lost possession
        self._pending_loss: Dict[str, dict] = {}
        # Active offensive transition window after winning possession
        self._active_gain: Optional[dict] = None

    def _stats_for(self, team: str) -> TeamTransitionStats:
        return self.yellow_stats if team == "yellow" else self.blue_stats

    def _is_in_opponent_half(self, x: float, team: str) -> bool:
        """Assumes Yellow attacks +X and Blue attacks -X."""
        return x > 0.0 if team == "yellow" else x < 0.0

    def _forward_progress(self, start_x: float, current_x: float, team: str) -> float:
        """Longitudinal ball progress towards opponent's goal."""
        return (current_x - start_x) if team == "yellow" else (start_x - current_x)

    def _reset_windows(self):
        self._pending_loss.clear()
        self._active_gain = None
        self._last_clear_team = None

    def process_snapshot(
        self,
        snapshot: MatchSnapshot,
        possession_team: str,
        possession_robot: Optional[int] = None,
    ):
        """Processes a single MatchSnapshot with its evaluated possession state."""
        if not is_match_in_play(snapshot.referee_command) or snapshot.ball is None:
            self._reset_windows()
            return

        t = snapshot.timestamp_sec
        bx, by = snapshot.ball.x, snapshot.ball.y

        # 1. Defensive pressing pressure during clear opponent possession
        if possession_team in ("yellow", "blue"):
            defending_team = "blue" if possession_team == "yellow" else "yellow"
            def_bots = (
                snapshot.robots_blue.values()
                if defending_team == "blue"
                else snapshot.robots_yellow.values()
            )
            if def_bots:
                min_dist = min(math.hypot(r.x - bx, r.y - by) for r in def_bots)
                def_stats = self._stats_for(defending_team)
                def_stats.opponent_possession_frames += 1
                def_stats.sum_nearest_defender_dist_m += min_dist
                if min_dist <= self.pressing_radius_m:
                    def_stats.pressing_frames += 1

        # 2. Track loss of clear possession
        if self._last_clear_team in ("yellow", "blue") and possession_team != self._last_clear_team:
            losing_team = self._last_clear_team
            if losing_team not in self._pending_loss:
                self._pending_loss[losing_team] = {
                    "loss_time": t,
                    "loss_x": bx,
                    "loss_y": by,
                    "contested_or_opp_touched": possession_team in ("contested", "yellow", "blue"),
                }

        if possession_team in ("contested", "yellow", "blue"):
            for l_team, info in self._pending_loss.items():
                if possession_team != l_team:
                    info["contested_or_opp_touched"] = True

        # 3. Check recovery or possession change when a team establishes clear control
        if possession_team in ("yellow", "blue"):
            # 3a. Did this team recover a previously lost ball?
            if possession_team in self._pending_loss:
                loss_info = self._pending_loss[possession_team]
                elapsed = t - loss_info["loss_time"]
                moved = math.hypot(bx - loss_info["loss_x"], by - loss_info["loss_y"])

                # Ignore tiny dribbler bounces (< 0.4s without opponent touch/significant movement)
                if (
                    elapsed >= self.min_recovery_gap_sec
                    or loss_info["contested_or_opp_touched"]
                    or moved >= 0.35
                ):
                    if elapsed <= 30.0:
                        t_stats = self._stats_for(possession_team)
                        t_stats.recovery_events_count += 1
                        t_stats.total_recovery_time_sec += elapsed

                        if (
                            elapsed <= self.high_press_window_sec
                            and self._is_in_opponent_half(bx, possession_team)
                        ):
                            t_stats.high_press_recoveries += 1
                            self.events.append(
                                TransitionEvent(
                                    timestamp=t,
                                    event_type="high_press_recovery",
                                    team=possession_team,
                                    start_x=loss_info["loss_x"],
                                    start_y=loss_info["loss_y"],
                                    end_x=bx,
                                    end_y=by,
                                    duration_sec=elapsed,
                                    distance_progressed_m=moved,
                                )
                            )
                del self._pending_loss[possession_team]

            # 3b. Possession flipped from opponent -> start offensive transition window
            if self._last_clear_team is not None and self._last_clear_team != possession_team:
                self._stats_for(possession_team).transitions_started += 1
                self._active_gain = {
                    "team": possession_team,
                    "start_time": t,
                    "start_x": bx,
                    "start_y": by,
                    "triggered": False,
                }
            elif self._last_clear_team is None and self._active_gain is None:
                self._active_gain = {
                    "team": possession_team,
                    "start_time": t,
                    "start_x": bx,
                    "start_y": by,
                    "triggered": False,
                }

            self._last_clear_team = possession_team

        # 4. Evaluate ongoing fast offensive transition (counter-attack)
        if self._active_gain is not None and not self._active_gain["triggered"]:
            g_team = self._active_gain["team"]
            elapsed = t - self._active_gain["start_time"]

            # End window if opponent establishes clear control or timeout expires
            if (possession_team in ("yellow", "blue") and possession_team != g_team) or (
                elapsed > self.counter_attack_window_sec
            ):
                self._active_gain = None
            else:
                progress = self._forward_progress(self._active_gain["start_x"], bx, g_team)
                if progress >= self.counter_attack_min_progress_m:
                    self._active_gain["triggered"] = True
                    self._stats_for(g_team).fast_transitions += 1
                    self.events.append(
                        TransitionEvent(
                            timestamp=t,
                            event_type="fast_transition",
                            team=g_team,
                            start_x=self._active_gain["start_x"],
                            start_y=self._active_gain["start_y"],
                            end_x=bx,
                            end_y=by,
                            duration_sec=elapsed,
                            distance_progressed_m=progress,
                        )
                    )

    def export_summary(
        self,
        yellow_passes_total: int = 0,
        blue_passes_total: int = 0,
        yellow_def_actions: int = 0,
        blue_def_actions: int = 0,
    ) -> dict:
        """Exports a JSON-serializable summary of transition & pressing metrics."""
        y_ppda = round(blue_passes_total / max(1, yellow_def_actions), 2) if blue_passes_total > 0 else 0.0
        b_ppda = round(yellow_passes_total / max(1, blue_def_actions), 2) if yellow_passes_total > 0 else 0.0

        return {
            "yellow": {
                "transitions_started": self.yellow_stats.transitions_started,
                "fast_transitions": self.yellow_stats.fast_transitions,
                "high_press_recoveries": self.yellow_stats.high_press_recoveries,
                "avg_recovery_time_sec": round(self.yellow_stats.avg_recovery_time_sec, 2),
                "pressing_intensity_pct": round(self.yellow_stats.pressing_intensity_pct, 1),
                "avg_pressing_dist_m": round(self.yellow_stats.avg_pressing_dist_m, 2),
                "ppda": y_ppda,
            },
            "blue": {
                "transitions_started": self.blue_stats.transitions_started,
                "fast_transitions": self.blue_stats.fast_transitions,
                "high_press_recoveries": self.blue_stats.high_press_recoveries,
                "avg_recovery_time_sec": round(self.blue_stats.avg_recovery_time_sec, 2),
                "pressing_intensity_pct": round(self.blue_stats.pressing_intensity_pct, 1),
                "avg_pressing_dist_m": round(self.blue_stats.avg_pressing_dist_m, 2),
                "ppda": b_ppda,
            },
        }
