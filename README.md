# Powerlifting Biomechanics

Monocular computer vision, constrained inverse kinematics (IK), quasi-static mechanics, and local counterfactual optimization for side-view squat analysis from fixed-camera smartphone videos.

> **Privacy & Data Notice:** Personal gym videos, processed overlays, and downloaded model weights (`*.mp4`, `*.MOV`, `*.pt`) are intentionally excluded from Git via `.gitignore`. All 62 automated unit and synthetic tests run out-of-the-box with no external data or network access.

---

## Key Capabilities

1. **VFR Video Ingestion & Barbell Kinematics (`video/`, `barbell/`, `calibration/`, `state_estimation/`):**
   - Variable frame-rate timestamp extraction via `ffprobe` (with H.264 SEI side-data handling).
   - Two-step interactive barbell calibration (450 mm Olympic plate scale + independent sleeve ROI for perspective offset).
   - OpenCV CSRT tracking with automatic template-matching reacquisition across occlusions, non-extrapolating cubic spline gap imputation, zero-phase Butterworth filtering, automatic multi-rep segmentation, and sticking-point detection.
2. **Automated Pose Extraction & Constrained Nonlinear IK (`pose/`, `calibration/`, `state_estimation/`):**
   - Automatic lower-body and shoulder tracking with `YOLO11s-pose` (foreground + floor-line lifter lock, Hampel despiking + 3 Hz zero-phase Butterworth pre-filtering).
   - Two-plane calibration (barbell plane vs. athlete sagittal plane) with standing joint-center effective segment calibration.
   - Bounded nonlinear least-squares IK (`scipy.optimize.least_squares`) over a 3-DOF rigid chain with automatic estimation of out-of-plane wide-stance foreshortening (`β`), 2D shoulder fusion, posterior low-bar offset, and ground Center of Pressure (CoP) guardrails.
3. **Quasi-Static Mechanics & Counterfactual Optimization (`biomechanics/`, `optimization/`):**
   - Planar quasi-static bilateral knee/hip moments and CoP using Dempster segment inertial parameters.
   - Local constrained nonlinear trajectory optimization (`SLSQP` with smooth LogSumExp bottleneck objective, exact bar-height equality constraint, CoP balance constraint) plus sensitivity sweeps over assumed hip/knee capacity ratios.
   - Strict epistemological proof-status tagging across all domain contracts (`MEASURED`, `ESTIMATED`, `INFERRED`, `SIMULATED`).

---

## Quickstart

### 1. Install

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
# Optional: automated YOLO-Pose backend (requires PyTorch / Ultralytics)
pip install -e ".[pose]"
```

*(Requires `ffmpeg` / `ffprobe` on `PATH` for real video ingestion.)*

### 2. Run the Test Suite (62 Unit & Synthetic Tests)

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
# or
./unit_test.sh
```

### 3. Example Pipelines (on your own side-view squat video)

```bash
# Multi-rep set analysis (automated YOLO11s-pose + wide-stance beta + progression plots)
python scripts/run_squat_set.py \
  --video data/interim/example_set.mp4 \
  --set-id example_set \
  --barbell-mass-kg 120.0 \
  --athlete-mass-kg 70.0

# Single-rep barbell kinematics only
python scripts/run_barbell_rep.py --video data/interim/example_rep.mp4 --lift-id example_rep

# Local counterfactual optimization on a reconstructed rep
python scripts/run_counterfactual.py --input-dir data/processed/example_rep --barbell-mass-kg 130.0
```

---

## Repository Structure

- `src/powerlifting_biomechanics/`: core Python package (`domain/`, `video/`, `barbell/`, `pose/`, `calibration/`, `state_estimation/`, `biomechanics/`, `optimization/`, `pipelines/`, `visualization/`).
- `scripts/`: thin CLI entry points calling the package pipelines.
- `tests/`: unit tests (`tests/unit/`) and synthetic end-to-end validation tests (`tests/synthetic/`).
- `docs/`: architecture, data contracts, assumptions, biomechanics specification, and validation protocol.
- `experiments/`: standalone simulation and visualization scripts (non-production).
- `data/`: local gitignored workspace for raw/interim/processed video artifacts.

---

## Scope & Known Limitations

- **Monocular 2D/quasi-3D setup:** No camera intrinsic calibration or optical motion-capture ground truth is included yet. IK RMSE measures 2D model-to-detector fit rather than externally validated 3D accuracy, and close low-angle cameras introduce perspective scale bias on absolute barbell ROM/MCV.
- **Quasi-static mechanics:** Joint torques and CoP are `[INFERRED]` from a planar rigid-body quasi-static model (no force plates or full inverse dynamics yet) and are sensitive to horizontal bar lever-arm error (`~±12 N·m/cm` at 120 kg).
- **Counterfactuals:** Optimization outputs are `[SIMULATED]` under assumed joint capacity ratios and reported with explicit sensitivity sweeps rather than absolute prescriptions.
