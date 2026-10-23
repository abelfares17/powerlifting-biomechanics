"""Visualisation 2D d'une repetition de squat optimisee.

Le dessin est volontairement schematique : les segments representent le pied,
le tibia, la cuisse et le tronc dans le plan sagittal du modele. Il ne constitue
pas une reconstruction anatomique en trois dimensions.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from matplotlib import pyplot as plt
from matplotlib.animation import FuncAnimation
from matplotlib.artist import Artist
from matplotlib.axes import Axes
from matplotlib.figure import Figure

from powerlifting_biomechanics.biomechanics.squat_simulation import (
    RepetitionFrame,
    SquatPhase,
    SquatRepetition,
)
from powerlifting_biomechanics.domain import Point2D


_REQUIRED_POINTS = {"heel", "toe", "ankle", "knee", "hip", "shoulder", "barbell"}


@dataclass(frozen=True)
class SquatVisualizationStyle:
    """Style graphique commun aux vues statique et animee."""

    foot_color: str = "#202124"
    shank_color: str = "#2878B5"
    thigh_color: str = "#E07A2D"
    torso_color: str = "#3A923A"
    joint_color: str = "#202124"
    barbell_color: str = "#7A1F3D"
    cop_color: str = "#D62728"
    trajectory_color: str = "#7356A8"
    line_width: float = 3.0
    joint_size: float = 5.5
    bar_half_width_m: float = 0.12

    def __post_init__(self) -> None:
        if self.line_width <= 0:
            raise ValueError("line_width doit etre strictement positif.")
        if self.joint_size <= 0:
            raise ValueError("joint_size doit etre strictement positif.")
        if self.bar_half_width_m <= 0:
            raise ValueError("bar_half_width_m doit etre strictement positif.")


def _validate_positions(positions: Mapping[str, Point2D]) -> None:
    missing = _REQUIRED_POINTS.difference(positions)
    if missing:
        names = ", ".join(sorted(missing))
        raise ValueError(f"Positions manquantes pour le squelette : {names}")


def _validate_repetition(repetition: SquatRepetition) -> None:
    if not repetition.frames:
        raise ValueError("La repetition doit contenir au moins une frame.")
    for frame in repetition.frames:
        _validate_positions(frame.posture.positions)


def select_frame_indices(
    repetition: SquatRepetition,
    skeleton_count: int = 7,
) -> tuple[int, ...]:
    """Selectionne des postures reparties autour du bottom.

    Le debut, le bottom et la fin sont toujours inclus. Si moins de trois
    postures existent, toutes les postures sont retournees.
    """

    _validate_repetition(repetition)
    if skeleton_count < 3:
        raise ValueError("skeleton_count doit etre superieur ou egal a 3.")

    frame_count = len(repetition.frames)
    if skeleton_count >= frame_count:
        return tuple(range(frame_count))

    bottom_index = min(repetition.half_steps, frame_count - 1)
    before_count = (skeleton_count - 1 + 1) // 2
    after_count = skeleton_count - 1 - before_count

    def evenly_spaced(start: int, stop: int, count: int) -> list[int]:
        if count <= 0:
            return []
        if count == 1:
            return [start]
        return [
            round(start + position * (stop - start) / (count - 1))
            for position in range(count)
        ]

    before = evenly_spaced(0, bottom_index - 1, before_count)
    after = evenly_spaced(bottom_index + 1, frame_count - 1, after_count)
    return tuple(before + [bottom_index] + after)


def draw_squat_posture(
    ax: Axes,
    positions: Mapping[str, Point2D],
    *,
    cop_x_m: float | None = None,
    style: SquatVisualizationStyle | None = None,
    alpha: float = 1.0,
    label_segments: bool = True,
) -> dict[str, Artist]:
    """Dessine un squelette sagittal sur des axes existants.

    La fonction ne modifie ni les limites ni le rapport d'aspect des axes afin
    de pouvoir superposer plusieurs postures sans effet de bord.
    """

    _validate_positions(positions)
    if not 0.0 <= alpha <= 1.0:
        raise ValueError("alpha doit etre compris entre 0 et 1.")

    style = style or SquatVisualizationStyle()
    no_label = "_nolegend_"
    labels = {
        "foot": "Pied" if label_segments else no_label,
        "shank": "Tibia" if label_segments else no_label,
        "thigh": "Cuisse" if label_segments else no_label,
        "torso": "Tronc" if label_segments else no_label,
        "barbell": "Barre" if label_segments else no_label,
        "cop": "CoP (centre de pression)" if label_segments else no_label,
    }

    heel = positions["heel"]
    toe = positions["toe"]
    ankle = positions["ankle"]
    knee = positions["knee"]
    hip = positions["hip"]
    shoulder = positions["shoulder"]
    barbell = positions["barbell"]

    foot, = ax.plot(
        [heel.x, toe.x],
        [heel.y, toe.y],
        color=style.foot_color,
        linewidth=style.line_width + 1.0,
        alpha=alpha,
        solid_capstyle="round",
        label=labels["foot"],
        zorder=3,
    )
    shank, = ax.plot(
        [ankle.x, knee.x],
        [ankle.y, knee.y],
        color=style.shank_color,
        linewidth=style.line_width,
        alpha=alpha,
        label=labels["shank"],
        zorder=3,
    )
    thigh, = ax.plot(
        [knee.x, hip.x],
        [knee.y, hip.y],
        color=style.thigh_color,
        linewidth=style.line_width,
        alpha=alpha,
        label=labels["thigh"],
        zorder=3,
    )
    torso, = ax.plot(
        [hip.x, shoulder.x],
        [hip.y, shoulder.y],
        color=style.torso_color,
        linewidth=style.line_width,
        alpha=alpha,
        label=labels["torso"],
        zorder=3,
    )
    joints, = ax.plot(
        [ankle.x, knee.x, hip.x, shoulder.x],
        [ankle.y, knee.y, hip.y, shoulder.y],
        linestyle="none",
        marker="o",
        markersize=style.joint_size,
        markerfacecolor="white",
        markeredgecolor=style.joint_color,
        alpha=alpha,
        label=no_label,
        zorder=4,
    )
    bar, = ax.plot(
        [barbell.x - style.bar_half_width_m, barbell.x + style.bar_half_width_m],
        [barbell.y, barbell.y],
        color=style.barbell_color,
        linewidth=style.line_width,
        marker="o",
        markersize=style.joint_size + 1.5,
        markevery=[0, 1],
        alpha=alpha,
        label=labels["barbell"],
        zorder=5,
    )

    artists: dict[str, Artist] = {
        "foot": foot,
        "shank": shank,
        "thigh": thigh,
        "torso": torso,
        "joints": joints,
        "barbell": bar,
    }
    if cop_x_m is not None:
        cop, = ax.plot(
            [cop_x_m],
            [0.0],
            linestyle="none",
            marker="^",
            markersize=style.joint_size + 2.0,
            color=style.cop_color,
            alpha=alpha,
            label=labels["cop"],
            zorder=5,
        )
        artists["cop"] = cop

    return artists


def _configure_axes(
    ax: Axes,
    repetition: SquatRepetition,
    style: SquatVisualizationStyle,
) -> None:
    x_values: list[float] = []
    y_values: list[float] = [0.0]
    for frame in repetition.frames:
        for name in _REQUIRED_POINTS:
            point = frame.posture.positions[name]
            x_values.append(point.x)
            y_values.append(point.y)
        x_values.append(frame.posture.cop_x_m)

    x_values.extend(
        [
            min(frame.posture.positions["barbell"].x for frame in repetition.frames)
            - style.bar_half_width_m,
            max(frame.posture.positions["barbell"].x for frame in repetition.frames)
            + style.bar_half_width_m,
        ]
    )
    x_min, x_max = min(x_values), max(x_values)
    y_min, y_max = min(y_values), max(y_values)
    span = max(x_max - x_min, y_max - y_min, 0.5)
    padding = 0.08 * span

    ax.set_xlim(x_min - padding, x_max + padding)
    ax.set_ylim(min(-0.03, y_min - padding), y_max + padding)
    ax.axhline(0.0, color="#777777", linewidth=1.0, zorder=0)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlabel("Position horizontale (m)")
    ax.set_ylabel("Hauteur (m)")
    ax.grid(alpha=0.2)


def plot_squat_trajectory(
    repetition: SquatRepetition,
    *,
    skeleton_count: int = 7,
    ax: Axes | None = None,
    style: SquatVisualizationStyle | None = None,
    show_cop: bool = True,
) -> tuple[Figure, Axes]:
    """Superpose des postures et la trajectoire complete de la barre."""

    _validate_repetition(repetition)
    style = style or SquatVisualizationStyle()
    if ax is None:
        figure, ax = plt.subplots(figsize=(11.0, 7.0))
        figure.subplots_adjust(right=0.72)
    else:
        figure = ax.figure

    _configure_axes(ax, repetition, style)
    indices = select_frame_indices(repetition, skeleton_count)

    for index in indices:
        frame = repetition.frames[index]
        is_bottom = frame.phase is SquatPhase.BOTTOM
        draw_squat_posture(
            ax,
            frame.posture.positions,
            cop_x_m=frame.posture.cop_x_m if show_cop and is_bottom else None,
            style=style,
            alpha=1.0 if is_bottom else 0.20,
            label_segments=is_bottom,
        )

    bar_x = [frame.posture.positions["barbell"].x for frame in repetition.frames]
    bar_y = [frame.posture.positions["barbell"].y for frame in repetition.frames]
    ax.plot(
        bar_x,
        bar_y,
        color=style.trajectory_color,
        linewidth=2.2,
        linestyle="--",
        label="Trajectoire de barre",
        zorder=2,
    )
    ax.plot(
        [bar_x[0], bar_x[repetition.half_steps]],
        [bar_y[0], bar_y[repetition.half_steps]],
        linestyle="none",
        marker="o",
        color=style.trajectory_color,
        markersize=5.5,
        label="Debut / bottom",
        zorder=6,
    )
    ax.set_title("Trajectoire du squat optimise (projection sagittale 2D)")
    ax.legend(
        loc="center left",
        bbox_to_anchor=(1.02, 0.5),
        borderaxespad=0.0,
    )
    return figure, ax


def _update_skeleton_artists(
    artists: Mapping[str, Artist],
    frame: RepetitionFrame,
    style: SquatVisualizationStyle,
) -> None:
    positions = frame.posture.positions
    heel, toe = positions["heel"], positions["toe"]
    ankle, knee = positions["ankle"], positions["knee"]
    hip, shoulder = positions["hip"], positions["shoulder"]
    barbell = positions["barbell"]

    artists["foot"].set_data([heel.x, toe.x], [heel.y, toe.y])
    artists["shank"].set_data([ankle.x, knee.x], [ankle.y, knee.y])
    artists["thigh"].set_data([knee.x, hip.x], [knee.y, hip.y])
    artists["torso"].set_data([hip.x, shoulder.x], [hip.y, shoulder.y])
    artists["joints"].set_data(
        [ankle.x, knee.x, hip.x, shoulder.x],
        [ankle.y, knee.y, hip.y, shoulder.y],
    )
    artists["barbell"].set_data(
        [barbell.x - style.bar_half_width_m, barbell.x + style.bar_half_width_m],
        [barbell.y, barbell.y],
    )
    artists["cop"].set_data([frame.posture.cop_x_m], [0.0])


def animate_squat_repetition(
    repetition: SquatRepetition,
    *,
    interval_ms: int = 80,
    ax: Axes | None = None,
    style: SquatVisualizationStyle | None = None,
    show_trail: bool = True,
    repeat: bool = True,
) -> tuple[Figure, FuncAnimation]:
    """Cree une animation Matplotlib de la repetition optimisee.

    Le second element retourne doit rester reference jusqu'a l'appel a
    ``plt.show()`` ou ``animation.save(...)``.
    """

    _validate_repetition(repetition)
    if interval_ms <= 0:
        raise ValueError("interval_ms doit etre strictement positif.")

    style = style or SquatVisualizationStyle()
    if ax is None:
        figure, ax = plt.subplots(figsize=(11.0, 7.0))
        figure.subplots_adjust(right=0.72)
    else:
        figure = ax.figure

    _configure_axes(ax, repetition, style)
    first = repetition.frames[0]
    skeleton_artists = draw_squat_posture(
        ax,
        first.posture.positions,
        cop_x_m=first.posture.cop_x_m,
        style=style,
        label_segments=True,
    )

    full_bar_x = [
        frame.posture.positions["barbell"].x for frame in repetition.frames
    ]
    full_bar_y = [
        frame.posture.positions["barbell"].y for frame in repetition.frames
    ]
    ax.plot(
        full_bar_x,
        full_bar_y,
        color=style.trajectory_color,
        linewidth=1.2,
        linestyle=":",
        alpha=0.35,
        label="Trajectoire complete",
        zorder=1,
    )
    trail, = ax.plot(
        [],
        [],
        color=style.trajectory_color,
        linewidth=2.4,
        label="Trajectoire parcourue",
        zorder=2,
    )
    metrics = ax.text(
        1.03,
        0.58,
        "",
        transform=ax.transAxes,
        va="top",
        ha="left",
        fontsize=9,
        bbox={"boxstyle": "round", "facecolor": "white", "alpha": 0.82},
    )
    ax.legend(
        loc="upper left",
        bbox_to_anchor=(1.02, 1.0),
        borderaxespad=0.0,
    )

    phase_labels = {
        SquatPhase.STANDING: "debout",
        SquatPhase.DESCENT: "descente",
        SquatPhase.BOTTOM: "bottom",
        SquatPhase.ASCENT: "remontee",
    }

    def update(frame_index: int) -> tuple[Artist, ...]:
        frame = repetition.frames[frame_index]
        _update_skeleton_artists(skeleton_artists, frame, style)
        if show_trail:
            trail.set_data(
                full_bar_x[: frame_index + 1],
                full_bar_y[: frame_index + 1],
            )
        else:
            trail.set_data([], [])

        positions = frame.posture.positions
        depth_margin_m = positions["knee"].y - positions["hip"].y
        depth_status = "oui" if depth_margin_m > 0 else "non"
        midfoot_x_m = (positions["heel"].x + positions["toe"].x) / 2.0
        cop_midfoot_deviation_cm = (
            frame.posture.cop_x_m - midfoot_x_m
        ) * 100.0
        metrics.set_text(
            f"Phase : {phase_labels[frame.phase]}\n"
            f"Temps normalise : {frame.normalized_time:.2f}\n"
            f"Genou : {frame.posture.joint_angles.knee_deg:.1f} deg\n"
            f"Hanche : {frame.posture.joint_angles.hip_deg:.1f} deg\n"
            f"Profondeur IPF (proxy) : {depth_status}\n"
            f"Marge : {depth_margin_m * 100.0:+.1f} cm\n"
            f"CoP - midfoot : {cop_midfoot_deviation_cm:+.1f} cm\n"
            f"Utilisation max. : {frame.posture.utilization.bottleneck:.2f}"
        )
        ax.set_title(
            "Squat optimise - "
            f"frame {frame_index + 1}/{len(repetition.frames)}"
        )
        return (*skeleton_artists.values(), trail, metrics)

    animation = FuncAnimation(
        figure,
        update,
        frames=len(repetition.frames),
        interval=interval_ms,
        blit=False,
        repeat=repeat,
    )
    return figure, animation
