# CrossFire Plasma Workbench for FreeCAD

A dedicated 2D Plasma CAM Workbench for **FreeCAD** (supports FreeCAD 1.0 & 1.1 / PySide6) built for **Langmuir Systems CrossFire / CrossFire PRO** CNC plasma tables running **FireControl** and **Razorcut 45** plasma cutters.

## Features
- **Razorcut 45 Material Presets:** Pre-configured amperage, feed rates (IPM), pierce delays, and kerf widths for Mild Steel, Stainless Steel, and Aluminum (16 ga up to 1/2 in).
- **Work Zero Location (Program Origin `0,0`):**
  - Choose from **Bottom-Left**, **Bottom-Right**, **Top-Left**, **Top-Right**, **Center**, **Model Origin (0,0)**, or **Picked 3D Point / Custom** coordinates.
  - Displays a live `WORK ZERO (0,0)` datum crosshair in the 3D viewport and automatically shifts all exported FireControl `X`/`Y` coordinates relative to your chosen zero point.
- **Cut Order Optimization & Manual Reordering:**
  - Automatically cuts **Inside-to-Outside** (holes and internal slots first before the outer perimeter drops out) combined with **Nearest-Neighbor** rapid travel minimization from Work Zero.
  - Reorder multiple `PlasmaCut_*` toolpaths manually (`Move Up` / `Move Down`) or auto-sort them in the Export dialog before generating G-code.
- **Interactive 3D Cut Preview & Path Simulator:**
  - Step through or animate (`Play` / `Pause` at `1x`, `3x`, or `10x` speed) the exact torch sequence from Work Zero, displaying dashed rapid moves (`G0`), active plasma cuts (`M3`), live relative `X`/`Y` coordinates, and a moving torch head marker.
- **Custom Lead-In & Lead-Out Placement:**
  - Click-to-place start points on any 3D vertex/point or adjust along the loop using the Start Position (%) slider.
  - Independent Lead-In and Lead-Out lengths, angles, Arc/Straight lead-in styles, and Overburn/Overlap control.
- **Waste / Lead Side & Cut Direction Control:**
  - Choose **Auto**, **Outside / Right**, **Inside / Left**, or **On Line** to control which side of the cut is treated as waste.
  - Override travel direction (**Auto CW/CCW**, **Clockwise**, **Counter-Clockwise**, or **Reverse**).
- **Per-Wire & Per-Edge Selection:** Create separate toolpaths with different waste sides or lead-in settings for individual holes, slots, or outer perimeters.
- **Live 3D Preview & Shaded Kerf-Width Ribbon:** Visualize the Work Zero datum, cut order numbers (`#1`, `#2`, ...), pierce point, lead-in, travel direction arrow, lead-out, and true-scale physical kerf band directly in the FreeCAD viewport before generating the path.
- **Small-Hole Optimization:** Automatically disables THC (`H0`) and reduces feed rate on holes below your diameter threshold.
- **Direct FireControl `.tap` Export:** Generates ready-to-run FireControl G-code (`v1.6-af`) with IHS touch-off (`G38.2` / `G38.4`), springback compensation, pierce height, cut height, and THC (`H1`/`H0`) switching.

---

## Installation

### Method 1: Manual Installation (`.zip` / Folder)
1. Place the `CrossFirePlasma` folder (containing `Init.py`, `InitGui.py`, `PlasmaCommands.py`, `FireControlPost.py`, `plasma_icon.svg`, and `package.xml`) into your FreeCAD `Mod` directory:
   - **Windows:** `%APPDATA%\FreeCAD\Mod\CrossFirePlasma\`
   - **macOS:** `~/Library/Application Support/FreeCAD/Mod/CrossFirePlasma/`
   - **Linux:** `~/.local/share/FreeCAD/Mod/CrossFirePlasma/` (or `~/.local/share/FreeCAD/v1-1/Mod/CrossFirePlasma/` for FreeCAD 1.1)
2. Restart FreeCAD.
3. Select **CrossFire Plasma** from the Workbench selector dropdown.

### Method 2: FreeCAD Addon Manager (via GitHub)
1. In FreeCAD, open **Tools → Addon Manager**.
2. Click **Configure** (Preferences) and add the GitHub repository URL under **Custom Repositories** (Branch: `main`).
3. Search for **CrossFirePlasma** in the Addon Manager and click **Install**, then restart FreeCAD.

### If you want the Fire Control to be listed in the freecad menu with other post processors copy to the /macro folder and rename it to  FireControl_post.py

## Quick Start Workflow
1. Open or create a 2D Sketch, Draft Wire, Face, or Solid part in FreeCAD.
2. Switch to the **CrossFire Plasma** workbench.
3. Select your 2D part (or hold `Ctrl` and select specific edges/vertices in the 3D view).
4. Click **Create Plasma Toolpath**.
5. Pick your **Razorcut 45 Material**, set your **Work Zero Origin** and **Loop Cut Order**, verify the **3D Preview & Kerf Ribbon**, and click **OK**.
6. Click **Cut Preview** on the toolbar to simulate the torch path and verify cut order and rapid moves from Work Zero.
7. Select one or more `PlasmaCut_*` paths in the Model tree and click **Export FireControl .tap** to fine-tune toolpath cut order, confirm Work Zero coordinates, and save your `.tap` file.
