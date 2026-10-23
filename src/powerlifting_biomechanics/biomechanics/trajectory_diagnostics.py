"""Diagnostics quantitatifs d'une trajectoire de squat."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from powerlifting_biomechanics.biomechanics.squat_simulation import (
    SquatRepetition,
)


@dataclass(frozen=True)
class TransitionDiagnostic:
    """Maximum observe et transition concernee."""

    value: float
    from_frame: int
    to_frame: int
    component: str | None = None


@dataclass(frozen=True)
class TrajectoryDiagnostics:
    """Resume numerique de l'equilibre et de la continuite."""

    frame_count: int
    foot_length_m: float
    midfoot_x_m: float
    cop_min_x_m: float
    cop_max_x_m: float
    cop_excursion_m: float
    maximum_midfoot_deviation_m: float
    maximum_midfoot_deviation_foot_ratio: float
    maximum_cop_step: TransitionDiagnostic
    maximum_angle_step_deg: TransitionDiagnostic
    maximum_angle_acceleration_deg: TransitionDiagnostic
    bottom_depth_margin_m: float
    lockout_closure_error_deg: float
    cop_stays_in_support: bool

    def to_dict(self) -> dict[str, Any]:
        """Retourne une structure serialisable en JSON."""

        return asdict(self)

    def to_text(self) -> str:
        """Formate les indicateurs principaux pour la ligne de commande."""

        return "\n".join(
            (
                "Diagnostics de trajectoire",
                f"  Frames : {self.frame_count}",
                f"  Excursion CoP : {self.cop_excursion_m * 100.0:.2f} cm",
                "  Ecart CoP-midfoot maximal : "
                f"{self.maximum_midfoot_deviation_m * 100.0:.2f} cm "
                f"({self.maximum_midfoot_deviation_foot_ratio * 100.0:.1f} % du pied)",
                "  Pas CoP maximal : "
                f"{self.maximum_cop_step.value * 100.0:.2f} cm "
                f"(frames {self.maximum_cop_step.from_frame} -> "
                f"{self.maximum_cop_step.to_frame})",
                "  Pas angulaire maximal : "
                f"{self.maximum_angle_step_deg.value:.2f} deg "
                f"sur {self.maximum_angle_step_deg.component} "
                f"(frames {self.maximum_angle_step_deg.from_frame} -> "
                f"{self.maximum_angle_step_deg.to_frame})",
                "  Acceleration angulaire discrete maximale : "
                f"{self.maximum_angle_acceleration_deg.value:.2f} deg/frame^2",
                "  Marge de profondeur au bottom : "
                f"{self.bottom_depth_margin_m * 100.0:.2f} cm",
                "  Fermeture du cycle au lockout : "
                f"{self.lockout_closure_error_deg:.3e} deg",
            )
        )


def analyze_repetition(repetition: SquatRepetition) -> TrajectoryDiagnostics:
    """Calcule les diagnostics d'une repetition complete."""

    if len(repetition.frames) < 3:
        raise ValueError("La repetition doit contenir au moins trois frames.")

    first_positions = repetition.frames[0].posture.positions
    foot_min_x = min(first_positions["heel"].x, first_positions["toe"].x)
    foot_max_x = max(first_positions["heel"].x, first_positions["toe"].x)
    foot_length_m = foot_max_x - foot_min_x
    if foot_length_m <= 0:
        raise ValueError("La longueur du pied doit etre strictement positive.")
    midfoot_x = (foot_min_x + foot_max_x) / 2.0

    cop_positions = [frame.posture.cop_x_m for frame in repetition.frames]
    cop_steps = [
        abs(current - previous)
        for previous, current in zip(cop_positions, cop_positions[1:])
    ]
    maximum_cop_step_value = max(cop_steps)
    maximum_cop_step_index = cop_steps.index(maximum_cop_step_value)

    segment_names = ("tibia", "cuisse", "tronc")
    angle_steps: list[tuple[float, int, str]] = []
    for index, (previous, current) in enumerate(
        zip(repetition.frames, repetition.frames[1:])
    ):
        for component, previous_angle, current_angle in zip(
            segment_names,
            previous.posture.segment_angles_deg,
            current.posture.segment_angles_deg,
        ):
            angle_steps.append(
                (abs(current_angle - previous_angle), index, component)
            )
    maximum_angle_step_value, maximum_angle_step_index, step_component = max(
        angle_steps,
        key=lambda item: item[0],
    )

    accelerations: list[tuple[float, int, str]] = []
    for index in range(1, len(repetition.frames) - 1):
        previous = repetition.frames[index - 1].posture.segment_angles_deg
        current = repetition.frames[index].posture.segment_angles_deg
        following = repetition.frames[index + 1].posture.segment_angles_deg
        for component, before, center, after in zip(
            segment_names,
            previous,
            current,
            following,
        ):
            accelerations.append(
                (abs(after - 2.0 * center + before), index, component)
            )
    maximum_acceleration, acceleration_index, acceleration_component = max(
        accelerations,
        key=lambda item: item[0],
    )

    start_angles = repetition.frames[0].posture.segment_angles_deg
    end_angles = repetition.frames[-1].posture.segment_angles_deg
    closure_error = max(
        abs(start - end) for start, end in zip(start_angles, end_angles)
    )
    maximum_midfoot_deviation = max(
        abs(cop_x - midfoot_x) for cop_x in cop_positions
    )
    cop_stays_in_support = all(
        min(frame.posture.positions["heel"].x, frame.posture.positions["toe"].x)
        <= frame.posture.cop_x_m
        <= max(frame.posture.positions["heel"].x, frame.posture.positions["toe"].x)
        for frame in repetition.frames
    )

    return TrajectoryDiagnostics(
        frame_count=len(repetition.frames),
        foot_length_m=foot_length_m,
        midfoot_x_m=midfoot_x,
        cop_min_x_m=min(cop_positions),
        cop_max_x_m=max(cop_positions),
        cop_excursion_m=max(cop_positions) - min(cop_positions),
        maximum_midfoot_deviation_m=maximum_midfoot_deviation,
        maximum_midfoot_deviation_foot_ratio=(
            maximum_midfoot_deviation / foot_length_m
        ),
        maximum_cop_step=TransitionDiagnostic(
            value=maximum_cop_step_value,
            from_frame=maximum_cop_step_index,
            to_frame=maximum_cop_step_index + 1,
        ),
        maximum_angle_step_deg=TransitionDiagnostic(
            value=maximum_angle_step_value,
            from_frame=maximum_angle_step_index,
            to_frame=maximum_angle_step_index + 1,
            component=step_component,
        ),
        maximum_angle_acceleration_deg=TransitionDiagnostic(
            value=maximum_acceleration,
            from_frame=acceleration_index - 1,
            to_frame=acceleration_index + 1,
            component=acceleration_component,
        ),
        bottom_depth_margin_m=repetition.bottom_depth_margin_m,
        lockout_closure_error_deg=closure_error,
        cop_stays_in_support=cop_stays_in_support,
    )
