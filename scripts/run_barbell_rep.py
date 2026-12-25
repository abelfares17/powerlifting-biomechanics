"""Point d'entrée mince pour exécuter le pipeline Jalon 2A sur un clip de squat."""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt

from powerlifting_biomechanics.domain.types import SquatPhase
from powerlifting_biomechanics.pipelines.barbell_pipeline import (
    BarbellPipelineConfig,
    BarbellPipelineResult,
    run_barbell_pipeline,
)


def save_summary_plot(result: BarbellPipelineResult, output_path: Path) -> None:
    """Sauvegarde un récapitulatif visuel (Y(t), Vy(t), bar path) avec phases."""
    states = result.filtered_states
    seg = result.segmentation

    t = [s.timestamp_s for s in states]
    x_cm = [s.barbell.x.position * 100.0 for s in states]
    y_m = [s.barbell.y.position for s in states]
    y_cm = [yi * 100.0 for yi in y_m]
    vy = [s.barbell.y.velocity for s in states]

    fig, axes = plt.subplots(1, 3, figsize=(15, 4.5))

    # 1. Hauteur Y(t) + marqueurs d'événements
    axes[0].plot(t, y_m, linewidth=2)
    event_colors = {
        SquatPhase.DESCENT_START: ("tab:orange", "Descent"),
        SquatPhase.BOTTOM_INFLECTION: ("tab:red", "Bottom"),
        SquatPhase.STICKING_REGION: ("tab:purple", "Sticking"),
        SquatPhase.LOCKOUT: ("tab:green", "Lockout"),
    }
    for ev in seg.events:
        if ev.phase in event_colors:
            color, label = event_colors[ev.phase]
            axes[0].axvline(ev.timestamp_s, color=color, linestyle="--", alpha=0.8, label=label)
    axes[0].set_title(f"Hauteur barre Y(t) — {seg.lift_id}")
    axes[0].set_xlabel("Temps (s)")
    axes[0].set_ylabel("Y (m)")
    axes[0].legend(loc="best", fontsize=8)
    axes[0].grid(True)

    # 2. Vitesse verticale Vy(t) + zone de sticking éventuelle
    axes[1].plot(t, vy, linewidth=2)
    axes[1].axhline(0.0, color="k", linestyle="--", linewidth=1)
    sticking_it = seg.get_interval(SquatPhase.STICKING_REGION)
    if sticking_it is not None:
        axes[1].axvspan(
            sticking_it.start_timestamp_s,
            sticking_it.end_timestamp_s,
            color="tab:purple",
            alpha=0.2,
            label="Sticking region",
        )
        axes[1].legend(loc="best", fontsize=8)
    axes[1].set_title("Vitesse verticale Vy(t)")
    axes[1].set_xlabel("Temps (s)")
    axes[1].set_ylabel("Vy (m/s)")
    axes[1].grid(True)

    # 3. Bar path (X, Y) en cm
    axes[2].plot(x_cm, y_cm, linewidth=2)
    axes[2].scatter([x_cm[0]], [y_cm[0]], color="tab:green", zorder=5, label="Départ")
    ev_bottom = seg.get_event(SquatPhase.BOTTOM_INFLECTION)
    if ev_bottom is not None:
        idx_map = {s.frame_index: i for i, s in enumerate(states)}
        ib = idx_map[ev_bottom.frame_index]
        axes[2].scatter([x_cm[ib]], [y_cm[ib]], color="tab:red", zorder=5, label="Bottom")
    axes[2].set_title("Bar path (cm)")
    axes[2].set_xlabel("X avant (cm)")
    axes[2].set_ylabel("Y haut (cm)")
    axes[2].axis("equal")
    axes[2].legend(loc="best", fontsize=8)
    axes[2].grid(True)

    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def print_summary(result: BarbellPipelineResult) -> None:
    """Affiche un résumé console des phases et métriques."""
    m = result.metrics
    print(f"\n=== Résumé Jalon 2A : {result.segmentation.lift_id} ===")
    print(
        f"Vidéo : {result.metadata.width_px}x{result.metadata.height_px} "
        f"@ {result.metadata.avg_fps:.2f} fps ({len(result.filtered_states)} frames)"
    )
    print("\nÉvénements :")
    for ev in result.segmentation.events:
        print(f"  - {ev.phase.value:<20s} : t={ev.timestamp_s:.3f} s (frame {ev.frame_index})")
    print("\nMétriques :")
    for metric in (
        m.bar_vertical_rom_m,
        m.bar_horizontal_drift_mm,
        m.mean_concentric_velocity_mps,
        m.mean_propulsive_velocity_mps,
        m.peak_concentric_velocity_mps,
        m.eccentric_duration_s,
        m.concentric_duration_s,
        m.total_rep_duration_s,
        m.sticking_min_velocity_mps,
        m.sticking_duration_s,
    ):
        if metric is not None:
            print(
                f"  - {metric.name:<30s} : {metric.value:.3f} ± {metric.uncertainty:.3f} {metric.unit}"
            )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Exécute le pipeline Jalon 2A (cinématique barre seule) sur une vidéo de squat."
    )
    parser.add_argument(
        "--video",
        type=Path,
        default=Path("data/interim/squat_far_rep1.mp4"),
        help="Chemin vers le clip vidéo (.mp4).",
    )
    parser.add_argument(
        "--lift-id",
        type=str,
        default="squat_far_rep1",
        help="Identifiant du lift (utilisé pour les exports).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Dossier de sortie (par défaut data/processed/<lift_id>).",
    )
    parser.add_argument(
        "--facing-sign",
        type=int,
        choices=(-1, 1),
        default=-1,
        help="+1 si l'athlète regarde à droite, -1 s'il regarde à gauche.",
    )
    parser.add_argument(
        "--no-plot",
        action="store_true",
        help="Ne pas générer l'image barbell_summary.png.",
    )
    args = parser.parse_args()

    output_dir = args.output_dir or Path("data/processed") / args.lift_id
    config = BarbellPipelineConfig(
        lift_id=args.lift_id,
        video_path=args.video,
        output_dir=output_dir,
        facing_sign=args.facing_sign,
    )
    result = run_barbell_pipeline(config)
    print_summary(result)

    if not args.no_plot:
        plot_path = output_dir / "barbell_summary.png"
        save_summary_plot(result, plot_path)
        print(f"\nGraphique sauvegardé : {plot_path}")
    print(f"Artefacts JSON sauvegardés dans : {output_dir}")


if __name__ == "__main__":
    main()
