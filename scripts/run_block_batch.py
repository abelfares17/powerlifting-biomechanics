"""Traitement en lot des 6 séries du bloc d'entraînement + synthèse comparative."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parent))

from powerlifting_biomechanics.barbell.tracker import (
    InitialBarbellSelection,
    select_initial_barbell_interactive,
)
from powerlifting_biomechanics.domain.geometry import BoundingBox2D
from powerlifting_biomechanics.domain.metadata import Anthropometry
from powerlifting_biomechanics.pipelines.set_analysis_pipeline import (
    SquatSetPipelineConfig,
    aggregate_block_sessions,
    run_squat_set_pipeline,
)
from powerlifting_biomechanics.video.reader import VideoReader
from run_squat_set import save_set_progression_plot


BLOCK_SETS: tuple[dict[str, Any], ...] = (
    {
        "set_id": "squat_112p5x3",
        "video": Path("data/interim/squat_112p5x3.mp4"),
        "mass_kg": 112.5,
        "date": "2026-11-28",
        "week": 1,
        "facing_sign": 1,   # regard vers la droite sur cette vidéo !
    },
    {
        "set_id": "squat_115x3",
        "video": Path("data/interim/squat_115x3.mp4"),
        "mass_kg": 115.0,
        "date": "2026-12-05",
        "week": 2,
        "facing_sign": -1,
    },
    {
        "set_id": "squat_110x6",
        "video": Path("data/interim/squat_110x6.mp4"),
        "mass_kg": 110.0,
        "date": "2026-12-08",
        "week": 3,
        "facing_sign": -1,
    },
    {
        "set_id": "squat_120x3",
        "video": Path("data/interim/squat_120x3.mp4"),
        "mass_kg": 120.0,
        "date": "2026-12-12",
        "week": 4,
        "facing_sign": -1,
    },
    {
        "set_id": "squat_110x3",
        "video": Path("data/interim/squat_110x3.mp4"),
        "mass_kg": 110.0,
        "date": "2026-12-12",
        "week": 4,
        "facing_sign": -1,
    },
    {
        "set_id": "squat_107p5x2",
        "video": Path("data/interim/squat_107p5x2.mp4"),
        "mass_kg": 107.5,
        "date": "2026-12-20",
        "week": 5,  # nouveau bloc S1
        "facing_sign": -1,
    },
)


def _save_barbell_selection(path: Path, sel: InitialBarbellSelection) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "sleeve_bbox_px": sel.sleeve_bbox_px.to_dict(),
                "plate_diameter_px": sel.plate_diameter_px,
                "frame_index": sel.frame_index,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def _load_barbell_selection(path: Path) -> InitialBarbellSelection:
    d = json.loads(path.read_text(encoding="utf-8"))
    return InitialBarbellSelection(
        sleeve_bbox_px=BoundingBox2D.from_dict(d["sleeve_bbox_px"]),
        plate_diameter_px=float(d["plate_diameter_px"]),
        frame_index=int(d.get("frame_index", 0)),
    )


def save_block_dashboard(block_report: dict[str, Any], output_path: Path) -> None:
    """Génère le graphique 2x2 de synthèse du bloc (durée invariante, fatigue, stance, ratio H/K)."""
    timeline = block_report["timeline"]
    if not timeline:
        return

    labels = [f"{t['session_date'][5:]}\n{t['barbell_mass_kg']:g}x{t['rep_count']}" for t in timeline]
    x = list(range(len(timeline)))
    tc1 = [t.get("t_conc_rep1_s", 0.0) for t in timeline]
    tc_last = [t.get("t_conc_last_s", 0.0) for t in timeline]
    vloss = [t["velocity_loss_pct"] for t in timeline]
    betas = [t["knee_out_angle_deg"] for t in timeline]
    ik_cm = [t.get("ik_mean_rmse_cm", 0.0) for t in timeline]
    hk_ratios = [t.get("median_hip_to_knee_ratio", 0.0) for t in timeline]
    cops = [t.get("median_cop_from_heel_cm", 0.0) for t in timeline]

    fig, axes = plt.subplots(2, 2, figsize=(13.5, 8.2))
    ax0, ax1, ax2, ax3 = axes[0, 0], axes[0, 1], axes[1, 0], axes[1, 1]

    # 1. Durée concentrique (invariante à la distance caméra !)
    ax0.plot(x, tc1, "o-", color="tab:blue", lw=2, label="t_conc Rep 1 (plus bas = plus rapide)")
    ax0.plot(x, tc_last, "s--", color="tab:orange", lw=2, label="t_conc Dernière rep")
    ax0.set_xticks(x)
    ax0.set_xticklabels(labels, fontsize=8.5)
    ax0.set_ylabel("Durée concentrique (s)")
    ax0.set_title("1. Explosivité sur le bloc (invariante à la distance caméra)")
    ax0.legend(loc="best", fontsize=8.5)
    ax0.grid(True, alpha=0.4)

    # 2. Perte de vitesse intra-série
    ax1.bar(x, vloss, color="tab:purple", alpha=0.8, width=0.55)
    ax1.axhline(0.0, color="k", ls=":", lw=1)
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=8.5)
    ax1.set_ylabel("Perte de vitesse Rep 1 -> Rep N (%)")
    ax1.set_title("2. Fatigue intra-série (VL %)")
    ax1.grid(True, alpha=0.4)

    # 3. Qualité géométrique : stance β & résidu IK
    bars_b = ax2.bar(x, betas, color="tab:green", alpha=0.7, width=0.5, label="Stance β (°)")
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, fontsize=8.5)
    ax2.set_ylabel("Angle stance β (°)", color="tab:green")
    ax2.set_title("3. Ouverture stance β & qualité IK")
    ax2.grid(True, alpha=0.4)
    ax2_r = ax2.twinx()
    line_ik = ax2_r.plot(x, ik_cm, "o-", color="tab:blue", lw=2, label="Résidu IK moy. (cm)")
    ax2_r.set_ylabel("Résidu IK (cm)", color="tab:blue")
    ax2_r.set_ylim(0, max(8.0, max(ik_cm, default=5.0) + 1.5))
    ax2.legend([bars_b, line_ik[0]], ["Stance β (°)", "Résidu IK (cm)"], loc="upper left", fontsize=8.5)

    # 4. Ratio hanche/genou & contrôle CoP au sol
    bars_r = ax3.bar(x, hk_ratios, color="tab:red", alpha=0.75, width=0.5, label="Ratio méd. Pic τ_H / τ_K")
    ax3.set_xticks(x)
    ax3.set_xticklabels(labels, fontsize=8.5)
    ax3.set_ylabel("Ratio τ_hanche / τ_genou", color="tab:red")
    ax3.set_title("4. Répartition hanche/genou [INFERRED] & CoP sol")
    ax3.grid(True, alpha=0.4)
    ax3_r = ax3.twinx()
    line_cop = ax3_r.plot(x, cops, "d--", color="tab:brown", lw=2, label="CoP médian depuis talon (cm)")
    ax3_r.axhspan(9.0, 17.0, color="tab:brown", alpha=0.08)
    ax3_r.set_ylabel("CoP depuis talon (cm / 26 cm)", color="tab:brown")
    ax3_r.set_ylim(0, 26.0)
    ax3.legend([bars_r, line_cop[0]], ["Ratio τ_H / τ_K", "CoP médian (cm)"], loc="upper left", fontsize=8.5)

    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def main() -> None:
    anthro = Anthropometry(
        femur_length_m=0.47,
        tibia_length_m=0.40,
        torso_length_m=0.54,
        foot_length_m=0.26,
    )
    athlete_mass_kg = 70.0

    # Phase 1 : collecter toutes les sélections barre manquantes en une fois (~1 min pour les 6 vidéos)
    selections: dict[str, InitialBarbellSelection] = {}
    for idx, spec in enumerate(BLOCK_SETS, start=1):
        set_id = str(spec["set_id"])
        out_dir = Path("data/processed") / set_id
        sel_path = out_dir / "barbell_selection.json"
        if sel_path.exists():
            print(f"[{idx}/6] Sélection barre déjà enregistrée pour {set_id}")
            selections[set_id] = _load_barbell_selection(sel_path)
        else:
            print(f"\n[{idx}/6] Calibrage disque + manchon pour {set_id} ({spec['date']}, {spec['mass_kg']} kg)...")
            reader = VideoReader(spec["video"])
            f0 = reader.read_frame(0)
            sel = select_initial_barbell_interactive(f0.image_bgr, frame_index=0)
            _save_barbell_selection(sel_path, sel)
            selections[set_id] = sel

    # Phase 2 : exécution entièrement automatique (CSRT + YOLO11s-pose + multi-reps + beta)
    summary_paths: list[Path] = []
    failed_sets: list[dict[str, str]] = []
    for idx, spec in enumerate(BLOCK_SETS, start=1):
        set_id = str(spec["set_id"])
        out_dir = Path("data/processed") / set_id
        print(f"\n=== [{idx}/6] Traitement automatique : {set_id} ({spec['date']}, {spec['mass_kg']} kg) ===")
        cfg = SquatSetPipelineConfig(
            set_id=set_id,
            video_path=spec["video"],
            output_dir=out_dir,
            anthropometry=anthro,
            athlete_mass_kg=athlete_mass_kg,
            barbell_mass_kg=float(spec["mass_kg"]),
            session_date=str(spec["date"]),
            block_week=int(spec["week"]),
            facing_sign=int(spec["facing_sign"]),
            pose_backend="yolo",
            estimate_knee_out_angle=True,
            reuse_barbell_dir=out_dir,
            reuse_pose_dir=out_dir,
            render_overlay_video=True,
        )
        try:
            res = run_squat_set_pipeline(cfg, barbell_selection=selections[set_id])
            save_set_progression_plot(res, out_dir / "set_progression_yolo.png")
            summary_paths.append(out_dir / "set_summary.json")
            print(
                f"  OK -> {res.barbell_set_summary.rep_count} reps | "
                f"VL={res.barbell_set_summary.velocity_loss_pct:.1f}% | "
                f"β={res.ik_diagnostics.knee_out_angle_deg:.1f}° | "
                f"IK={res.ik_diagnostics.mean_rmse_m * 100:.1f} cm"
            )
        except Exception as exc:
            err_msg = f"{type(exc).__name__}: {exc}"
            failed_sets.append({"set_id": set_id, "error": err_msg})
            print(f"  ERREUR sur {set_id} (ignorée pour poursuivre le lot) -> {err_msg}")

    # Phase 3 : agrégation multi-séances du bloc
    block_dir = Path("data/processed/block_analysis")
    block_dir.mkdir(parents=True, exist_ok=True)
    block_report = aggregate_block_sessions(summary_paths)
    block_report["errors"] = failed_sets
    report_path = block_dir / "block_report.json"
    report_path.write_text(json.dumps(block_report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    save_block_dashboard(block_report, block_dir / "block_summary.png")

    print("\n=== Synthèse du bloc terminée ===")
    print(f"Séries réussies : {len(summary_paths)}/{len(BLOCK_SETS)}")
    if failed_sets:
        print(f"Séries en échec : {[f['set_id'] for f in failed_sets]}")
    print(f"Rapport JSON    : {report_path}")
    print(f"Dashboard       : {block_dir / 'block_summary.png'}")


if __name__ == "__main__":
    main()
