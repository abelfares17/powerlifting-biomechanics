"""Point d'entrée mince du Jalon 3 : contre-factuel local & sensibilité sur un squat réel."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib.pyplot as plt

from powerlifting_biomechanics.biomechanics.dempster import SegmentMassDistribution
from powerlifting_biomechanics.biomechanics.planar_kinematics import PlanarSquatModel
from powerlifting_biomechanics.biomechanics.quasi_static import JointCapacities
from powerlifting_biomechanics.domain.geometry import Point2D
from powerlifting_biomechanics.domain.kinematics import FilteredFrameState
from powerlifting_biomechanics.domain.metadata import Anthropometry
from powerlifting_biomechanics.domain.phases import SquatPhaseSegmentation
from powerlifting_biomechanics.domain.types import AnatomicalLandmark
from powerlifting_biomechanics.optimization.local_counterfactual import (
    CounterfactualConfig,
    LocalCounterfactualOptimizer,
    SensitivityReport,
    TrajectoryComparison,
    reconstruct_segment_angles_from_states,
)


def _draw_chain(ax: plt.Axes, pos: dict[str, Point2D], color: str, label: str, ls: str = "-") -> None:
    pts = [pos["heel"], pos["toe"], pos["ankle"], pos["knee"], pos["hip"], pos["shoulder"]]
    ax.plot([pos["heel"].x, pos["toe"].x], [pos["heel"].y, pos["toe"].y], color=color, lw=2.5, ls=ls)
    ax.plot(
        [pos["ankle"].x, pos["knee"].x, pos["hip"].x, pos["shoulder"].x],
        [pos["ankle"].y, pos["knee"].y, pos["hip"].y, pos["shoulder"].y],
        color=color,
        lw=3.0,
        ls=ls,
        marker="o",
        markersize=5,
        label=label,
    )
    ax.scatter([pos["barbell"].x], [pos["barbell"].y], color=color, s=90, marker="s", zorder=6)
    _ = pts


def save_counterfactual_plot(
    nominal: TrajectoryComparison,
    sensitivity: SensitivityReport,
    model: PlanarSquatModel,
    output_path: Path,
) -> None:
    """Sauvegarde une figure 4 panneaux comparant observé vs contre-factuel + sensibilité."""
    obs = nominal.observed
    cf = nominal.counterfactual
    k_st = nominal.sticking_knot_index

    t = [s.timestamp_s for s in obs]
    fig, axes = plt.subplots(2, 2, figsize=(14, 9.5))

    # 1. Superposition des postures au sticking point (même hauteur de barre)
    ax1 = axes[0, 0]
    pos_obs = model.forward_kinematics(obs[k_st].segment_angles_deg)
    pos_cf = model.forward_kinematics(cf[k_st].segment_angles_deg)
    _draw_chain(ax1, pos_obs, "tab:blue", f"Observé (Tronc={obs[k_st].trunk_angle_deg:.1f}°)", ls="-")
    _draw_chain(ax1, pos_cf, "tab:orange", f"Contre-factuel (Tronc={cf[k_st].trunk_angle_deg:.1f}°)", ls="--")
    ax1.axhline(obs[k_st].bar_y_m, color="tab:gray", ls=":", lw=1, label="Hauteur barre identique")
    ax1.set_title(f"Posture au Sticking Point (t={obs[k_st].timestamp_s:.2f} s)")
    ax1.set_xlabel("X avant (m)")
    ax1.set_ylabel("Y haut (m)")
    ax1.axis("equal")
    ax1.legend(loc="best", fontsize=8)
    ax1.grid(True)

    # 2. Angles Tronc & Tibia pendant la remontée
    ax2 = axes[0, 1]
    ax2.plot(t, [s.trunk_angle_deg for s in obs], "tab:blue", lw=2, label="Tronc observé (°)")
    ax2.plot(t, [s.trunk_angle_deg for s in cf], "tab:blue", lw=2, ls="--", label="Tronc contre-factuel (°)")
    ax2.plot(t, [s.segment_angles_deg[0] for s in obs], "tab:green", lw=2, label="Tibia observé (°)")
    ax2.plot(t, [s.segment_angles_deg[0] for s in cf], "tab:green", lw=2, ls="--", label="Tibia contre-factuel (°)")
    ax2.axvline(obs[k_st].timestamp_s, color="tab:purple", ls=":", lw=1.5, label="Sticking point")
    ax2.set_title("Évolution des angles (Remontée) [SIMULATED]")
    ax2.set_xlabel("Temps (s)")
    ax2.set_ylabel("Angle vs horizontale (°)")
    ax2.legend(loc="best", fontsize=8)
    ax2.grid(True)

    # 3. Redistribution des moments quasi statiques (N·m)
    ax3 = axes[1, 0]
    ax3.plot(t, [s.hip_torque_nm for s in obs], "tab:red", lw=2, label="τ_hanche observé")
    ax3.plot(t, [s.hip_torque_nm for s in cf], "tab:red", lw=2, ls="--", label="τ_hanche contre-factuel")
    ax3.plot(t, [s.knee_torque_nm for s in obs], "tab:cyan", lw=2, label="τ_genou observé")
    ax3.plot(t, [s.knee_torque_nm for s in cf], "tab:cyan", lw=2, ls="--", label="τ_genou contre-factuel")
    ax3.axvline(obs[k_st].timestamp_s, color="tab:purple", ls=":", lw=1.5)
    ax3.set_title(
        f"Redistribution des moments (ratio cap. "
        f"{nominal.capacities.hip_max_nm / nominal.capacities.knee_max_nm:.2f})"
    )
    ax3.set_xlabel("Temps (s)")
    ax3.set_ylabel("Moment bilatéral (N·m)")
    ax3.legend(loc="best", fontsize=8)
    ax3.grid(True)

    # 4. Sensibilité au ratio de capacité hip/knee
    ax4 = axes[1, 1]
    ratios = [c.capacities.hip_max_nm / c.capacities.knee_max_nm for c in sensitivity.comparisons]
    d_trunk = [c.sticking_trunk_angle_delta_deg for c in sensitivity.comparisons]
    d_shank = [c.sticking_shank_angle_delta_deg for c in sensitivity.comparisons]
    red_pct = [c.bottleneck_reduction_pct for c in sensitivity.comparisons]

    ax4.plot(ratios, d_trunk, "o-", color="tab:blue", lw=2, label="Δ Tronc au sticking (°) [>0 = plus droit]")
    ax4.plot(ratios, d_shank, "s-", color="tab:green", lw=2, label="Δ Tibia au sticking (°) [<0 = genou + avancé]")
    ax4.axhline(0.0, color="k", ls=":", lw=1)
    ax4.set_xlabel("Ratio supposé de capacité τ_max_hanche / τ_max_genou")
    ax4.set_ylabel("Décalage angulaire (°)")
    ax4.set_title("Sensibilité aux hypothèses de capacité")
    ax4.grid(True)
    ax4_r = ax4.twinx()
    ax4_r.bar(ratios, red_pct, width=0.08, alpha=0.25, color="tab:purple", label="Gain bottleneck (%)")
    ax4_r.set_ylabel("Réduction bottleneck (%)", color="tab:purple")

    h1, l1 = ax4.get_legend_handles_labels()
    h2, l2 = ax4_r.get_legend_handles_labels()
    ax4.legend(h1 + h2, l1 + l2, loc="best", fontsize=8)

    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Exécute l'optimisation contrefactuelle locale (Jalon 3) depuis les sorties du Jalon 2B."
    )
    parser.add_argument("--lift-dir", type=Path, default=Path("data/processed/squat_130_rpe8"))
    parser.add_argument("--barbell-mass-kg", type=float, default=130.0)
    parser.add_argument("--athlete-mass-kg", type=float, default=70.0)
    parser.add_argument("--femur-m", type=float, default=0.47)
    parser.add_argument("--tibia-m", type=float, default=0.40)
    parser.add_argument("--torso-m", type=float, default=0.54)
    parser.add_argument("--foot-m", type=float, default=0.26)
    parser.add_argument("--bar-pos", type=float, default=0.85)
    parser.add_argument("--knee-max-nm", type=float, default=550.0)
    parser.add_argument("--nominal-ratio", type=float, default=1.30, help="Ratio nominal hip_max / knee_max.")
    parser.add_argument("--w-deviation", type=float, default=0.25)
    parser.add_argument("--max-dev-deg", type=float, default=15.0)
    args = parser.parse_args()

    lift_dir = Path(args.lift_dir)
    states_raw = json.loads((lift_dir / "squat_2d_states.json").read_text(encoding="utf-8"))
    phases_raw = json.loads((lift_dir / "phases.json").read_text(encoding="utf-8"))

    states = [FilteredFrameState.from_dict(item) for item in states_raw]
    segmentation = SquatPhaseSegmentation.from_dict(phases_raw)
    seg_angles = reconstruct_segment_angles_from_states(states)

    anthro = Anthropometry(
        femur_length_m=args.femur_m,
        tibia_length_m=args.tibia_m,
        torso_length_m=args.torso_m,
        foot_length_m=args.foot_m,
    )
    ankle_world = states[0].landmarks[AnatomicalLandmark.ANKLE]

    optimizer = LocalCounterfactualOptimizer(
        anthropometry=anthro,
        athlete_mass_kg=args.athlete_mass_kg,
        barbell_mass_kg=args.barbell_mass_kg,
        ankle_world=ankle_world,
        relative_bar_position=args.bar_pos,
        config=CounterfactualConfig(
            w_deviation=args.w_deviation,
            max_angle_deviation_deg=args.max_dev_deg,
        ),
    )

    ratios = (1.0, 1.15, args.nominal_ratio, 1.50, 1.80)
    profiles = [
        JointCapacities(knee_max_nm=args.knee_max_nm, hip_max_nm=args.knee_max_nm * r)
        for r in ratios
    ]
    sensitivity = optimizer.run_capacity_sensitivity(states, seg_angles, segmentation, profiles)
    nominal = sensitivity.comparisons[2]  # profil nominal (ratio = nominal_ratio)

    report_path = lift_dir / "counterfactual_report.json"
    report_path.write_text(
        json.dumps(
            {
                "nominal": nominal.to_dict(),
                "sensitivity": sensitivity.to_dict(),
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    plot_path = lift_dir / "counterfactual_comparison.png"
    save_counterfactual_plot(nominal, sensitivity, optimizer.model, plot_path)

    print(f"\n=== Contre-factuel local (Jalon 3) : {segmentation.lift_id} ===")
    print(f"Convergence nominale (ratio {args.nominal_ratio:.2f}) : {nominal.success} ({nominal.iterations} it.)")
    print(
        f"Bottleneck maximal : {nominal.observed_peak_bottleneck:.3f} -> "
        f"{nominal.counterfactual_peak_bottleneck:.3f} ({nominal.bottleneck_reduction_pct:+.1f} %)"
    )
    print(
        f"Au sticking point  : ΔTronc={nominal.sticking_trunk_angle_delta_deg:+.1f}°, "
        f"ΔTibia={nominal.sticking_shank_angle_delta_deg:+.1f}°, "
        f"Δτ_hanche={nominal.sticking_hip_torque_delta_nm:+.1f} N·m, "
        f"Δτ_genou={nominal.sticking_knee_torque_delta_nm:+.1f} N·m"
    )
    print(f"Écart max hauteur barre : {nominal.max_bar_height_error_m * 1000:.2f} mm")
    print(f"\nStabilité sur la grille de capacités ({ratios}) :")
    print(f"  {sensitivity.recommendation_stability}")
    for c in sensitivity.comparisons:
        r = c.capacities.hip_max_nm / c.capacities.knee_max_nm
        print(
            f"  - ratio={r:.2f} | gain={c.bottleneck_reduction_pct:+5.1f}% | "
            f"ΔTronc={c.sticking_trunk_angle_delta_deg:+5.1f}° | "
            f"ΔTibia={c.sticking_shank_angle_delta_deg:+5.1f}° | "
            f"Δτ_hip={c.sticking_hip_torque_delta_nm:+6.1f} N·m | "
            f"Δτ_knee={c.sticking_knee_torque_delta_nm:+6.1f} N·m"
        )
    print(f"\nRapport JSON : {report_path}")
    print(f"Graphique    : {plot_path}")


if __name__ == "__main__":
    main()
