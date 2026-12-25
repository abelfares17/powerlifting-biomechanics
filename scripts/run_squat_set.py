"""Point d'entrée mince du Jalon 4 : série multi-reps + YOLO-Pose auto + stance large beta."""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt

from powerlifting_biomechanics.domain.metadata import Anthropometry
from powerlifting_biomechanics.pipelines.set_analysis_pipeline import (
    SquatSetPipelineConfig,
    SquatSetPipelineResult,
    run_squat_set_pipeline,
)


def save_set_progression_plot(result: SquatSetPipelineResult, output_path: Path) -> None:
    """Sauvegarde une figure 2x2 lisible montrant l'évolution intra-série Rep 1 -> Rep N."""
    import numpy as np

    reps = result.reps
    rep_nums = [r.rep_number for r in reps]
    mcvs = [r.window.barbell_metrics.mean_concentric_velocity_mps.value for r in reps]
    v_mins = [
        r.window.barbell_metrics.sticking_min_velocity_mps.value
        if r.window.barbell_metrics.sticking_min_velocity_mps is not None
        else float("nan")
        for r in reps
    ]
    trunk_drops = [
        r.biomechanics.trunk_pitch_drop_out_of_hole_deg.value
        if r.biomechanics.trunk_pitch_drop_out_of_hole_deg is not None
        else 0.0
        for r in reps
    ]
    tau_k_bot = np.array([r.biomechanics.bottom_knee_torque_nm.value for r in reps], dtype=float)
    tau_h_pk = np.array([r.biomechanics.peak_hip_torque_nm.value for r in reps], dtype=float)
    depths = [r.biomechanics.kinematic_metrics.depth_margin_mm.value for r in reps]

    # Incertitude de bras de levier (±2.5 cm horizontal sur la barre) + CoP médian
    bar_mass = result.barbell_mass_kg if result.barbell_mass_kg > 0.0 else 100.0
    torque_unc_nm = bar_mass * 9.81 * 0.025
    all_cops = [
        q.cop_x_from_heel_m * 100.0
        for r in reps
        for q in r.biomechanics.quasi_static_series
    ]
    med_cop_cm = float(np.median(all_cops)) if all_cops else 0.0

    fig, axes = plt.subplots(2, 2, figsize=(13, 8.2))
    ax_vel, ax_trq = axes[0, 0], axes[0, 1]
    ax_trk, ax_dep = axes[1, 0], axes[1, 1]

    # 1. Fatigue vitesse
    ax_vel.plot(rep_nums, mcvs, "o-", color="tab:blue", lw=2, label="MCV moyenne (m/s)")
    ax_vel.plot(rep_nums, v_mins, "s--", color="tab:orange", lw=2, label="V_min sticking (m/s)")
    ax_vel.set_title(
        f"1. Fatigue vitesse — {result.barbell_set_summary.set_id} "
        f"(VL = {result.barbell_set_summary.velocity_loss_pct:.1f} %)"
    )
    ax_vel.set_xlabel("Répétition")
    ax_vel.set_ylabel("Vitesse verticale barre (m/s)")
    ax_vel.set_xticks(rep_nums)
    ax_vel.legend(loc="best", fontsize=8.5)
    ax_vel.grid(True, alpha=0.4)

    # 2. Moments quasi statiques + bande d'incertitude ±2.5 cm
    ax_trq.plot(rep_nums, tau_h_pk, "o-", color="tab:red", lw=2, label="Pic τ_hanche (N·m)")
    ax_trq.fill_between(
        rep_nums,
        tau_h_pk - torque_unc_nm,
        tau_h_pk + torque_unc_nm,
        color="tab:red",
        alpha=0.14,
        label=f"Sensibilité ±2.5 cm (±{torque_unc_nm:.0f} N·m)",
    )
    ax_trq.plot(rep_nums, tau_k_bot, "s-", color="tab:blue", lw=2, label="Bottom τ_genou (N·m)")
    ax_trq.fill_between(
        rep_nums,
        tau_k_bot - torque_unc_nm,
        tau_k_bot + torque_unc_nm,
        color="tab:blue",
        alpha=0.14,
    )
    ax_trq.set_title(
        f"2. Moments [INFERRED] (β={result.ik_diagnostics.knee_out_angle_deg:.1f}°, "
        f"CoP méd.={med_cop_cm:.1f} cm / 26 cm)"
    )
    ax_trq.set_xlabel("Répétition")
    ax_trq.set_ylabel("Moment bilatéral (N·m)")
    ax_trq.set_xticks(rep_nums)
    ax_trq.legend(loc="best", fontsize=8.5)
    ax_trq.grid(True, alpha=0.4)

    # 3. Dérive du tronc en sortie du trou (axe dédié)
    bar_colors = ["tab:green" if d >= 0.0 else "tab:orange" for d in trunk_drops]
    bars = ax_trk.bar(rep_nums, trunk_drops, color=bar_colors, alpha=0.8, width=0.55)
    ax_trk.axhline(0.0, color="k", ls="--", lw=1.2, label="0° = angle tronc maintenu")
    for bar, val in zip(bars, trunk_drops):
        va = "bottom" if val >= 0 else "top"
        offset = 0.4 if val >= 0 else -0.4
        ax_trk.text(
            bar.get_x() + bar.get_width() / 2.0,
            val + offset,
            f"{val:+.1f}°",
            ha="center",
            va=va,
            fontsize=8.5,
            fontweight="bold",
        )
    ax_trk.set_title("3. Dérive buste en sortie du trou (< 0° : pique du nez)")
    ax_trk.set_xlabel("Répétition")
    ax_trk.set_ylabel("Δ Angle tronc (sticking − bottom, °)")
    ax_trk.set_xticks(rep_nums)
    y_lim_trk = max(8.0, max((abs(v) for v in trunk_drops), default=5.0) + 3.0)
    ax_trk.set_ylim(-y_lim_trk, y_lim_trk)
    ax_trk.legend(loc="best", fontsize=8.5)
    ax_trk.grid(True, alpha=0.4)

    # 4. Proxy profondeur (axe dédié avec seuil 0 mm = parallèle)
    ax_dep.axhspan(0.0, max(100.0, max(depths, default=50.0) + 30.0), color="tab:green", alpha=0.08)
    ax_dep.axhspan(min(-100.0, min(depths, default=-50.0) - 30.0), 0.0, color="tab:red", alpha=0.07)
    ax_dep.axhline(0.0, color="tab:red", ls="--", lw=1.3, label="0 mm = parallèle (hanche = genou)")
    ax_dep.plot(rep_nums, depths, "d-", color="tab:green", lw=2, markersize=7, label="Proxy profondeur (y_genou − y_hanche)")
    for rn, val in zip(rep_nums, depths):
        ax_dep.annotate(
            f"{val:+.0f} mm",
            (rn, val),
            textcoords="offset points",
            xytext=(0, 8),
            ha="center",
            fontsize=8.5,
            fontweight="bold",
        )
    ax_dep.set_title("4. Profondeur proxy au bottom (> 0 mm : sous parallèle)")
    ax_dep.set_xlabel("Répétition")
    ax_dep.set_ylabel("Marge de profondeur proxy (mm)")
    ax_dep.set_xticks(rep_nums)
    d_min = min(-40.0, min(depths, default=0.0) - 25.0)
    d_max = max(60.0, max(depths, default=0.0) + 25.0)
    ax_dep.set_ylim(d_min, d_max)
    ax_dep.legend(loc="best", fontsize=8.5)
    ax_dep.grid(True, alpha=0.4)

    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyse d'une série complète de squat (Jalon 4).")
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--set-id", type=str, required=True)
    parser.add_argument("--barbell-mass-kg", type=float, required=True)
    parser.add_argument("--athlete-mass-kg", type=float, default=70.0)
    parser.add_argument("--date", type=str, default="", help="Date de séance (YYYY-MM-DD).")
    parser.add_argument("--week", type=int, default=None, help="Numéro de semaine du bloc.")
    parser.add_argument("--pose-backend", choices=("yolo", "csrt"), default="yolo")
    parser.add_argument("--facing-sign", type=int, choices=(-1, 1), default=-1)
    parser.add_argument("--femur-m", type=float, default=0.47)
    parser.add_argument("--tibia-m", type=float, default=0.40)
    parser.add_argument("--torso-m", type=float, default=0.54)
    parser.add_argument("--foot-m", type=float, default=0.26)
    parser.add_argument("--bar-pos", type=float, default=0.85)
    parser.add_argument("--no-estimate-beta", action="store_true")
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--reuse-barbell-dir", type=Path, default=None)
    parser.add_argument("--no-video", action="store_true")
    args = parser.parse_args()

    out_dir = args.output_dir or Path("data/processed") / args.set_id
    config = SquatSetPipelineConfig(
        set_id=args.set_id,
        video_path=args.video,
        output_dir=out_dir,
        anthropometry=Anthropometry(
            femur_length_m=args.femur_m,
            tibia_length_m=args.tibia_m,
            torso_length_m=args.torso_m,
            foot_length_m=args.foot_m,
        ),
        athlete_mass_kg=args.athlete_mass_kg,
        barbell_mass_kg=args.barbell_mass_kg,
        session_date=args.date,
        block_week=args.week,
        facing_sign=args.facing_sign,
        relative_bar_position=args.bar_pos,
        pose_backend=args.pose_backend,
        estimate_knee_out_angle=not args.no_estimate_beta,
        reuse_barbell_dir=args.reuse_barbell_dir,
        render_overlay_video=not args.no_video,
    )
    res = run_squat_set_pipeline(config)

    print(f"\n=== Série Jalon 4 : {res.barbell_set_summary.set_id} ({res.pose_backend.upper()}) ===")
    print(
        f"Reps détectées : {res.barbell_set_summary.rep_count} | "
        f"Perte de vitesse : {res.barbell_set_summary.velocity_loss_pct:.1f} % | "
        f"Stance β estimé : {res.ik_diagnostics.knee_out_angle_deg:.1f}° | "
        f"IK RMSE moy : {res.ik_diagnostics.mean_rmse_m * 100:.2f} cm "
        f"(écart tibia/fémur : {res.athlete_calibration.scale_discrepancy_ratio * 100:.1f} %)"
    )
    for r in res.reps:
        d = r.to_summary_dict()
        st = f"{d['sticking_v_min_mps']:.2f} m/s" if d["sticking_v_min_mps"] is not None else "aucun"
        print(
            f"  Rep {d['rep_number']} | MCV={d['mcv_mps']:.2f} m/s | ROM={d['rom_m']:.3f} m | "
            f"Sticking={st} | ΔTronc={d['trunk_pitch_drop_deg']:+.1f}° | "
            f"τ_genou_bot={d['bottom_knee_torque_nm']:.0f} / τ_hanche_pic={d['peak_hip_torque_nm']:.0f} N·m | "
            f"IK={d['mean_ik_rmse_cm']:.1f} cm"
        )

    if len(res.reps) >= 1:
        plot_path = out_dir / f"set_progression_{res.pose_backend}.png"
        save_set_progression_plot(res, plot_path)
        print(f"\nGraphique progression : {plot_path}")
    if res.overlay_video_path is not None:
        print(f"Vidéo overlay : {res.overlay_video_path}")


if __name__ == "__main__":
    main()
