<div align="center">

# FusionQuickSlice

**Multi-Select Send-to-Slicer & Batch Mesh Export Add-In for Autodesk Fusion 360**

<p>
  <a href="https://github.com/Yzong27/FusionQuickSlice/blob/main/README.md"><img src="https://img.shields.io/badge/%E8%AF%AD%E8%A8%80-%E5%88%87%E6%8D%A2%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87%20%E2%86%92-1677ff?style=for-the-badge" alt="切换简体中文"></a>
  <a href="https://github.com/Yzong27/FusionQuickSlice/releases/latest"><img src="https://img.shields.io/badge/Download-Latest%20Release-2ea44f?style=for-the-badge&logo=github" alt="Download Latest Release"></a>
</p>

<p>
  <a href="https://github.com/Yzong27/FusionQuickSlice/blob/main/README.md"><strong>🌐 简体中文</strong></a> &nbsp;|&nbsp; <strong>Current: English</strong>
</p>

<p>
  <img src="https://img.shields.io/badge/Autodesk-Fusion%20360%20Add--In-ff6b00?style=flat-square" alt="Fusion 360 Add-In">
  <img src="https://img.shields.io/badge/Platform-Windows%20%7C%20macOS-0078d4?style=flat-square" alt="Windows | macOS">
  <img src="https://img.shields.io/badge/i18n-%E4%B8%AD%E6%96%87%20%7C%20English-722ed1?style=flat-square" alt="Bilingual ZH/EN">
  <a href="https://github.com/Yzong27/FusionQuickSlice/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-MIT-green?style=flat-square" alt="MIT License"></a>
</p>

</div>

---

Fusion 360's built-in **3D Print** command only lets you send a single body or component to your slicer at a time. **FusionQuickSlice** solves this with a single unified command: **multi-select any number of solid bodies or component occurrences**, and send them all at once directly into your slicer — or batch-export high-detail mesh files locally.

## ✨ Key Features

- **Multi-Select Send to Slicer**: Select any combination of solid bodies (`BRepBody`) and component occurrences (`Occurrence`) before or inside the command dialog.
- **Unified Single-Button Workflow** (remembers your last choice):
  - **Send Directly to Slicer**: Exports via a managed temp folder and imports all selected parts into your slicer in one launch — no desktop clutter, no redundant confirmation dialog on success.
  - **Save to Local Folder**: Batch-export to any folder with optional custom subfolder creation and binary/ASCII STL selection.
  - **Save Locally & Open in Slicer**: Archive meshes locally and immediately open them all in your slicer.
- **Automatic Slicer Detection**: Auto-detects popular slicers across drives/Applications (OrcaSlicer, Bambu Studio, PrusaSlicer, Snapmaker Orca, Creality Print, Anycubic Slicer Next, UltiMaker Cura, QIDIStudio, SuperSlicer, ElegooSlicer, FlashPrint, ideaMaker, Simplify3D, CHITUBOX, LycheeSlicer, etc.), plus a **Browse…** picker for any custom `.exe` / `.app`.
- **Multi-Format & CAD STEP Support**: Supports **STL**, **3MF**, **OBJ**, and local **STEP (CAD Solid)** export; mesh formats default to **High** refinement; supports both **Separate Parts** and **Merged Single File** (for both STL and STEP without modifying your design timeline).
- **Built-in Bilingual UI (ZH / EN)**: Auto-matches Fusion 360's UI language on first run, with an in-dialog **Language** switcher (`简体中文` / `English`) saved automatically.
- **Optional Hide After Export**: Automatically hides only successfully exported items in the browser to help track multi-part plates (undoable via `Ctrl+Z`).
- **Zero Dependencies**: Pure Python stdlib + Fusion API, works on both Windows and macOS.

## 📦 Download & 30-Second Installation

### Option 1: Download Pre-Packaged Release (Recommended)

1. Download the latest `FusionQuickSlice_v*.zip` from the [**Releases page**](https://github.com/Yzong27/FusionQuickSlice/releases/latest) and extract it to a permanent location (do not delete or move the folder after installing).
2. Open Fusion 360 and press `Shift + S` to open **Scripts and Add-Ins**.
3. Switch to the **Add-Ins** tab, click the **+** button next to **My Add-Ins**, and select the extracted **`FusionQuickSlice`** folder.
4. Select **`FusionQuickSlice`**, check **Run on Startup**, and click **Run**.

### Option 2: Install via Git

```bash
git clone https://github.com/Yzong27/FusionQuickSlice.git
```

Then add the cloned `FusionQuickSlice` folder directly under Fusion 360 **Add-Ins** and click **Run**.

## 🚀 Usage

1. In the **Design** workspace, find **Quick Export / Slice** under the **ADD-INS** toolbar panel (tip: assign a keyboard shortcut like `Ctrl+Alt+P` from its menu).
2. Hold `Ctrl` / `Shift` to multi-select solid bodies or component occurrences, then trigger **Quick Export / Slice**.
3. Choose your **Destination**, **Slicer** (or **Output Folder**), **File Format**, **Export Mode**, and **Mesh Refinement** (defaults to **High**).
4. Click **OK** (or press `Enter`) to export and import everything into your slicer in one shot.

## ⚙️ Notes

- Preferences (language, destination, slicer path, output folder, format, refinement, etc.) are persisted in `settings.json` inside the add-in folder.
- **Merged Single File** supports both **STL** and **STEP** without modifying your active design or timeline; for 3MF/OBJ, use **Separate Parts**.
- For **STEP** exports, individual occurrences export their native component directly, while individual bodies and multi-selection merged STEP exports assemble exact world-transformed geometry in a temporary document that closes automatically and returns focus to your design without touching your timeline.
- Temporary batches created for direct slicer imports live under `<system_temp>/FusionQuickSlice_Slicer` and are auto-pruned (keeps the latest 8 batches / 24h) so slicers never lose files while loading.

## 📄 License

Released under the [MIT License](./LICENSE).
