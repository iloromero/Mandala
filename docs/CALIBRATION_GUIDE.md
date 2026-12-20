[Home](../README.md) › [Docs Hub](README.md) › **Prepare & Cut**

# Kerf & Scale Calibration Guide

**On this page:** [1. Download the Calibration Coupon](#1-download-the-calibration-coupon) · [2. Cut and Measure](#2-cut-and-measure) · [3. Configure Mandala Studio](#3-configure-mandala-studio) · [4. Screen 1:1 Physical Scale Calibration](#4-screen-11-physical-scale-calibration)

Mandala Studio never infers laser kerf or material strength from sheet thickness. Follow this procedure before cutting final artwork.

## 1. Download the Calibration Coupon
- In the UI: open the **Export** menu → click **Kerf Coupon**, or call `GET /api/calibration/coupon.svg`.
- Nominal coupon dimensions: **50.00 mm × 30.00 mm** outer rectangle with a **20.00 mm × 10.00 mm** centered rectangular cutout.

## 2. Cut and Measure
1. Import `mandala-calibration-coupon-50x30mm.svg` into your CAM software with **kerf compensation OFF**.
2. Cut on your target material (e.g., 3.175 mm / 1/8 in Baltic Birch) at production speed/power.
3. Measure the cut piece with digital calipers:
   - Outer width $W_{\text{measured}}$ (nominal 50.00 mm)
   - Inner hole width $H_{\text{measured}}$ (nominal 20.00 mm)
4. Compute full measured kerf:
   $$k = \frac{(50.00 - W_{\text{measured}}) + (H_{\text{measured}} - 20.00)}{2}$$

## 3. Configure Mandala Studio
- Enter $k$ under settings → **Laser & Material → Measured Full Kerf**. This ticks **I measured this kerf**, and the alert `UNCALIBRATED_KERF` disappears. The same value is in the left panel under **9. Manufacturing → Measured full kerf** (`mfg.kerf_mm`).
- Choose **Kerf compensation (`mfg.kerf_compensation`)**:
  - `external_cam` (default): Mandala Studio exports nominal target geometry; your CAM applies kerf offset. **Never enable both internal and CAM compensation.**
  - `internal_engine`: Mandala Studio offsets outer contours outward by $+k/2$ and inner openings inward by $-k/2$ using nesting parity, then re-validates clearances and connectivity.

## 4. Screen 1:1 Physical Scale Calibration
- Enter the pixels per inch of your screen under settings → **Appearance → Monitor Calibration** (default 96).
- Click **1:1** below the canvas to see the design in its true size. Hold a ruler against the screen to check it, and correct the number if needed.

What the kerf changes in the files is explained in [Cutting Checks and Laser Settings](MANUFACTURING.md#kerf).

---

← [Cutting Checks and Laser Settings](MANUFACTURING.md) · [Docs Hub](README.md) · [Export Formats](EXPORT_FORMATS.md) →
