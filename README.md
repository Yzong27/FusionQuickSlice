<div align="center">

# FusionQuickSlice

**Fusion 360 多选一键发送至切片软件 & 批量导出网格插件**

<p>
  <a href="https://github.com/Yzong27/FusionQuickSlice/blob/main/README_EN.md"><img src="https://img.shields.io/badge/Language-Switch%20to%20English%20%E2%86%92-1677ff?style=for-the-badge" alt="Switch to English"></a>
  <a href="https://github.com/Yzong27/FusionQuickSlice/releases/latest"><img src="https://img.shields.io/badge/%E4%B8%8B%E8%BD%BD-%E6%9C%80%E6%96%B0%E5%8F%91%E8%A1%8C%E7%89%88-2ea44f?style=for-the-badge&logo=github" alt="下载最新发行版"></a>
</p>

<p>
  <strong>当前：简体中文</strong> &nbsp;|&nbsp; <a href="https://github.com/Yzong27/FusionQuickSlice/blob/main/README_EN.md"><strong>🌐 切换为 English</strong></a>
</p>

<p>
  <img src="https://img.shields.io/badge/Autodesk-Fusion%20360%20Add--In-ff6b00?style=flat-square" alt="Fusion 360 Add-In">
  <img src="https://img.shields.io/badge/Platform-Windows%20%7C%20macOS-0078d4?style=flat-square" alt="Windows | macOS">
  <img src="https://img.shields.io/badge/i18n-%E4%B8%AD%E6%96%87%20%7C%20English-722ed1?style=flat-square" alt="Bilingual ZH/EN">
  <a href="https://github.com/Yzong27/FusionQuickSlice/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-MIT-green?style=flat-square" alt="MIT License"></a>
</p>

</div>

---

Fusion 360 原生的“3D 打印”功能一次只能发送单个对象，多件装配打印时非常繁琐。**FusionQuickSlice** 补齐了这个痛点：在一个简洁的统一面板中，支持**一次多选多个实体或零部件**，直接批量打开并导入你指定的切片软件，也可一键批量导出高精度网格文件。

## ✨ 核心特性

- **多选一键发切片**：支持同时多选任意数量的实体（`BRepBody`）与零部件（`Occurrence`），启动命令前已选中的对象会自动带入。
- **统一单按钮、三种输出去向**（自动记住上次选择）：
  - **直接发送到切片软件**：通过自动管理的临时目录导出并一次性全部导入切片软件，不污染桌面；成功时静默切入切片软件，无多余确认框。
  - **保存到本地文件夹**：批量导出到指定目录，支持按需新建子文件夹及二进制/ASCII STL 切换。
  - **保存本地并用切片软件打开**：本地留档的同时一次性全部导入切片软件。
- **主流切片软件开箱即用**：自动跨盘符扫描常见切片软件（OrcaSlicer、Bambu Studio、PrusaSlicer、Snapmaker Orca、Creality Print、Anycubic Slicer Next、UltiMaker Cura、QIDIStudio、SuperSlicer、ElegooSlicer、FlashPrint、ideaMaker、Simplify3D、CHITUBOX、LycheeSlicer 等），也可点击 **浏览选择…** 手动指定任意 `.exe` / `.app` 并永久记住。
- **多格式与高精度**：支持 **STL**、**3MF**、**OBJ** 以及本地 **STEP（CAD 实体）**；网格精度默认设为 **高（精细，推荐）**；支持 **独立零件**（逐个导入/保存）和 **合并整体**（支持合成为单个 STL 或单个 STEP，不改动原设计时间轴）。
- **中英双语界面**：首次自动匹配 Fusion 360 界面语言，并支持在插件面板中随时一键切换 **简体中文 / English**。
- **完成后自动隐藏**：可选仅对成功处理的模型关闭可见性，方便批量核对剩余未导出零件（随时 `Ctrl+Z` 撤销恢复）。
- **零外部依赖**：纯 Python 标准库 + Fusion API，开箱即用，支持 Windows 和 macOS。

## 📦 下载与 30 秒安装

### 方式一：下载发行版压缩包（推荐）

1. 前往 [**Releases 页面**](https://github.com/Yzong27/FusionQuickSlice/releases/latest) 下载最新的 `FusionQuickSlice_v*.zip` 并解压到固定目录（安装后请勿移动或删除该文件夹）。
2. 打开 Fusion 360，按快捷键 `Shift + S` 打开 **脚本和附加模块（Scripts and Add-Ins）**。
3. 切换到 **附加模块（Add-Ins）** 标签页，点击 **我的附加模块** 旁边的 **+** 号，选中解压出来的 **`FusionQuickSlice`** 文件夹。
4. 在列表中选中 **`FusionQuickSlice`**，勾选 **启动时运行（Run on Startup）**，点击 **运行（Run）** 即可。

### 方式二：Git 克隆安装

```bash
git clone https://github.com/Yzong27/FusionQuickSlice.git
```

然后在 Fusion 360 的 **附加模块（Add-Ins）** 中直接添加克隆出来的 `FusionQuickSlice` 文件夹并运行即可。

## 🚀 使用方法

1. 在 **设计（Design）** 工作区顶部工具栏的 **附加模块（ADD-INS）** 面板中找到 **一键导出 / 切片**（建议点击命令旁菜单绑定快捷键，如 `Ctrl+Alt+P`）。
2. 在画布或左侧浏览器中按住 `Ctrl` / `Shift` 多选需要打印的实体或零部件，点击 **一键导出 / 切片**。
3. 选择 **输出去向**、**切片软件**（或 **保存位置**）、**文件格式**、**导出方式** 与 **网格精度**（默认高）。
4. 点击 **确定**（或直接按回车），即可一次性导出并导入切片软件。

## ⚙️ 配置与注意事项

- 偏好设置（语言、输出去向、切片软件路径、保存位置、格式与精度）会自动保存在插件目录下的 `settings.json` 中，重启 Fusion 依然保留。
- **合并整体**模式支持 **STL** 和 **STEP** 格式（均不会改动原模型或污染设计时间轴）；导出 3MF 或 OBJ 请使用 **独立零件** 模式。
- 导出 **STEP** 时，选择零部件会直接保留其内部装配结构；选择单个实体或合并多个实体/零部件时，会通过临时文档按精确装配相对位置导出，完成后自动关闭临时文档并切回原设计，不污染原设计时间轴。
- 直接发送到切片软件产生的临时批次目录位于系统临时目录的 `FusionQuickSlice_Slicer` 下，插件会自动保留最近 8 批并清理超过 24 小时的过期文件。

## 📄 开源协议

本项目基于 [MIT License](./LICENSE) 开源。
