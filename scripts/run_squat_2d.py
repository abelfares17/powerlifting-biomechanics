"""Point d'entrée mince pour exécuter le pipeline Jalon 2B (squelette 2D + mécanique)."""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt

from powerlifting_biomechanics.domain.metadata import Anthropometry
from powerlifting_biomechanics.domain.types import JointType, SquatPhase
from powerlifting_biomechanics.pipelines.squat_2d_pipeline import (
    Squat2DPipelineConfig,
    Squat2DPipelineResult,
    run_squat_2d_pipeline,
)


def save_biomechanics_plot(result: Squat2DPipelineResult, output_path: Path) -> None:
    """Sauvegarde une figure 4 panneaux alignée sur les phases du squat."""
    states = result.enriched_states
    seg = result.segmentation
    qs = result.biomechanics.quasi_static_series
    rmse_cm = [r * 100.0 for r in result.ik_diagnostics.frame_rmse_m]

    t = [s.timestamp_s for s in states]
    knee = [s.joints[JointType.KNEE].angle_deg for s in states]
    hip = [s.joints[JointType.HIP].angle_deg for s in states]
    trunk = [s.joints[JointType.TRUNK].angle_deg for s in states]
    knee_v = [s.joints[JointType.KNEE].angular_velocity_deg_s for s in states]
    hip_v = [s.joints[JointType.HIP].angular_velocity_deg_s for s in states]
    tau_k = [q.knee_torque_nm for q in qs]
    tau_h = [q.hip_torque_nm for q in qs]
    vy = [s.barbell.y.velocity for s in states]

    fig, axes = plt.subplots(2, 2, figsize=(14, 9), sharex=True)
    event_colors = {
        SquatPhase.DESCENT_START: ("tab:orange", "Descent"),
        SquatPhase.BOTTOM_INFLECTION: ("tab:red", "Bottom"),
        SquatPhase.STICKING_REGION: ("tab:purple", "Sticking"),
        SquatPhase.LOCKOUT: ("tab:green", "Lockout"),
    }
    sticking_it = seg.get_interval(SquatPhase.STICKING_REGION)

    for ax in axes.flat:
        for ev in seg.events:
            if ev.phase in event_colors:
                c, lbl = event_colors[ev.phase]
                ax.axvline(ev.timestamp_s, color=c, linestyle="--", alpha=0.75, label=lbl)
        if sticking_it is not None:
            ax.axvspan(sticking_it.start_timestamp_s, sticking_it.end_timestamp_s, color="tab:purple", alpha=0.14)
        ax.grid(True)

    # 1. Angles articulaires
    axes[0, 0].plot(t, knee, label="Genou (inclus)", linewidth=2)
    axes[0, 0].plot(t, hip, label="Hanche (cuisse-tronc)", linewidth=2)
    axes[0, 0].plot(t, trunk, label="Tronc (vs horiz.)", linewidth=2)
    axes[0, 0].set_title(f"Angles reconstruits (°) — {seg.lift_id}")
    axes[0, 0].set_ylabel("Angle (°)")
    axes[0, 0].legend(loc="best", fontsize=8)

    # 2. Vitesses angulaires (détection visuelle du hip shoot)
    axes[0, 1].plot(t, knee_v, label="dθ_genou / dt", linewidth=2)
    axes[0, 1].plot(t, hip_v, label="dθ_hanche / dt", linewidth=2)
    axes[0, 1].axhline(0.0, color="k", linestyle=":", linewidth=1)
    axes[0, 1].set_title("Vitesses angulaires (°/s) — Coordination genou / hanche")
    axes[0, 1].set_ylabel("Vitesse (°/s)")
    axes[0, 1].legend(loc="best", fontsize=8)

    # 3. Moments quasi statiques (INFERRED)
    axes[1, 0].plot(t, tau_k, label="τ_genou (bilatéral)", linewidth=2)
    axes[1, 0].plot(t, tau_h, label="τ_hanche (bilatéral)", linewidth=2)
    axes[1, 0].set_title("Demandes quasi statiques estimées (N·m) [INFERRED]")
    axes[1, 0].set_xlabel("Temps (s)")
    axes[1, 0].set_ylabel("Moment (N·m)")
    axes[1, 0].legend(loc="best", fontsize=8)

    # 4. Vitesse barre + résidu IK
    ax4 = axes[1, 1]
    ax4.plot(t, vy, color="tab:blue", label="Vy barre (m/s)", linewidth=2)
    ax4.axhline(0.0, color="k", linestyle=":", linewidth=1)
    ax4.set_ylabel("Vy barre (m/s)", color="tab:blue")
    ax4.set_xlabel("Temps (s)")
    ax4.set_title("Vitesse barre & Résidu de reconstruction IK")
    ax4_r = ax4.twinx()
    ax4_r.plot(t, rmse_cm, color="tab:gray", linestyle="-.", alpha=0.8, label="Résidu IK (cm)")
    ax4_r.set_ylabel("Résidu IK (cm)", color="tab:gray")

    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def print_summary(result: Squat2DPipelineResult) -> None:
    """Affiche un résumé synthétique du Jalon 2B."""
    km = result.biomechanics.kinematic_metrics
    bm = result.biomechanics
    print(f"\n=== Résumé Jalon 2B : {result.segmentation.lift_id} ===")
    print(
        f"Calibration athlète : {result.athlete_calibration.scale_m_per_px * 1000:.2f} mm/px "
        f"(écart tibia/fémur : {result.athlete_calibration.scale_discrepancy_ratio * 100:.1f} %)"
    )
    print(
        f"Qualité IK : résidu moyen={result.ik_diagnostics.mean_rmse_m * 100:.2f} cm, "
        f"max={result.ik_diagnostics.max_rmse_m * 100:.2f} cm "
        f"({result.ik_diagnostics.flagged_frame_count} frames hors seuil)"
    )
    print("\nCinématique & coordination :")
    for m in (
        km.min_knee_angle_deg,
        km.min_hip_angle_deg,
        km.max_trunk_inclination_deg,
        km.depth_margin_mm,
        bm.knee_hip_extension_lead_s,
        bm.trunk_pitch_drop_out_of_hole_deg,
    ):
        if m is not None:
            print(f"  - {m.name:<34s} : {m.value:+.2f} ± {m.uncertainty:.2f} {m.unit} [{m.proof_status.value}]")

    print("\nMoments bilatéraux quasi statiques [INFERRED] :")
    for m in (
        bm.bottom_knee_torque_nm,
        bm.bottom_hip_torque_nm,
        bm.sticking_knee_torque_nm,
        bm.sticking_hip_torque_nm,
        bm.peak_knee_torque_nm,
        bm.peak_hip_torque_nm,
    ):
        if m is not None:
            print(f"  - {m.name:<34s} : {m.value:6.1f} {m.unit}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Exécute le pipeline Jalon 2B (reconstruction squelette 2D sans épaule)."
    )
    parser.add_argument("--video", type=Path, default=Path("data/interim/squat_130_rpe8.mp4"))
    parser.add_argument("--lift-id", type=str, default="squat_130_rpe8")
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--barbell-mass-kg", type=float, default=130.0)
    parser.add_argument("--athlete-mass-kg", type=float, default=70.0)
    parser.add_argument("--femur-m", type=float, default=0.47)
    parser.add_argument("--tibia-m", type=float, default=0.40)
    parser.add_argument("--torso-m", type=float, default=0.54)
    parser.add_argument("--foot-m", type=float, default=0.26)
    parser.add_argument("--bar-pos", type=float, default=0.85, help="Position relative de barre sur le tronc (0.85 low-bar, 0.95 high-bar).")
    parser.add_argument("--facing-sign", type=int, choices=(-1, 1), default=-1)
    parser.add_argument("--no-video", action="store_true", help="Ne pas générer skeleton_overlay.mp4.")
    args = parser.parse_args()

    output_dir = args.output_dir or Path("data/processed") / args.lift_id
    config = Squat2DPipelineConfig(
        lift_id=args.lift_id,
        video_path=args.video,
        output_dir=output_dir,
        anthropometry=Anthropometry(
            femur_length_m=args.femur_m,
            tibia_length_m=args.tibia_m,
            torso_length_m=args.torso_m,
            foot_length_m=args.foot_m,
        ),
        athlete_mass_kg=args.athlete_mass_kg,
        barbell_mass_kg=args.barbell_mass_kg,
        facing_sign=args.facing_sign,
        relative_bar_position=args.bar_pos,
        reuse_barbell_dir=output_dir,
        render_overlay_video=not args.no_video,
    )
    result = run_squat_2d_pipeline(config)
    print_summary(result)

    plot_path = output_dir / "squat_2d_curves.png"
    save_biomechanics_plot(result, plot_path)
    print(f"\nCourbes sauvegardées : {plot_path}")
    if result.overlay_video_path is not None:
        print(f"Vidéo overlay sauvegardée : {result.overlay_video_path}")


if __name__ == "__main__":
    main()
