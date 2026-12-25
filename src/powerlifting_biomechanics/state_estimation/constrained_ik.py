"""Reconstruction cinématique contrainte (IK 2D) sans observation directe de l'épaule."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Sequence

import numpy as np
from scipy.optimize import least_squares, minimize_scalar
from scipy.signal import butter, filtfilt

from powerlifting_biomechanics.biomechanics.dempster import SegmentMassDistribution
from powerlifting_biomechanics.biomechanics.planar_kinematics import PlanarSquatModel
from powerlifting_biomechanics.biomechanics.quasi_static import QuasiStaticAnalyzer
from powerlifting_biomechanics.calibration.athlete_plane import AthletePlaneCalibration
from powerlifting_biomechanics.domain.geometry import Point2D, Vector2D
from powerlifting_biomechanics.domain.kinematics import (
    FilteredFrameState,
    JointAngleState,
)
from powerlifting_biomechanics.domain.metadata import Anthropometry
from powerlifting_biomechanics.domain.types import (
    AnatomicalLandmark,
    JointType,
    ProofStatus,
)
from powerlifting_biomechanics.pose.lower_body import LowerBodyFrameObservation
from powerlifting_biomechanics.state_estimation.barbell_kinematics import (
    summarize_sampling_rate,
)


@dataclass(frozen=True)
class ConstrainedIKConfig:
    """Poids, bornes et seuils de la cinématique inverse contrainte.

    Attributes:
        weight_knee: Poids de l'observation ``knee`` dans les moindres carrés.
        weight_hip: Poids de l'observation ``hip`` (automatiquement annulé si
            ``hip_confidence == 0`` lors d'une occlusion par le disque).
        weight_barbell: Poids de l'ancre ``barbell`` (oriente le tronc sans
            avoir besoin d'observer l'épaule).
        weight_smoothness: Régularisation temporelle douce entre ``q[k]`` et
            ``q[k-1]`` (en mètres équivalents pour 10° de saut).
        angle_cutoff_hz: Fréquence de coupure du filtre Butterworth sur les
            angles segmentaires reconstruits (Hz).
        angle_filter_order: Ordre du filtre Butterworth (phase nulle ``filtfilt``).
        max_acceptable_residual_m: Résidu moyen (m) au-delà duquel la frame
            reçoit un drapeau dans ``constraint_violations``.
    """

    weight_knee: float = 1.0
    weight_hip: float = 1.0
    weight_hip_with_shoulder: float = 0.6
    weight_barbell: float = 2.0
    weight_shoulder: float = 1.5
    barbell_weight_with_shoulder: float = 0.0
    bar_posterior_offset_m: float = 0.0
    weight_cop: float = 0.0
    cop_min_foot_ratio: float = 0.25
    cop_max_foot_ratio: float = 0.75
    weight_smoothness: float = 1e-4
    angle_cutoff_hz: float = 4.0
    angle_filter_order: int = 4
    max_acceptable_residual_m: float = 0.06
    knee_out_angle_deg: float = 0.0
    estimate_knee_out_angle: bool = False
    max_knee_out_angle_deg: float = 42.0
    shank_bounds_deg: tuple[float, float] = (35.0, 115.0)
    thigh_bounds_deg: tuple[float, float] = (75.0, 202.0)
    torso_bounds_deg: tuple[float, float] = (15.0, 96.0)


@dataclass(frozen=True)
class IKDiagnostics:
    """Diagnostics de qualité de la reconstruction cinématique sur toute la rep."""

    segment_angles_deg: tuple[tuple[float, float, float], ...]
    frame_rmse_m: tuple[float, ...]
    mean_rmse_m: float
    max_rmse_m: float
    flagged_frame_count: int
    knee_out_angle_deg: float = 0.0


class ConstrainedSquatIK:
    """Ajuste ``(phi_shank, phi_thigh, phi_torso)`` sur ``PlanarSquatModel``."""

    def __init__(
        self,
        anthropometry: Anthropometry,
        athlete_mass_kg: float,
        ankle_world: Point2D,
        relative_bar_position: float = 0.85,
        config: ConstrainedIKConfig | None = None,
    ) -> None:
        self.anthropometry = anthropometry
        self.athlete_mass_kg = athlete_mass_kg
        self.relative_bar_position = relative_bar_position
        self.config = config or ConstrainedIKConfig()

        # On cale heel_position de PlanarSquatModel pour que son point ankle
        # (heel.x + 0.2 * L_foot, heel.y + 0.08) coïncide exactement avec ankle_world.
        aligned_heel = Point2D(
            x=ankle_world.x - 0.2 * anthropometry.foot_length_m,
            y=ankle_world.y - 0.08,
        )
        self.masses = SegmentMassDistribution(athlete_mass_kg, anthropometry)
        self.model = PlanarSquatModel(
            anthropometry=anthropometry,
            segment_mass_distribution=self.masses,
            heel_position=aligned_heel,
            relative_bar_position=relative_bar_position,
        )
        self._qs_analyzer = QuasiStaticAnalyzer()

    def _bounds(self) -> tuple[list[float], list[float]]:
        cfg = self.config
        lower = [cfg.shank_bounds_deg[0], cfg.thigh_bounds_deg[0], cfg.torso_bounds_deg[0]]
        upper = [cfg.shank_bounds_deg[1], cfg.thigh_bounds_deg[1], cfg.torso_bounds_deg[1]]
        return lower, upper

    def forward_kinematics_projected(
        self,
        angles_deg: tuple[float, float, float],
        knee_out_angle_deg: float = 0.0,
    ) -> dict[str, Point2D]:
        """Cinématique directe projetée dans le plan sagittal avec ouverture 3D ``beta``.

        Lorsque les pieds/genoux sont ouverts d'un angle ``beta`` hors du plan
        sagittal (stance large), la composante verticale ``L * sin(phi)`` est
        inchangée tandis que la composante horizontale projetée est multipliée
        par ``cos(beta)`` :
            Δx = L * cos(phi) * cos(beta),   Δy = L * sin(phi)

        Pour ``knee_out_angle_deg == 0.0``, le résultat est strictement
        identique à ``PlanarSquatModel.forward_kinematics(angles_deg)``.
        """
        if abs(knee_out_angle_deg) < 1e-9 and abs(self.config.bar_posterior_offset_m) < 1e-9:
            return self.model.forward_kinematics(angles_deg)

        cos_beta = math.cos(math.radians(knee_out_angle_deg))
        base = self.model.forward_kinematics(angles_deg)
        p_heel = base["heel"]
        p_toe = base["toe"]
        p_ankle = base["ankle"]

        r_s = math.radians(angles_deg[0])
        r_f = math.radians(angles_deg[1])
        r_t = math.radians(angles_deg[2])

        p_knee = Point2D(
            x=p_ankle.x + self.model.shank.length_m * math.cos(r_s) * cos_beta,
            y=p_ankle.y + self.model.shank.length_m * math.sin(r_s),
        )
        p_hip = Point2D(
            x=p_knee.x + self.model.thigh.length_m * math.cos(r_f) * cos_beta,
            y=p_knee.y + self.model.thigh.length_m * math.sin(r_f),
        )
        p_shoulder = Point2D(
            x=p_hip.x + self.model.upper_body.length_m * math.cos(r_t),
            y=p_hip.y + self.model.upper_body.length_m * math.sin(r_t),
        )
        bar_len = self.relative_bar_position * self.model.upper_body.length_m
        d_post = self.config.bar_posterior_offset_m
        # Décalage postérieur perpendiculaire au tronc (appui low-bar sur les deltoïdes postérieurs)
        p_bar = Point2D(
            x=p_hip.x + bar_len * math.cos(r_t) - d_post * math.sin(r_t),
            y=p_hip.y + bar_len * math.sin(r_t) + d_post * math.cos(r_t),
        )
        return {
            "heel": p_heel,
            "toe": p_toe,
            "ankle": p_ankle,
            "knee": p_knee,
            "hip": p_hip,
            "shoulder": p_shoulder,
            "barbell": p_bar,
            "com_foot": p_heel + self.model.foot.com_fraction_from_proximal * (p_toe - p_heel),
            "com_shank": p_knee + self.model.shank.com_fraction_from_proximal * (p_ankle - p_knee),
            "com_thigh": p_hip + self.model.thigh.com_fraction_from_proximal * (p_knee - p_hip),
            "com_upper": p_hip + self.model.upper_body.com_fraction_from_proximal * (p_shoulder - p_hip),
        }

    def solve_frame(
        self,
        knee_obs: Point2D,
        hip_obs: Point2D,
        barbell_world: Point2D,
        q_initial_deg: tuple[float, float, float],
        knee_confidence: float = 1.0,
        hip_confidence: float = 1.0,
        q_prev_deg: tuple[float, float, float] | None = None,
        knee_out_angle_deg: float | None = None,
        shoulder_obs: Point2D | None = None,
        shoulder_confidence: float = 0.0,
        barbell_mass_kg: float = 0.0,
    ) -> tuple[tuple[float, float, float], float]:
        """Résout les 3 angles segmentaires sur une frame par moindres carrés bornés.

        Stratégie de fusion capteurs :
        - Quand ``shoulder_obs`` est fiable (``shoulder_confidence > 0``) et la hanche
          est observée, l'orientation du tronc est pilotée par la **direction unitaire**
          ``hip_obs -> shoulder_obs`` dans le plan athlète (insensible à la torsion
          thoracique amplifiée par le manchon et à la parallaxe verticale du disque,
          et sans tirer la hanche si ``L_torso_yolo != L_torso_model``).
        - Quand l'épaule est occultée (``shoulder_confidence == 0``), l'ancre
          ``barbell_world`` prend automatiquement le relais (repli Jalon 2B).
        - Si ``weight_cop > 0``, une pénalité à zone morte empêche le CoP quasi
          statique de sortir hors de ``[cop_min_foot_ratio, cop_max_foot_ratio] * L_foot``.
        """
        cfg = self.config
        beta_deg = cfg.knee_out_angle_deg if knee_out_angle_deg is None else knee_out_angle_deg
        use_shoulder = shoulder_obs is not None and shoulder_confidence > 0.0
        wk = math.sqrt(max(0.0, cfg.weight_knee * knee_confidence))
        wh_cfg = cfg.weight_hip_with_shoulder if use_shoulder else cfg.weight_hip
        wh = math.sqrt(max(0.0, wh_cfg * hip_confidence))
        ws = math.sqrt(max(0.0, cfg.weight_smoothness))

        w_sh = math.sqrt(max(0.0, cfg.weight_shoulder * shoulder_confidence)) if use_shoulder else 0.0
        wb = math.sqrt(
            max(0.0, cfg.barbell_weight_with_shoulder if use_shoulder else cfg.weight_barbell)
        )
        w_cop = math.sqrt(max(0.0, cfg.weight_cop)) if barbell_mass_kg > 0.0 else 0.0

        foot_len = self.anthropometry.foot_length_m

        def residuals(q: np.ndarray) -> np.ndarray:
            q_tuple = (float(q[0]), float(q[1]), float(q[2]))
            pos = self.forward_kinematics_projected(q_tuple, knee_out_angle_deg=beta_deg)
            pk = pos["knee"]
            ph = pos["hip"]
            pb = pos["barbell"]

            res: list[float] = [
                wk * (pk.x - knee_obs.x),
                wk * (pk.y - knee_obs.y),
                wh * (ph.x - hip_obs.x),
                wh * (ph.y - hip_obs.y),
            ]
            if wb > 0.0:
                res.extend([wb * (pb.x - barbell_world.x), wb * (pb.y - barbell_world.y)])

            if use_shoulder and w_sh > 0.0 and shoulder_obs is not None:
                ps = pos["shoulder"]
                res.extend([w_sh * (ps.x - shoulder_obs.x), w_sh * (ps.y - shoulder_obs.y)])

            if w_cop > 0.0:
                cop_x = self._qs_analyzer.compute_cop(pos, self.masses, barbell_mass_kg)
                cop_min = pos["heel"].x + cfg.cop_min_foot_ratio * foot_len
                cop_max = pos["heel"].x + cfg.cop_max_foot_ratio * foot_len
                excess = max(0.0, cop_min - cop_x) + max(0.0, cop_x - cop_max)
                res.append(w_cop * excess)

            if q_prev_deg is not None and ws > 0.0:
                res.extend(
                    [
                        ws * (q[0] - q_prev_deg[0]) / 10.0,
                        ws * (q[1] - q_prev_deg[1]) / 10.0,
                        ws * (q[2] - q_prev_deg[2]) / 10.0,
                    ]
                )
            return np.asarray(res, dtype=float)

        lower, upper = self._bounds()
        x0 = np.clip(np.asarray(q_initial_deg, dtype=float), lower, upper)
        sol = least_squares(residuals, x0=x0, bounds=(lower, upper), method="trf")
        q_opt = (float(sol.x[0]), float(sol.x[1]), float(sol.x[2]))

        # Calcul du résidu RMSE métrique sur les capteurs effectivement actifs
        pos_opt = self.forward_kinematics_projected(q_opt, knee_out_angle_deg=beta_deg)
        sq_errors: list[float] = []
        if knee_confidence > 0.0:
            sq_errors.append(pos_opt["knee"].distance_to(knee_obs) ** 2)
        if hip_confidence > 0.0:
            sq_errors.append(pos_opt["hip"].distance_to(hip_obs) ** 2)
        if use_shoulder and shoulder_obs is not None:
            sq_errors.append(pos_opt["shoulder"].distance_to(shoulder_obs) ** 2)
        else:
            sq_errors.append(pos_opt["barbell"].distance_to(barbell_world) ** 2)
        rmse_m = math.sqrt(sum(sq_errors) / max(1, len(sq_errors)))
        return q_opt, rmse_m

    @staticmethod
    def _compute_anatomical_angles_deg(positions: dict[str, Point2D], phi_torso_deg: float) -> dict[JointType, float]:
        """Calcule les angles articulaires inclus (genou, hanche, cheville, tronc)."""
        ankle = positions["ankle"]
        knee = positions["knee"]
        hip = positions["hip"]
        shoulder = positions["shoulder"]

        # Genou : angle inclus (tibia, fémur) — 180° debout
        knee_deg = knee.vector_to(ankle).angle_with(knee.vector_to(hip))
        # Hanche : angle inclus (fémur, tronc) — 180° debout
        hip_deg = hip.vector_to(knee).angle_with(hip.vector_to(shoulder))
        # Cheville : angle entre le sol (+X) et le tibia — 90° neutre, <90° dorsiflexion
        ankle_deg = Vector2D(1.0, 0.0).angle_with(ankle.vector_to(knee))
        # Tronc : inclinaison par rapport à l'horizontale (+X) — 90° vertical
        trunk_deg = float(phi_torso_deg)

        return {
            JointType.ANKLE: ankle_deg,
            JointType.KNEE: knee_deg,
            JointType.HIP: hip_deg,
            JointType.TRUNK: trunk_deg,
        }

    def reconstruct_sequence(
        self,
        barbell_states: Sequence[FilteredFrameState],
        lower_body_obs: Sequence[LowerBodyFrameObservation],
        athlete_calib: AthletePlaneCalibration,
        barbell_world_positions: Sequence[Point2D],
        barbell_mass_kg: float = 0.0,
    ) -> tuple[list[FilteredFrameState], IKDiagnostics]:
        """Reconstruit les angles et positions rigides sur toute la répétition."""
        n = len(barbell_states)
        if not (len(lower_body_obs) == n == len(barbell_world_positions)):
            raise ValueError("Les séquences barre, membre inférieur et positions barre doivent avoir la même taille.")
        if n < 3:
            raise ValueError("Il faut au moins 3 frames pour la reconstruction cinématique.")

        # 1. Conversion des observations en mètres (plan athlète)
        knee_world_list = [athlete_calib.pixel_to_world(obs.knee_px) for obs in lower_body_obs]
        hip_world_list = [athlete_calib.pixel_to_world(obs.hip_px) for obs in lower_body_obs]
        shoulder_world_list: list[Point2D | None] = [
            athlete_calib.pixel_to_world(obs.shoulder_px)
            if obs.shoulder_px is not None and obs.shoulder_confidence > 0.0
            else None
            for obs in lower_body_obs
        ]
        shoulder_conf_list: list[float] = [
            obs.shoulder_confidence if shoulder_world_list[k] is not None else 0.0
            for k, obs in enumerate(lower_body_obs)
        ]

        # Comble les courtes occlusions internes d'épaule (<= 30 frames) par pontage linéaire doux
        # afin d'éviter un basculement brutal vers la barre soumise à la parallaxe verticale.
        valid_sh_idx = [k for k, p in enumerate(shoulder_world_list) if p is not None]
        if len(valid_sh_idx) >= 2:
            for a_idx, b_idx in zip(valid_sh_idx[:-1], valid_sh_idx[1:]):
                gap = b_idx - a_idx - 1
                if 1 <= gap <= 30:
                    pa = shoulder_world_list[a_idx]
                    pb = shoulder_world_list[b_idx]
                    assert pa is not None and pb is not None
                    for m in range(a_idx + 1, b_idx):
                        alpha = (m - a_idx) / (b_idx - a_idx)
                        shoulder_world_list[m] = Point2D(
                            x=pa.x + alpha * (pb.x - pa.x),
                            y=pa.y + alpha * (pb.y - pa.y),
                        )
                        shoulder_conf_list[m] = 0.5

        # Estimation initiale géométrique sur la frame 0
        knee0_w = knee_world_list[0]
        hip0_w = hip_world_list[0]
        ankle0_w = athlete_calib.pixel_to_world(lower_body_obs[0].ankle_px)

        phi_s0 = ankle0_w.vector_to(knee0_w).angle_to_horizontal_deg()
        phi_f0 = knee0_w.vector_to(hip0_w).angle_to_horizontal_deg()
        if phi_f0 < 0.0:
            phi_f0 += 360.0
        if shoulder_world_list[0] is not None:
            phi_t0 = hip0_w.vector_to(shoulder_world_list[0]).angle_to_horizontal_deg()
        else:
            phi_t0 = hip0_w.vector_to(barbell_world_positions[0]).angle_to_horizontal_deg()
        q_prev: tuple[float, float, float] | None = None
        q_init = (phi_s0, phi_f0, phi_t0)

        # 2. Estimation éventuelle de beta (ouverture stance 3D) sur les frames les plus basses
        beta_deg = self.config.knee_out_angle_deg
        if self.config.estimate_knee_out_angle:
            valid_idx = [
                k for k in range(n)
                if lower_body_obs[k].knee_confidence > 0.0 and lower_body_obs[k].hip_confidence > 0.0
            ]
            if len(valid_idx) >= 5:
                sorted_by_depth = sorted(valid_idx, key=lambda k: barbell_world_positions[k].y)
                sample_idx = sorted_by_depth[: min(15, len(sorted_by_depth))]

                def beta_loss(candidate_beta: float) -> float:
                    total_sq = 0.0
                    for idx in sample_idx:
                        kw = knee_world_list[idx]
                        hw = hip_world_list[idx]
                        bw = barbell_world_positions[idx]
                        shw = shoulder_world_list[idx]
                        ps = ankle0_w.vector_to(kw).angle_to_horizontal_deg()
                        pf = kw.vector_to(hw).angle_to_horizontal_deg()
                        if pf < 0.0:
                            pf += 360.0
                        pt = (
                            hw.vector_to(shw).angle_to_horizontal_deg()
                            if shw is not None
                            else hw.vector_to(bw).angle_to_horizontal_deg()
                        )
                        _, err = self.solve_frame(
                            knee_obs=kw,
                            hip_obs=hw,
                            barbell_world=bw,
                            q_initial_deg=(ps, pf, pt),
                            knee_confidence=lower_body_obs[idx].knee_confidence,
                            hip_confidence=lower_body_obs[idx].hip_confidence,
                            q_prev_deg=None,
                            knee_out_angle_deg=float(candidate_beta),
                            shoulder_obs=shw,
                            shoulder_confidence=shoulder_conf_list[idx],
                            barbell_mass_kg=barbell_mass_kg,
                        )
                        total_sq += err * err
                    return total_sq / len(sample_idx)

                res_beta = minimize_scalar(
                    beta_loss,
                    bounds=(0.0, self.config.max_knee_out_angle_deg),
                    method="bounded",
                    options={"xatol": 0.5},
                )
                if res_beta.success:
                    beta_deg = float(res_beta.x)

        # 3. Résolution IK frame par frame avec warm-start et ré-ancrage barre local lors d'occlusions épaule
        raw_angles = np.zeros((n, 3), dtype=float)
        last_sh_bar_model: Point2D | None = None
        last_sh_bar_raw: Point2D | None = None
        for k in range(n):
            shw = shoulder_world_list[k]
            sh_conf = shoulder_conf_list[k]
            bw_k = barbell_world_positions[k]
            if shw is None and last_sh_bar_model is not None and last_sh_bar_raw is not None:
                # Repli barre ré-ancré localement sur la dernière frame épaule valide (zéro saut)
                bw_k = Point2D(
                    x=last_sh_bar_model.x + (bw_k.x - last_sh_bar_raw.x),
                    y=last_sh_bar_model.y + (bw_k.y - last_sh_bar_raw.y),
                )
            q_opt, _ = self.solve_frame(
                knee_obs=knee_world_list[k],
                hip_obs=hip_world_list[k],
                barbell_world=bw_k,
                q_initial_deg=q_init if q_prev is None else q_prev,
                knee_confidence=lower_body_obs[k].knee_confidence,
                hip_confidence=lower_body_obs[k].hip_confidence,
                q_prev_deg=q_prev,
                knee_out_angle_deg=beta_deg,
                shoulder_obs=shw,
                shoulder_confidence=sh_conf,
                barbell_mass_kg=barbell_mass_kg,
            )
            raw_angles[k] = q_opt
            q_prev = q_opt
            if shw is not None and sh_conf > 0.0:
                pos_tmp = self.forward_kinematics_projected(q_opt, knee_out_angle_deg=beta_deg)
                last_sh_bar_model = pos_tmp["barbell"]
                last_sh_bar_raw = barbell_world_positions[k]

        # 4. Filtrage passe-bas Butterworth à phase nulle sur (phi_s, phi_f, phi_t)
        timestamps_s = np.array([s.timestamp_s for s in barbell_states], dtype=float)
        fs_hz, _ = summarize_sampling_rate(timestamps_s)
        f_nyq = 0.5 * fs_hz

        filt_angles = raw_angles.copy()
        min_len_filtfilt = 3 * (self.config.angle_filter_order + 1) + 1
        if n > min_len_filtfilt and 0.0 < self.config.angle_cutoff_hz < f_nyq:
            b, a = butter(
                self.config.angle_filter_order,
                self.config.angle_cutoff_hz / f_nyq,
                btype="low",
            )
            for col in range(3):
                filt_angles[:, col] = filtfilt(b, a, raw_angles[:, col])

        # 5. Cinématique directe projetée sur les angles filtrés -> positions & angles articulaires
        joint_types = (JointType.ANKLE, JointType.KNEE, JointType.HIP, JointType.TRUNK)
        angle_series: dict[JointType, np.ndarray] = {jt: np.zeros(n, dtype=float) for jt in joint_types}
        positions_per_frame: list[dict[str, Point2D]] = []
        frame_rmses: list[float] = []
        torso_len = self.model.upper_body.length_m

        for k in range(n):
            q_k = (float(filt_angles[k, 0]), float(filt_angles[k, 1]), float(filt_angles[k, 2]))
            pos_k = self.forward_kinematics_projected(q_k, knee_out_angle_deg=beta_deg)
            positions_per_frame.append(pos_k)

            # Résidu après filtrage sur les capteurs actifs
            sq_errors: list[float] = []
            if lower_body_obs[k].knee_confidence > 0.0:
                sq_errors.append(pos_k["knee"].distance_to(knee_world_list[k]) ** 2)
            if lower_body_obs[k].hip_confidence > 0.0:
                sq_errors.append(pos_k["hip"].distance_to(hip_world_list[k]) ** 2)
            shw = shoulder_world_list[k]
            if shw is not None and shoulder_conf_list[k] > 0.0:
                sq_errors.append(pos_k["shoulder"].distance_to(shw) ** 2)
            else:
                sq_errors.append(pos_k["barbell"].distance_to(barbell_world_positions[k]) ** 2)
            frame_rmses.append(math.sqrt(sum(sq_errors) / max(1, len(sq_errors))))

            ang_k = self._compute_anatomical_angles_deg(pos_k, q_k[2])
            for jt in joint_types:
                angle_series[jt][k] = ang_k[jt]

        # 5. Dérivées angulaires (vitesse °/s et accélération °/s²)
        vel_series: dict[JointType, np.ndarray] = {}
        acc_series: dict[JointType, np.ndarray] = {}
        for jt in joint_types:
            vel_series[jt] = np.gradient(angle_series[jt], timestamps_s, edge_order=2)
            acc_series[jt] = np.gradient(vel_series[jt], timestamps_s, edge_order=2)

        # 6. Assemblage des FilteredFrameState enrichis
        enriched_states: list[FilteredFrameState] = []
        flagged = 0
        for k in range(n):
            base = barbell_states[k]
            pos_k = positions_per_frame[k]
            violations = list(base.constraint_violations)
            if frame_rmses[k] > self.config.max_acceptable_residual_m:
                flagged += 1
                violations.append(f"ik_residual_high:{frame_rmses[k] * 100.0:.1f}cm")
            if lower_body_obs[k].hip_confidence == 0.0:
                violations.append("hip_occluded_reconstructed_from_bar")
            if lower_body_obs[k].knee_confidence == 0.0:
                violations.append("knee_tracking_lost")

            # Incertitude angulaire grossière dérivée du résidu local (en degrés)
            ang_unc_deg = math.degrees(math.atan2(frame_rmses[k], self.anthropometry.femur_length_m))
            joints = {
                jt: JointAngleState(
                    joint_type=jt,
                    angle_deg=float(angle_series[jt][k]),
                    angular_velocity_deg_s=float(vel_series[jt][k]),
                    angular_acceleration_deg_s2=float(acc_series[jt][k]),
                    uncertainty_deg=float(max(1.5, ang_unc_deg)),
                    proof_status=ProofStatus.ESTIMATED,
                )
                for jt in joint_types
            }
            landmarks = {
                AnatomicalLandmark.HEEL: pos_k["heel"],
                AnatomicalLandmark.TOE: pos_k["toe"],
                AnatomicalLandmark.ANKLE: pos_k["ankle"],
                AnatomicalLandmark.KNEE: pos_k["knee"],
                AnatomicalLandmark.HIP: pos_k["hip"],
                AnatomicalLandmark.SHOULDER: pos_k["shoulder"],
                AnatomicalLandmark.BARBELL_CENTER: pos_k["barbell"],
            }
            enriched_states.append(
                FilteredFrameState(
                    frame_index=base.frame_index,
                    timestamp_s=base.timestamp_s,
                    scale_m_per_px=athlete_calib.scale_m_per_px,
                    barbell=base.barbell,
                    joints=joints,
                    landmarks=landmarks,
                    constraint_violations=violations,
                )
            )

        diagnostics = IKDiagnostics(
            segment_angles_deg=tuple(
                (float(filt_angles[k, 0]), float(filt_angles[k, 1]), float(filt_angles[k, 2]))
                for k in range(n)
            ),
            frame_rmse_m=tuple(frame_rmses),
            mean_rmse_m=float(np.mean(frame_rmses)),
            max_rmse_m=float(np.max(frame_rmses)),
            flagged_frame_count=flagged,
            knee_out_angle_deg=beta_deg,
        )
        return enriched_states, diagnostics
