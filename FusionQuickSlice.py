# -*- coding: utf-8 -*-
"""FusionQuickSlice — Fusion 360 多选批量导出模型与一键发送至切片软件插件。
FusionQuickSlice — Multi-select batch mesh export & one-click send-to-slicer add-in for Fusion 360.

核心功能 / Key Features:
1. 自动带入启动命令前已选中的对象，也支持在面板内继续多选实体（BRepBody）或零部件（Occurrence）。
2. 统一界面内置三种输出去向（自动记忆上次选择）：直接发送到切片软件 / 保存到本地文件夹 / 保存本地并用切片软件打开。
3. 自动识别本机常见切片软件，也支持手动浏览指定任意 .exe / .app 并持久化记忆。
4. 支持 STL、3MF、OBJ、STEP（本地导出）格式及“独立零件 / 合并整体”两种方式；网格精度默认高精度。
5. 内置简体中文 / English 双语支持：首次自动匹配 Fusion 界面语言，并支持在面板中随时切换并记忆。
"""

import ctypes
import datetime
import glob
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import traceback
import uuid

import adsk.core
import adsk.fusion


# ----------------------------- 全局插件状态 -----------------------------

_handlers = []
_sessions = []

_app = None
_ui = None

_command_definition = None
_toolbar_panel = None
_toolbar_control = None
_step_custom_event = None
_pending_step_jobs = {}

_last_folder = None
_detected_slicers_cache = None


# ----------------------------- 插件配置 -----------------------------

COMMAND_ID = 'FusionQuickSliceCommand'
_LEGACY_COMMAND_IDS = ('QuickSTLExportCommand', 'QuickSendToSlicerCommand')
STEP_CUSTOM_EVENT_ID = 'FusionQuickSliceStepExportEvent'

WORKSPACE_ID = 'FusionSolidEnvironment'
PANEL_ID = 'SolidScriptsAddinsPanel'

# 命令输入 ID。
SELECTION_INPUT_ID = 'stl_selection'
ACTION_MODE_INPUT_ID = 'stl_action_mode'
SLICER_SELECT_INPUT_ID = 'stl_slicer_select'
SLICER_BROWSE_BUTTON_ID = 'stl_slicer_browse'
FOLDER_BUTTON_ID = 'stl_folder_button'
CREATE_SUBFOLDER_INPUT_ID = 'stl_create_subfolder'
SUBFOLDER_NAME_INPUT_ID = 'stl_subfolder_name'
FORMAT_INPUT_ID = 'stl_format'
EXPORT_SCOPE_INPUT_ID = 'stl_export_scope'
QUALITY_INPUT_ID = 'stl_quality'
BINARY_INPUT_ID = 'stl_binary'
HIDE_INPUT_ID = 'stl_hide_after_export'
LANGUAGE_INPUT_ID = 'stl_language'
HELP_TEXT_INPUT_ID = 'stl_help'

# 托管临时目录及自动清理策略。
SLICER_TEMP_ROOT_NAME = 'FusionQuickSlice_Slicer'
SLICER_TEMP_MAX_BATCHES = 8
SLICER_TEMP_MAX_AGE_SECONDS = 24 * 60 * 60

# 语言选项常量。
LANG_ZH = 'zh'
LANG_EN = 'en'
LANG_CHOICES = (
    (LANG_ZH, '简体中文'),
    (LANG_EN, 'English'),
)

# 常见切片软件自动检测路径模板。
_WINDOWS_SLICER_PATTERNS = [
    ('OrcaSlicer', ['OrcaSlicer/orca-slicer.exe', 'OrcaSlicer*/orca-slicer.exe']),
    ('Bambu Studio', ['Bambu Studio/bambu-studio.exe', 'Bambu Studio*/bambu-studio.exe', 'BambuStudio*/bambu-studio.exe']),
    ('PrusaSlicer', ['Prusa3D/PrusaSlicer/prusa-slicer.exe', 'PrusaSlicer/prusa-slicer.exe', 'PrusaSlicer*/prusa-slicer.exe']),
    ('Snapmaker Orca', ['Snapmaker_Orca/snapmaker-orca.exe', 'Snapmaker*Orca*/snapmaker-orca.exe']),
    ('Creality Print', ['Creality Print*/CrealityPrint.exe', 'Creality*/CrealityPrint.exe']),
    ('Anycubic Slicer Next', ['AnycubicSlicerNext*/AnycubicSlicerNext.exe']),
    ('UltiMaker Cura', ['UltiMaker Cura*/UltiMaker-Cura.exe', 'Ultimaker Cura*/Cura.exe', 'UltiMaker Cura*/Cura.exe']),
    ('QIDIStudio', ['QIDIStudio*/qidi-studio.exe', 'QIDISlicer*/qidi-slicer.exe']),
    ('SuperSlicer', ['SuperSlicer*/superslicer.exe']),
    ('ElegooSlicer', ['ElegooSlicer*/ElegooSlicer.exe']),
    ('FlashPrint', ['FlashPrint*/FlashPrint.exe']),
    ('ideaMaker', ['Raise3D/ideaMaker/ideaMaker.exe', 'ideaMaker*/ideaMaker.exe']),
    ('Simplify3D', ['Simplify3D*/Simplify3D.exe']),
    ('CHITUBOX', ['CHITUBOX*/CHITUBOX.exe']),
    ('LycheeSlicer', ['LycheeSlicer*/LycheeSlicer.exe']),
]

_MAC_SLICER_APPS = [
    ('OrcaSlicer', ['OrcaSlicer.app']),
    ('Bambu Studio', ['BambuStudio.app', 'Bambu Studio.app']),
    ('PrusaSlicer', ['PrusaSlicer.app', 'Original Prusa Drivers/PrusaSlicer.app']),
    ('Snapmaker Orca', ['Snapmaker Orca.app', 'Snapmaker_Orca.app']),
    ('Creality Print', ['Creality Print.app', 'CrealityPrint.app']),
    ('Anycubic Slicer Next', ['AnycubicSlicerNext.app']),
    ('UltiMaker Cura', ['UltiMaker Cura.app', 'Ultimaker Cura.app']),
    ('QIDIStudio', ['QIDIStudio.app', 'QIDISlicer.app']),
    ('SuperSlicer', ['SuperSlicer.app']),
    ('CHITUBOX', ['CHITUBOX.app']),
    ('LycheeSlicer', ['LycheeSlicer.app']),
]

_SUBPROCESS_ENV_REMOVE_KEYS = (
    'PYTHONHOME',
    'PYTHONPATH',
    'PYTHONSTARTUP',
    'QT_PLUGIN_PATH',
    'QML_IMPORT_PATH',
    'QML2_IMPORT_PATH',
    'QT_QPA_PLATFORM_PLUGIN_PATH',
    'QT_QPA_PLATFORMTHEME',
    'LD_LIBRARY_PATH',
    'DYLD_LIBRARY_PATH',
    'DYLD_FRAMEWORK_PATH',
)

_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


# ----------------------------- 多语言字典（简体中文 / English） -----------------------------

_I18N = {
    LANG_ZH: {
        'cmd_name': '一键导出 / 切片',
        'cmd_tooltip': '多选实体或零部件，一键直接导入指定切片软件，或批量导出高精度 STL、3MF、OBJ 与 STEP 模型文件。',
        'selection_label': '选择实体/零部件',
        'selection_prompt': '点选或框选要导出或发送到切片软件的实体与零部件（支持多选）',
        'action_label': '输出去向',
        'action_tooltip': '可在“直接发送到切片软件”“保存到本地文件夹”和“保存本地并用切片软件打开”之间一键切换，自动记住上次选择。',
        'action_slicer': '直接发送到切片软件',
        'action_local': '保存到本地文件夹',
        'action_both': '保存本地并用切片软件打开',
        'slicer_label': '切片软件',
        'slicer_placeholder': '未检测到切片软件，请点击下方按钮手动指定',
        'slicer_empty_tip': '未自动检测到已安装的切片软件，请点击下方“浏览选择…”手动指定程序路径。',
        'slicer_selected_tip': '{label}（{path}）',
        'slicer_browse_label': '手动指定',
        'slicer_browse_btn': '浏览选择…',
        'slicer_browse_tip_empty': '手动选择切片软件的可执行程序（.exe / .app）',
        'slicer_browse_tip_selected': '更换或添加其他切片软件程序\n当前路径：{path}',
        'folder_label': '保存位置',
        'folder_choose_btn': '选择文件夹…',
        'folder_choose_tip': '点击选择模型保存文件夹',
        'subfolder_check_label': '新建子文件夹',
        'subfolder_check_tip': '开启后，本次导出的文件会统一放进保存位置下新建的文件夹中。',
        'subfolder_name_label': '文件夹名称',
        'subfolder_name_default': '模型导出',
        'subfolder_name_tip': '只需填写文件夹名，无需输入完整路径。',
        'format_label': '文件格式',
        'format_stl': 'STL（推荐）',
        'format_3mf': '3MF',
        'format_obj': 'OBJ',
        'format_step': 'STEP（CAD 实体）',
        'scope_label': '导出方式',
        'scope_separate': '独立零件（每个选中项单独处理）',
        'scope_whole': '合并整体（全部合成为单个文件）',
        'scope_tip_supported': '独立零件：每个选中项各生成一个文件；合并整体：将全部选中项合成为单个 {fmt} 文件。',
        'scope_tip_non_whole': '当前为 {fmt} 格式，暂不支持“合并整体”，请切换为“独立零件”或改选 STL / STEP。',
        'quality_label': '网格精度',
        'quality_high': '高（精细，推荐）',
        'quality_medium': '中（均衡）',
        'quality_low': '低（体积较小）',
        'quality_short_high': '高',
        'quality_short_medium': '中',
        'quality_short_low': '低',
        'quality_tip': '控制导出网格的曲面细分精度，默认“高”以保证圆弧和细节光顺。',
        'binary_label': '二进制 STL',
        'binary_tip': '仅对 STL 格式生效。开启后体积更小、读写更快；关闭则导出文本格式（ASCII）。',
        'hide_label': '完成后隐藏模型',
        'hide_tip': '仅对成功处理的模型关闭可见性，方便批量核对剩余零件（可随时撤销恢复）。',
        'language_label': '界面语言 / Language',
        'language_tip': '切换插件界面与提示语言（自动记住选择）。',
        'help_slicer': '直接通过临时目录导出并一次性导入所选切片软件，不占用本地文件夹；全部成功时静默切入切片软件，无多余弹窗。',
        'help_both': '将文件保存到指定本地文件夹后，立即启动所选切片软件并一次性批量导入；支持 STL、3MF、OBJ 及 STEP。',
        'help_local': '将选中的实体或零部件批量保存到本地文件夹（支持 STL、3MF、OBJ、STEP）；“独立零件”逐个存文件，“合并整体”支持合成为单个 STL 或 STEP。',
        'dlg_slicer_title': '选择切片软件程序',
        'dlg_slicer_filter_win': '可执行程序 (*.exe);;所有文件 (*.*)',
        'dlg_slicer_filter_mac': '应用程序 (*.app);;所有文件 (*)',
        'dlg_folder_title': '选择模型保存文件夹',
        'unnamed_part': '未命名零件',
        'whole_default_name': '整体导出',
        'unknown_entity': '未知对象',
        'whole_export_item': '合并整体导出',
        'err_open_dialog': '打开命令面板失败：\n{err}',
        'err_invalid_slicer_pick': '所选路径不是有效的切片软件程序：\n{path}',
        'err_pick_slicer': '选择切片软件失败：\n{err}',
        'err_input_changed': '更新界面选项失败：\n{err}',
        'err_not_design': '当前未处于“设计”工作环境，无法导出模型。',
        'err_no_entities': '请至少选择一个有效的实体或零部件。',
        'err_whole_format_only': '“合并整体”模式目前仅支持 STL 和 STEP 格式，请改选 STL / STEP 或切换为“独立零件”模式。',
        'err_step_temp_doc': '无法创建用于组装 STEP 的后台临时文档。',
        'err_step_no_bodies': '所选对象中未找到可导出为 STEP 的有效实体几何。',
        'err_no_valid_slicer': '未指定有效的切片软件，请先选择切片软件程序路径。',
        'err_invalid_subfolder': '子文件夹名称无效，请避免留空或包含非法字符。',
        'err_not_dir': '目标路径不是有效的文件夹',
        'err_create_subfolder': '创建子文件夹失败：\n{err}',
        'err_create_temp': '创建临时导出目录失败：\n{err}',
        'err_unsupported_entity': '暂不支持导出该类型的对象',
        'err_launch_slicer_item': '启动切片软件（{name}）',
        'err_slicer_path_invalid': '切片软件路径无效或文件不存在：{path}',
        'err_no_files_for_slicer': '未找到可导入切片软件的模型文件。',
        'err_win_cmdline_limit': '本次选中的文件过多，启动参数长度超出了 Windows 命令行上限（{length} 字符）。\n建议切换为“合并整体”导出单个 STL，或分批发送至切片软件。',
        'err_format_unsupported': '当前 Fusion 版本暂不支持 {fmt} 格式导出',
        'err_options_null': '未能初始化 {fmt} 导出选项',
        'err_export_failed': 'Fusion 导出执行失败',
        'err_stl_header': '临时 STL 文件头不完整：{path}',
        'err_stl_body': '临时 STL 文件内容不完整：{path}',
        'err_stl_tri_limit': '合并后的三角形数量超过二进制 STL 格式上限。',
        'err_stl_eof': '读取临时 STL 文件时提前结束：{path}',
        'err_stl_empty': '没有可合并的 STL 文件。',
        'warn_no_lightbulb': '导出成功，但该对象不支持自动隐藏。',
        'warn_hide_failed': '导出成功，但隐藏模型失败：{err}',
        'err_execute': '执行导出或发送切片时发生异常：\n{err}',
        'err_no_panel': '未找到 Fusion“设计”工作区中的“附加模块”面板。',
        'err_load': '加载 FusionQuickSlice 插件失败：\n{err}',
        'err_unload': '卸载 FusionQuickSlice 插件失败：\n{err}',
        'sum_action_slicer': '发送至切片软件',
        'sum_action_export': '导出',
        'sum_done': '{action}完成：成功 {ok} 个，失败 {fail} 个。',
        'sum_meta': '格式：{fmt} ｜ 方式：{scope} ｜ 精度：{quality}',
        'sum_meta_cad': '格式：{fmt} ｜ 方式：{scope}',
        'sum_stl_bin': '（二进制）',
        'sum_stl_ascii': '（ASCII）',
        'sum_scope_whole': '合并整体',
        'sum_scope_separate': '独立零件',
        'sum_folder': '保存位置：{folder}',
        'sum_folder_temp': '{folder}（临时目录）',
        'sum_subfolder': '子文件夹：{name}',
        'sum_slicer_ok': '已导入切片软件：{label}（{path}）',
        'sum_slicer_fail': '切片软件未能启动：{reason}',
        'sum_slicer_no_files': '没有可导入的成功文件',
        'sum_hidden': '已隐藏模型：{count} 个',
        'sum_files_hdr': '已导出文件：',
        'sum_files_more': '  …其余 {count} 个文件已保存在目录中。',
        'sum_fail_hdr': '失败详情：',
        'sum_fail_more': '  …其余 {count} 项失败未展开。',
        'sum_warn_hdr': '注意事项：',
        'sum_warn_more': '  …其余 {count} 条提示未展开。',
    },
    LANG_EN: {
        'cmd_name': 'Quick Export / Slice',
        'cmd_tooltip': 'Multi-select bodies or components to send straight to your slicer or batch export high-detail STL, 3MF, OBJ, or STEP files.',
        'selection_label': 'Bodies / Components',
        'selection_prompt': 'Select one or more solid bodies or component occurrences',
        'action_label': 'Destination',
        'action_tooltip': 'Switch between sending directly to a slicer, saving locally, or both. Your last choice is remembered automatically.',
        'action_slicer': 'Send Directly to Slicer',
        'action_local': 'Save to Local Folder',
        'action_both': 'Save Locally & Open in Slicer',
        'slicer_label': 'Slicer',
        'slicer_placeholder': 'No slicer detected — click Browse below to select one',
        'slicer_empty_tip': 'No installed slicer was auto-detected. Click "Browse…" below to select your slicer executable.',
        'slicer_selected_tip': '{label} ({path})',
        'slicer_browse_label': 'Custom Slicer',
        'slicer_browse_btn': 'Browse…',
        'slicer_browse_tip_empty': 'Manually select a slicer executable (.exe / .app)',
        'slicer_browse_tip_selected': 'Choose or add another slicer executable\nCurrent: {path}',
        'folder_label': 'Output Folder',
        'folder_choose_btn': 'Choose Folder…',
        'folder_choose_tip': 'Select the destination folder for exported meshes',
        'subfolder_check_label': 'Create Subfolder',
        'subfolder_check_tip': 'Place all exported files into a custom subfolder inside the output folder.',
        'subfolder_name_label': 'Subfolder Name',
        'subfolder_name_default': 'MeshExport',
        'subfolder_name_tip': 'Enter a folder name only (not a full path).',
        'format_label': 'File Format',
        'format_stl': 'STL (Recommended)',
        'format_3mf': '3MF',
        'format_obj': 'OBJ',
        'format_step': 'STEP (CAD Solid)',
        'scope_label': 'Export Mode',
        'scope_separate': 'Separate Parts (one file per selection)',
        'scope_whole': 'Merged Single File (combine all)',
        'scope_tip_supported': 'Separate Parts creates one file per selection; Merged Single File combines everything into one {fmt}.',
        'scope_tip_non_whole': 'Merged mode is supported for STL and STEP only. Switch to Separate Parts or choose STL / STEP instead of {fmt}.',
        'quality_label': 'Mesh Refinement',
        'quality_high': 'High (Fine, Recommended)',
        'quality_medium': 'Medium (Balanced)',
        'quality_low': 'Low (Smaller Size)',
        'quality_short_high': 'High',
        'quality_short_medium': 'Medium',
        'quality_short_low': 'Low',
        'quality_tip': 'Controls mesh tessellation detail. Defaults to High for smooth curves and fine features.',
        'binary_label': 'Binary STL',
        'binary_tip': 'Applies to STL only. Smaller and faster when enabled; uncheck for ASCII text STL.',
        'hide_label': 'Hide After Export',
        'hide_tip': 'Hide successfully exported items in the browser to track remaining parts (undoable via Ctrl+Z).',
        'language_label': 'Language / 界面语言',
        'language_tip': 'Switch add-in interface language (saved automatically).',
        'help_slicer': 'Exports via a managed temporary folder and opens all selected parts at once in your slicer. Launches silently on success.',
        'help_both': 'Saves files (STL, 3MF, OBJ, or STEP) to your chosen folder, then immediately opens and imports all files into your slicer.',
        'help_local': 'Batch-exports selected bodies or components locally (STL, 3MF, OBJ, or STEP). Separate Parts creates individual files; Merged combines into one STL or STEP.',
        'dlg_slicer_title': 'Select Slicer Executable',
        'dlg_slicer_filter_win': 'Executables (*.exe);;All Files (*.*)',
        'dlg_slicer_filter_mac': 'Applications (*.app);;All Files (*)',
        'dlg_folder_title': 'Select Output Folder',
        'unnamed_part': 'Untitled_Part',
        'whole_default_name': 'MergedExport',
        'unknown_entity': 'Unknown Object',
        'whole_export_item': 'Merged Export',
        'err_open_dialog': 'Failed to open command dialog:\n{err}',
        'err_invalid_slicer_pick': 'The selected path is not a valid slicer executable:\n{path}',
        'err_pick_slicer': 'Failed to select slicer:\n{err}',
        'err_input_changed': 'Failed to update dialog options:\n{err}',
        'err_not_design': 'Please switch to the Design workspace before exporting meshes.',
        'err_no_entities': 'Please select at least one valid body or component.',
        'err_whole_format_only': 'Merged mode supports STL and STEP only. Please choose STL / STEP or switch to Separate Parts.',
        'err_step_temp_doc': 'Failed to create background temporary document for STEP assembly.',
        'err_step_no_bodies': 'No valid solid B-Rep bodies were found in the selection for STEP export.',
        'err_no_valid_slicer': 'No valid slicer is selected. Please browse and select a slicer executable.',
        'err_invalid_subfolder': 'Invalid subfolder name. Please enter a non-empty name without illegal characters.',
        'err_not_dir': 'Target path is not a valid directory',
        'err_create_subfolder': 'Failed to create subfolder:\n{err}',
        'err_create_temp': 'Failed to create temporary export folder:\n{err}',
        'err_unsupported_entity': 'This object type is not supported for mesh export',
        'err_launch_slicer_item': 'Launch Slicer ({name})',
        'err_slicer_path_invalid': 'Slicer executable not found: {path}',
        'err_no_files_for_slicer': 'No exported mesh files were found to send to the slicer.',
        'err_win_cmdline_limit': 'Too many files were selected; command-line length exceeded the Windows limit ({length} chars).\nTry Merged Single STL mode or send in smaller batches.',
        'err_format_unsupported': 'Current Fusion version does not support {fmt} export',
        'err_options_null': 'Could not initialize {fmt} export options',
        'err_export_failed': 'Fusion ExportManager.execute returned False',
        'err_stl_header': 'Incomplete temporary STL header: {path}',
        'err_stl_body': 'Incomplete temporary STL content: {path}',
        'err_stl_tri_limit': 'Merged triangle count exceeds the binary STL limit.',
        'err_stl_eof': 'Unexpected EOF while reading temporary STL: {path}',
        'err_stl_empty': 'No STL files available to merge.',
        'warn_no_lightbulb': 'Exported successfully, but this object cannot be hidden automatically.',
        'warn_hide_failed': 'Exported successfully, but hiding failed: {err}',
        'err_execute': 'Unexpected error during export / send-to-slicer:\n{err}',
        'err_no_panel': 'Could not locate the ADD-INS panel in the Design workspace.',
        'err_load': 'Failed to load FusionQuickSlice add-in:\n{err}',
        'err_unload': 'Failed to unload FusionQuickSlice add-in:\n{err}',
        'sum_action_slicer': 'Send to Slicer',
        'sum_action_export': 'Export',
        'sum_done': '{action} finished: {ok} succeeded, {fail} failed.',
        'sum_meta': 'Format: {fmt} | Mode: {scope} | Refinement: {quality}',
        'sum_meta_cad': 'Format: {fmt} | Mode: {scope}',
        'sum_stl_bin': ' (Binary)',
        'sum_stl_ascii': ' (ASCII)',
        'sum_scope_whole': 'Merged Single File',
        'sum_scope_separate': 'Separate Parts',
        'sum_folder': 'Output Folder: {folder}',
        'sum_folder_temp': '{folder} (Temporary)',
        'sum_subfolder': 'Subfolder: {name}',
        'sum_slicer_ok': 'Sent to Slicer: {label} ({path})',
        'sum_slicer_fail': 'Failed to Launch Slicer: {reason}',
        'sum_slicer_no_files': 'No exported files available',
        'sum_hidden': 'Hidden Items: {count}',
        'sum_files_hdr': 'Exported Files:',
        'sum_files_more': '  ...and {count} more file(s) saved in the folder.',
        'sum_fail_hdr': 'Failures:',
        'sum_fail_more': '  ...and {count} more failure(s).',
        'sum_warn_hdr': 'Warnings:',
        'sum_warn_more': '  ...and {count} more warning(s).',
    },
}


def _detect_fusion_language():
    """根据 Fusion 360 当前界面语言自动选择简体中文或英文。"""
    try:
        if _app and _app.preferences and _app.preferences.generalPreferences:
            user_lang = _app.preferences.generalPreferences.userLanguage
            zh_prc = getattr(adsk.core.UserLanguages, 'ChinesePRCLanguage', None)
            zh_tw = getattr(adsk.core.UserLanguages, 'ChineseTaiwanLanguage', None)
            if user_lang in (zh_prc, zh_tw):
                return LANG_ZH
            return LANG_EN
    except Exception:
        pass
    return LANG_ZH


def _resolve_language(settings=None):
    """优先读取用户手动保存的语言，否则自动匹配 Fusion 界面语言。"""
    if settings is None:
        settings = _load_settings()
    saved = str(settings.get('last_lang', '')).lower().strip()
    if saved in (LANG_ZH, LANG_EN):
        return saved
    return _detect_fusion_language()


def _tr(lang, key, **kwargs):
    """按语言获取对应文案，缺省时回退到简体中文。"""
    table = _I18N.get(lang, _I18N[LANG_ZH])
    template = table.get(key, _I18N[LANG_ZH].get(key, key))
    if kwargs:
        try:
            return template.format(**kwargs)
        except Exception:
            return template
    return template


def _sync_command_definition_language(lang):
    """同步更新工具栏按钮名称和悬停提示语言。"""
    if not _command_definition:
        return
    try:
        _command_definition.name = _tr(lang, 'cmd_name')
    except Exception:
        pass
    try:
        _command_definition.tooltip = _tr(lang, 'cmd_tooltip')
    except Exception:
        pass


# ----------------------------- 配置持久化与切片软件检测 -----------------------------

def _get_settings_path():
    """返回插件配置文件路径；优先放在插件目录下，不可写时退回用户目录。"""
    plugin_dir = os.path.dirname(os.path.abspath(__file__))
    primary = os.path.join(plugin_dir, 'settings.json')
    if os.path.isdir(plugin_dir) and os.access(plugin_dir, os.W_OK):
        return primary
    return os.path.join(os.path.expanduser('~'), '.fusion_quick_slice_settings.json')


def _load_settings():
    """读取持久化配置，文件不存在或损坏时安全返回空字典。"""
    path = _get_settings_path()
    try:
        if os.path.isfile(path):
            with open(path, 'r', encoding='utf-8') as handle:
                data = json.load(handle)
                if isinstance(data, dict):
                    return data
    except Exception:
        pass
    return {}


def _save_settings(updates):
    """将更新后的配置合并写入本地 JSON 文件。"""
    try:
        data = _load_settings()
        data.update(updates)
        path = _get_settings_path()
        temp_path = path + '.tmp'
        with open(temp_path, 'w', encoding='utf-8') as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
        os.replace(temp_path, path)
    except Exception:
        pass


def _normalize_path_key(path):
    """返回用于路径去重的规范键。"""
    normalized = os.path.normpath(str(path or '').strip())
    if sys.platform.startswith('win'):
        return normalized.lower()
    return normalized


def _is_valid_slicer_path(path):
    """检查切片软件路径是否存在且可执行（兼容 macOS .app 包）。"""
    if not path:
        return False
    normalized = os.path.normpath(str(path).strip())
    if os.path.isfile(normalized):
        return True
    if sys.platform == 'darwin' and normalized.lower().endswith('.app') and os.path.isdir(normalized):
        return True
    return False


def _friendly_slicer_name(path):
    """根据可执行文件路径生成一个简洁易读的切片软件名称。"""
    normalized = os.path.normpath(str(path or '').strip())
    base = os.path.basename(normalized)
    stem, ext = os.path.splitext(base)
    if ext.lower() in ('.exe', '.app', '.bat', '.cmd'):
        base = stem

    lower_stem = base.lower()
    known_names = {
        'orca-slicer': 'OrcaSlicer',
        'bambu-studio': 'Bambu Studio',
        'bambustudio': 'Bambu Studio',
        'prusa-slicer': 'PrusaSlicer',
        'snapmaker-orca': 'Snapmaker Orca',
        'crealityprint': 'Creality Print',
        'anycubicslicernext': 'Anycubic Slicer Next',
        'ultimaker-cura': 'UltiMaker Cura',
        'cura': 'UltiMaker Cura',
        'qidi-studio': 'QIDIStudio',
        'qidi-slicer': 'QIDISlicer',
        'superslicer': 'SuperSlicer',
        'elegooslicer': 'ElegooSlicer',
        'flashprint': 'FlashPrint',
        'ideamaker': 'ideaMaker',
        'simplify3d': 'Simplify3D',
        'chitubox': 'CHITUBOX',
        'lycheeslicer': 'LycheeSlicer',
    }
    return known_names.get(lower_stem, base or normalized)


def _get_windows_fixed_drives():
    """获取 Windows 本地固定磁盘盘符，避免触碰离线网络盘或光驱导致卡顿。"""
    drives = []
    try:
        bitmask = ctypes.windll.kernel32.GetLogicalDrives()
        for index in range(26):
            if bitmask & (1 << index):
                root = '{}:\\'.format(chr(65 + index))
                if ctypes.windll.kernel32.GetDriveTypeW(root) == 3:
                    drives.append(root)
    except Exception:
        for letter in ('C', 'D', 'E', 'F', 'G'):
            root = '{}:\\'.format(letter)
            if os.path.isdir(root):
                drives.append(root)
    return drives


def _detect_installed_slicers(force_refresh=False):
    """自动检测本机常见切片软件安装路径，并缓存结果以加快面板打开速度。"""
    global _detected_slicers_cache
    if _detected_slicers_cache is not None and not force_refresh:
        return list(_detected_slicers_cache)

    found = []
    seen = set()

    if sys.platform.startswith('win'):
        roots = []
        for drive in _get_windows_fixed_drives():
            roots.extend([
                drive,
                os.path.join(drive, 'Program Files'),
                os.path.join(drive, 'Program Files (x86)'),
            ])
        local_programs = os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Programs')
        if local_programs and os.path.isdir(local_programs):
            roots.append(local_programs)

        existing_roots = [root for root in roots if os.path.isdir(root)]
        for display_name, patterns in _WINDOWS_SLICER_PATTERNS:
            for root in existing_roots:
                for rel_pattern in patterns:
                    search_pattern = os.path.join(root, rel_pattern.replace('/', os.sep))
                    for hit in glob.glob(search_pattern):
                        norm = os.path.normpath(hit)
                        key = _normalize_path_key(norm)
                        if os.path.isfile(norm) and key not in seen:
                            seen.add(key)
                            found.append((display_name, norm))
    elif sys.platform == 'darwin':
        app_roots = ['/Applications', os.path.expanduser('~/Applications')]
        for display_name, app_names in _MAC_SLICER_APPS:
            for root in app_roots:
                if not os.path.isdir(root):
                    continue
                for app_name in app_names:
                    candidate = os.path.normpath(os.path.join(root, app_name))
                    key = _normalize_path_key(candidate)
                    if os.path.isdir(candidate) and key not in seen:
                        seen.add(key)
                        found.append((display_name, candidate))

    _detected_slicers_cache = found
    return list(found)


def _build_slicer_entries(settings):
    """合并用户自定义切片软件与自动检测列表，生成无重名标签的 (显示名称, 路径) 列表。"""
    raw_entries = []
    seen = set()

    def _add_candidate(path, preferred_name=''):
        if not _is_valid_slicer_path(path):
            return
        norm = os.path.normpath(str(path).strip())
        key = _normalize_path_key(norm)
        if key in seen:
            return
        seen.add(key)
        raw_entries.append((preferred_name or _friendly_slicer_name(norm), norm))

    last_slicer = settings.get('last_slicer', '')
    if last_slicer:
        _add_candidate(last_slicer)

    custom_list = settings.get('custom_slicers', [])
    if isinstance(custom_list, list):
        for custom_path in custom_list:
            _add_candidate(custom_path)

    for label, path in _detect_installed_slicers():
        _add_candidate(path, label)

    name_counts = {}
    for label, _ in raw_entries:
        name_counts[label] = name_counts.get(label, 0) + 1

    final_entries = []
    used_labels = set()
    for label, path in raw_entries:
        display_label = label
        if name_counts.get(label, 0) > 1:
            parent_dir = os.path.basename(os.path.dirname(path)) or os.path.dirname(path)
            display_label = '{} ({})'.format(label, parent_dir)
        counter = 2
        unique_label = display_label
        while unique_label in used_labels:
            unique_label = '{} #{}'.format(display_label, counter)
            counter += 1
        used_labels.add(unique_label)
        final_entries.append((unique_label, path))

    return final_entries


def _remember_custom_slicer(path):
    """保存用户手动选择的切片软件到持久化配置。"""
    if not _is_valid_slicer_path(path):
        return
    norm = os.path.normpath(str(path).strip())
    key = _normalize_path_key(norm)
    settings = _load_settings()
    custom_list = settings.get('custom_slicers', [])
    if not isinstance(custom_list, list):
        custom_list = []

    updated = [norm]
    for item in custom_list:
        if not item:
            continue
        item_norm = os.path.normpath(str(item).strip())
        if _normalize_path_key(item_norm) != key and _is_valid_slicer_path(item_norm):
            updated.append(item_norm)

    _save_settings({
        'last_slicer': norm,
        'custom_slicers': updated[:20],
    })


def _cleanup_old_slicer_temp_dirs(base_dir):
    """清理过期的切片临时导出批次。"""
    try:
        if not os.path.isdir(base_dir):
            return

        now = time.time()
        batches = []
        for name in os.listdir(base_dir):
            if not name.startswith('batch_'):
                continue
            full_path = os.path.join(base_dir, name)
            if not os.path.isdir(full_path):
                continue
            try:
                mtime = os.path.getmtime(full_path)
            except Exception:
                mtime = 0
            batches.append((mtime, full_path))

        batches.sort(key=lambda item: item[0], reverse=True)
        for index, (mtime, full_path) in enumerate(batches):
            if index >= SLICER_TEMP_MAX_BATCHES or (now - mtime) > SLICER_TEMP_MAX_AGE_SECONDS:
                shutil.rmtree(full_path, ignore_errors=True)
    except Exception:
        pass


def _create_slicer_temp_dir():
    """创建一个供本次发送切片软件使用的托管临时批次目录。"""
    base_dir = os.path.join(tempfile.gettempdir(), SLICER_TEMP_ROOT_NAME)
    os.makedirs(base_dir, exist_ok=True)
    _cleanup_old_slicer_temp_dirs(base_dir)

    stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    batch_name = 'batch_{}_{}'.format(stamp, uuid.uuid4().hex[:4])
    batch_dir = os.path.join(base_dir, batch_name)
    os.makedirs(batch_dir, exist_ok=True)
    return batch_dir


def _build_clean_subprocess_env():
    """移除 Fusion 嵌入式 Python/Qt 环境变量，避免影响外部切片软件启动。"""
    env = os.environ.copy()
    for key in _SUBPROCESS_ENV_REMOVE_KEYS:
        env.pop(key, None)
    return env


def _launch_slicer(slicer_path, file_paths, lang=LANG_ZH):
    """单次启动指定的切片软件，并将所有导出的模型文件一次性传入导入。"""
    if not _is_valid_slicer_path(slicer_path):
        raise RuntimeError(_tr(lang, 'err_slicer_path_invalid', path=slicer_path))

    normalized_files = [os.path.abspath(path) for path in file_paths if path and os.path.isfile(path)]
    if not normalized_files:
        raise RuntimeError(_tr(lang, 'err_no_files_for_slicer'))

    normalized_slicer = os.path.normpath(slicer_path)
    clean_env = _build_clean_subprocess_env()

    if sys.platform == 'darwin' and normalized_slicer.lower().endswith('.app') and os.path.isdir(normalized_slicer):
        cmd = ['open', '-a', normalized_slicer] + normalized_files
        subprocess.Popen(
            cmd,
            env=clean_env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
        )
        return

    cmd = [normalized_slicer] + normalized_files
    if sys.platform.startswith('win'):
        cmdline_len = len(subprocess.list2cmdline(cmd))
        if cmdline_len > 32000:
            raise RuntimeError(_tr(lang, 'err_win_cmdline_limit', length=cmdline_len))

    cwd = os.path.dirname(normalized_slicer)
    if not os.path.isdir(cwd):
        cwd = None

    popen_kwargs = {
        'cwd': cwd,
        'env': clean_env,
        'stdin': subprocess.DEVNULL,
        'stdout': subprocess.DEVNULL,
        'stderr': subprocess.DEVNULL,
        'close_fds': True,
    }
    if sys.platform.startswith('win'):
        popen_kwargs['creationflags'] = getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0)

    subprocess.Popen(cmd, **popen_kwargs)


# ----------------------------- 路径与几何辅助函数 -----------------------------

def _get_default_folder():
    """返回一个合理的默认保存目录，但不在这里创建任何文件。"""
    settings = _load_settings()
    saved_folder = settings.get('last_folder', '')
    if saved_folder and os.path.isdir(saved_folder):
        return saved_folder

    desktop = os.path.join(os.path.expanduser('~'), 'Desktop')
    if os.path.isdir(desktop):
        return desktop

    current = os.getcwd()
    if os.path.isdir(current):
        return current

    return ''


def _display_folder(folder, lang=LANG_ZH):
    """把目录转换为按钮上较容易阅读的文字。"""
    if not folder:
        return _tr(lang, 'folder_choose_btn')

    name = os.path.basename(os.path.normpath(folder))
    return name if name else folder


def _safe_filename(name, lang=LANG_ZH):
    """清理 Fusion 名称，使其可以安全地作为 Windows/macOS 文件名。"""
    cleaned = _INVALID_FILENAME_CHARS.sub('_', str(name or ''))
    cleaned = cleaned.replace('\n', '_').replace('\r', '_').strip(' .')
    if not cleaned:
        cleaned = _tr(lang, 'unnamed_part')
    return cleaned[:180]


def _safe_folder_name(name):
    """清理用户输入的子文件夹名称，确保它仍然是单个文件夹名称。"""
    cleaned = _INVALID_FILENAME_CHARS.sub('_', str(name or ''))
    cleaned = cleaned.replace('\n', '_').replace('\r', '_').strip(' .')
    cleaned = cleaned.strip('\\/')
    if not cleaned or cleaned in ('.', '..'):
        return ''
    return cleaned[:100]


def _unique_path(folder, base_name, used_paths, extension='stl', lang=LANG_ZH):
    """为本次导出生成指定格式且不重复的文件路径。"""
    extension = str(extension or 'stl').lstrip('.').lower()
    root_name = os.path.splitext(_safe_filename(base_name, lang=lang))[0]
    candidate = os.path.normpath(os.path.join(folder, root_name + '.' + extension))

    counter = 2
    while candidate.lower() in used_paths:
        candidate = os.path.normpath(
            os.path.join(folder, '{}_{}.{}'.format(root_name, counter, extension))
        )
        counter += 1

    used_paths.add(candidate.lower())
    return candidate


def _resolve_entity(entity, lang=LANG_ZH):
    """把 Fusion 选择对象转换成 (可导出几何, 显示名称, 隐藏对象)。"""
    occurrence = adsk.fusion.Occurrence.cast(entity)
    if occurrence:
        return occurrence, _safe_filename(occurrence.name, lang=lang), occurrence

    body = adsk.fusion.BRepBody.cast(entity)
    if body:
        parent = body.parentComponent
        parent_name = parent.name if parent else ''
        if parent_name:
            display_name = '{}-{}'.format(parent_name, body.name)
        else:
            display_name = body.name
        return body, _safe_filename(display_name, lang=lang), body

    component = adsk.fusion.Component.cast(entity)
    if component:
        return component, _safe_filename(component.name, lang=lang), component

    return None, '', None


def _hide_entity(entity):
    """关闭实体或零部件在浏览器中的可见性。"""
    body = adsk.fusion.BRepBody.cast(entity)
    if body:
        body.isLightBulbOn = False
        return True

    occurrence = adsk.fusion.Occurrence.cast(entity)
    if occurrence:
        occurrence.isLightBulbOn = False
        return True

    return False


def _normalize_quality_key(value):
    """将中英文或旧版精度值统一规整为 high / medium / low，默认 high。"""
    text = str(value or '').lower().strip()
    if text in ('low', 'l') or '低' in text or 'low' in text:
        return 'low'
    if text in ('medium', 'med', 'm') or '中' in text or 'medium' in text:
        return 'medium'
    return 'high'


def _get_quality_value(quality_key):
    """将精度标识映射到 Fusion API 枚举，默认高精度。"""
    normalized = _normalize_quality_key(quality_key)
    values = {
        'high': adsk.fusion.MeshRefinementSettings.MeshRefinementHigh,
        'medium': adsk.fusion.MeshRefinementSettings.MeshRefinementMedium,
        'low': adsk.fusion.MeshRefinementSettings.MeshRefinementLow,
    }
    return values.get(normalized, adsk.fusion.MeshRefinementSettings.MeshRefinementHigh)


def _get_format_info(label):
    """将格式文字转换为格式标识和文件扩展名。"""
    text = str(label or '').upper()
    if 'STEP' in text or 'STP' in text:
        return 'STEP', 'step'
    if '3MF' in text:
        return '3MF', '3mf'
    if 'OBJ' in text:
        return 'OBJ', 'obj'
    return 'STL', 'stl'


def _get_export_scope(label):
    """将中英文导出方式文字转换为 separate / whole。"""
    text = str(label or '').lower()
    if '整体' in text or '合并' in text or 'merged' in text or 'whole' in text:
        return 'whole'
    return 'separate'


def _get_action_mode(label):
    """将中英文输出去向文字转换为 slicer / local / both。"""
    text = str(label or '').lower()
    if text in ('slicer', 'local', 'both'):
        return text
    if ('本地' in text and '切片' in text) or ('locally' in text and 'slicer' in text):
        return 'both'
    if ('本地' in text and '切片' not in text) or ('local' in text and 'slicer' not in text):
        return 'local'
    return 'slicer'


def _get_lang_code(label):
    """将语言下拉项文字转换为 zh / en。"""
    text = str(label or '').lower().strip()
    if text == LANG_EN or 'english' in text:
        return LANG_EN
    return LANG_ZH


def _create_export_options(export_manager, format_name, geometry, lang=LANG_ZH):
    """根据格式创建 Fusion 对应的导出选项对象。"""
    if format_name == 'OBJ':
        creator = getattr(export_manager, 'createOBJExportOptions', None)
    elif format_name == '3MF':
        creator = getattr(export_manager, 'createC3MFExportOptions', None)
    else:
        creator = getattr(export_manager, 'createSTLExportOptions', None)

    if not creator:
        raise RuntimeError(_tr(lang, 'err_format_unsupported', fmt=format_name))

    options = creator(geometry)
    if not options:
        raise RuntimeError(_tr(lang, 'err_options_null', fmt=format_name))
    return options


def _export_geometry(export_manager, geometry, output_path, format_name, binary_format, quality_value, lang=LANG_ZH):
    """将一个 Fusion 几何对象导出为指定网格格式文件。"""
    options = _create_export_options(export_manager, format_name, geometry, lang=lang)
    options.filename = output_path
    options.sendToPrintUtility = False
    options.meshRefinement = quality_value
    if format_name == 'STL':
        options.isBinaryFormat = binary_format

    if not export_manager.execute(options):
        raise RuntimeError(_tr(lang, 'err_export_failed'))


def _collect_entity_world_bodies(entity, temp_brep_mgr):
    """收集实体或零部件实例在根装配世界坐标系下的临时 BRepBody 副本列表: [(name, transient_body), ...]。"""
    results = []

    body = adsk.fusion.BRepBody.cast(entity)
    if body:
        if not getattr(body, 'isSolid', True):
            return results
        ctx = getattr(body, 'assemblyContext', None)
        native = getattr(body, 'nativeObject', None) or body
        copied = temp_brep_mgr.copy(native)
        if ctx is not None:
            matrix = getattr(ctx, 'transform2', None) or getattr(ctx, 'transform', None)
            if matrix is not None:
                temp_brep_mgr.transform(copied, matrix)
        results.append((getattr(body, 'name', '') or 'Body', copied))
        return results

    occ = adsk.fusion.Occurrence.cast(entity)
    if occ:
        def _walk_occurrence(curr_occ, include_hidden=False):
            comp = curr_occ.component
            if comp:
                matrix = getattr(curr_occ, 'transform2', None) or getattr(curr_occ, 'transform', None)
                for b in comp.bRepBodies:
                    if not getattr(b, 'isSolid', True):
                        continue
                    if not include_hidden:
                        try:
                            proxy = b.createForAssemblyContext(curr_occ)
                            if proxy and not proxy.isVisible:
                                continue
                        except Exception:
                            if not getattr(b, 'isLightBulbOn', True):
                                continue
                    copied = temp_brep_mgr.copy(b)
                    if matrix is not None:
                        temp_brep_mgr.transform(copied, matrix)
                    results.append((getattr(b, 'name', '') or 'Body', copied))
            for child in curr_occ.childOccurrences:
                if not include_hidden and not getattr(child, 'isLightBulbOn', True):
                    continue
                _walk_occurrence(child, include_hidden=include_hidden)

        _walk_occurrence(occ, include_hidden=False)
        # 若用户专门选中了处于隐藏状态的零部件，兜底收集其全部实体避免导空。
        if not results:
            _walk_occurrence(occ, include_hidden=True)
        return results

    comp = adsk.fusion.Component.cast(entity)
    if comp:
        for b in comp.bRepBodies:
            if not getattr(b, 'isSolid', True):
                continue
            results.append((getattr(b, 'name', '') or 'Body', temp_brep_mgr.copy(b)))
        return results

    return results


def _add_transient_body_to_component(target_comp, transient_body, design_type, body_name=''):
    """将内存临时 BRepBody 写入目标组件，兼容直接建模与参数化模式。"""
    new_body = None
    if design_type == adsk.fusion.DesignTypes.DirectDesignType:
        new_body = target_comp.bRepBodies.add(transient_body)
    else:
        base_feat = target_comp.features.baseFeatures.add()
        base_feat.startEdit()
        try:
            new_body = target_comp.bRepBodies.add(transient_body, base_feat)
        finally:
            base_feat.finishEdit()

    if new_body and body_name:
        try:
            new_body.name = body_name
        except Exception:
            pass
    return new_body


def _clear_component_contents(comp):
    """清空临时文档根组件中的实体和子零部件，便于同一批次复用同一个临时文档。"""
    try:
        while comp.occurrences.count > 0:
            comp.occurrences.item(comp.occurrences.count - 1).deleteMe()
    except Exception:
        pass
    try:
        while comp.bRepBodies.count > 0:
            comp.bRepBodies.item(comp.bRepBodies.count - 1).deleteMe()
    except Exception:
        pass


def _export_step_groups_in_temp_doc(temp_design, grouped_bodies, output_path, lang=LANG_ZH):
    """在已打开的临时文档中写入实体集合并导出单个 STEP 文件。"""
    temp_root = temp_design.rootComponent
    _clear_component_contents(temp_root)

    added_count = 0
    design_type = temp_design.designType
    if len(grouped_bodies) == 1:
        # 单个独立实体直接放在根组件下，避免多余的嵌套装配层级。
        _, bodies = grouped_bodies[0]
        for b_name, transient_body in bodies:
            _add_transient_body_to_component(temp_root, transient_body, design_type, b_name)
            added_count += 1
    else:
        # 多选合并导出时，每个选中对象建一个命名子零部件，兼顾精准装配位姿与清晰结构名。
        identity = adsk.core.Matrix3D.create()
        for group_name, bodies in grouped_bodies:
            if not bodies:
                continue
            sub_occ = temp_root.occurrences.addNewComponent(identity)
            sub_comp = sub_occ.component
            if group_name:
                try:
                    sub_comp.name = group_name
                except Exception:
                    pass
            for b_name, transient_body in bodies:
                _add_transient_body_to_component(sub_comp, transient_body, design_type, b_name)
                added_count += 1

    if added_count == 0:
        raise RuntimeError(_tr(lang, 'err_step_no_bodies'))

    try:
        adsk.doEvents()
    except Exception:
        pass

    step_export_mgr = temp_design.exportManager
    creator = getattr(step_export_mgr, 'createSTEPExportOptions', None)
    if not creator:
        raise RuntimeError(_tr(lang, 'err_format_unsupported', fmt='STEP'))

    # 1-arg 导出整个临时文档，兼容全版本 Fusion 360。
    try:
        options = creator(output_path)
    except Exception:
        options = creator(output_path, temp_root)

    if not options:
        raise RuntimeError(_tr(lang, 'err_options_null', fmt='STEP'))
    if not step_export_mgr.execute(options):
        raise RuntimeError(_tr(lang, 'err_export_failed'))
    if not (os.path.isfile(output_path) and os.path.getsize(output_path) > 0):
        raise RuntimeError(_tr(lang, 'err_export_failed'))


def _try_direct_component_step_export(export_manager, occ_or_comp, output_path):
    """对非外部引用的零部件尝试直接导出 STEP，成功且生成非空文件返回 True。"""
    occ = adsk.fusion.Occurrence.cast(occ_or_comp)
    if occ is not None:
        if getattr(occ, 'isReferencedComponent', False):
            return False
        comp = occ.component
    else:
        comp = adsk.fusion.Component.cast(occ_or_comp)

    if comp is None:
        return False

    creator = getattr(export_manager, 'createSTEPExportOptions', None)
    if not creator:
        return False

    try:
        options = creator(output_path, comp)
        if not options:
            return False
        if export_manager.execute(options) and os.path.isfile(output_path) and os.path.getsize(output_path) > 0:
            return True
    except Exception:
        pass
    return False


def _run_deferred_step_job(job):
    """在命令生命周期结束后于 Fusion 主线程安全执行 STEP 导出任务。"""
    global _last_folder
    lang = job['lang']
    try:
        orig_doc = job.get('orig_doc') or _app.activeDocument
        orig_design = job.get('orig_design')
        export_manager = orig_design.exportManager if orig_design else None

        successes = []
        exported_hide_targets = []
        failures = list(job['initial_failures'])
        warnings = []
        hidden_count = 0

        # 每个 task: {'label': str, 'output_path': str, 'direct_entity': entity_or_None,
        #             'groups': [(name, [(b_name, transient_body), ...]), ...],
        #             'hide_targets': [(display_name, hide_target), ...]}
        pending_temp_tasks = []

        for task in job['tasks']:
            direct_entity = task.get('direct_entity')
            if direct_entity is not None and export_manager is not None:
                if _try_direct_component_step_export(export_manager, direct_entity, task['output_path']):
                    successes.append(task['output_path'])
                    exported_hide_targets.extend(task['hide_targets'])
                    continue
            pending_temp_tasks.append(task)

        if pending_temp_tasks:
            temp_doc = None
            try:
                # 必须使用默认可见文档（visible=False 在 Fusion API 中未实现会报 Error 5）。
                temp_doc = _app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
                if not temp_doc:
                    raise RuntimeError(_tr(lang, 'err_step_temp_doc'))

                temp_design = adsk.fusion.Design.cast(
                    temp_doc.products.itemByProductType('DesignProductType')
                ) or adsk.fusion.Design.cast(_app.activeProduct)
                if not temp_design:
                    raise RuntimeError(_tr(lang, 'err_step_temp_doc'))

                try:
                    temp_design.designType = adsk.fusion.DesignTypes.DirectDesignType
                except Exception:
                    pass

                for task in pending_temp_tasks:
                    try:
                        _export_step_groups_in_temp_doc(
                            temp_design,
                            task['groups'],
                            task['output_path'],
                            lang=lang,
                        )
                        successes.append(task['output_path'])
                        exported_hide_targets.extend(task['hide_targets'])
                    except Exception as task_err:
                        failures.append((task['label'], str(task_err)))
            except Exception as doc_err:
                for task in pending_temp_tasks:
                    failures.append((task['label'], str(doc_err)))
            finally:
                if temp_doc:
                    try:
                        temp_doc.close(False)
                    except Exception:
                        pass
                if orig_doc:
                    try:
                        orig_doc.activate()
                    except Exception:
                        pass
                try:
                    adsk.doEvents()
                except Exception:
                    pass

        send_to_slicer = job['send_to_slicer']
        slicer_label = job['slicer_label']
        slicer_path = job['slicer_path']
        slicer_launched = False
        slicer_error = ''
        if send_to_slicer and successes:
            try:
                _launch_slicer(slicer_path, successes, lang=lang)
                slicer_launched = True
            except Exception as launch_err:
                slicer_error = str(launch_err)
                failures.append((
                    _tr(lang, 'err_launch_slicer_item', name=slicer_label or slicer_path),
                    slicer_error,
                ))

        hide_after_export = job['hide_after_export']
        allow_hide = hide_after_export and (not send_to_slicer or slicer_launched)
        if allow_hide:
            for display_name, hide_target in exported_hide_targets:
                if not hide_target:
                    continue
                try:
                    if _hide_entity(hide_target):
                        hidden_count += 1
                    else:
                        warnings.append((display_name, _tr(lang, 'warn_no_lightbulb')))
                except Exception as hide_error:
                    warnings.append((display_name, _tr(lang, 'warn_hide_failed', err=hide_error)))

        if job['save_locally'] and job['base_folder'] and os.path.isdir(job['base_folder']):
            _last_folder = job['base_folder']
        _save_settings(job['settings_updates'])

        _show_result_summary(
            lang=lang,
            action_mode=job['action_mode'],
            format_name='STEP',
            binary_format=False,
            export_scope=job['export_scope'],
            quality_key=job['quality_key'],
            save_locally=job['save_locally'],
            export_folder=job['export_folder'],
            subfolder_name=job['subfolder_name'],
            send_to_slicer=send_to_slicer,
            slicer_launched=slicer_launched,
            slicer_label=slicer_label,
            slicer_path=slicer_path,
            slicer_error=slicer_error,
            hide_after_export=hide_after_export,
            hidden_count=hidden_count,
            successes=successes,
            failures=failures,
            warnings=warnings,
        )
    except Exception:
        if _ui:
            _ui.messageBox(_tr(lang, 'err_execute', err=traceback.format_exc()))


def _show_result_summary(
    lang,
    action_mode,
    format_name,
    binary_format,
    export_scope,
    quality_key,
    save_locally,
    export_folder,
    subfolder_name,
    send_to_slicer,
    slicer_launched,
    slicer_label,
    slicer_path,
    slicer_error,
    hide_after_export,
    hidden_count,
    successes,
    failures,
    warnings,
):
    """统一格式化并弹出导出 / 发送切片结果摘要。"""
    if action_mode == 'slicer' and slicer_launched and not failures and not warnings:
        return

    format_summary = format_name
    if format_name == 'STL':
        format_summary += _tr(lang, 'sum_stl_bin') if binary_format else _tr(lang, 'sum_stl_ascii')
    scope_summary = _tr(lang, 'sum_scope_whole') if export_scope == 'whole' else _tr(lang, 'sum_scope_separate')
    quality_summary = _tr(lang, 'quality_short_' + quality_key)
    action_title = _tr(lang, 'sum_action_slicer') if action_mode == 'slicer' else _tr(lang, 'sum_action_export')
    clean_folder = os.path.normpath(export_folder) if export_folder else ''
    folder_display = clean_folder if save_locally else _tr(lang, 'sum_folder_temp', folder=clean_folder)
    meta_line = (
        _tr(lang, 'sum_meta_cad', fmt=format_summary, scope=scope_summary)
        if format_name == 'STEP'
        else _tr(lang, 'sum_meta', fmt=format_summary, scope=scope_summary, quality=quality_summary)
    )
    lines = [
        _tr(lang, 'sum_done', action=action_title, ok=len(successes), fail=len(failures)),
        meta_line,
        _tr(lang, 'sum_folder', folder=folder_display),
    ]

    if subfolder_name:
        lines.append(_tr(lang, 'sum_subfolder', name=subfolder_name))

    if send_to_slicer:
        if slicer_launched:
            lines.append(_tr(lang, 'sum_slicer_ok', label=slicer_label, path=slicer_path))
        else:
            lines.append(_tr(lang, 'sum_slicer_fail', reason=slicer_error or _tr(lang, 'sum_slicer_no_files')))

    if hide_after_export:
        lines.append(_tr(lang, 'sum_hidden', count=hidden_count))

    sep = '：' if lang == LANG_ZH else ': '
    if successes:
        lines.append(_tr(lang, 'sum_files_hdr'))
        for path in successes[:20]:
            lines.append('  ' + os.path.normpath(path))
        if len(successes) > 20:
            lines.append(_tr(lang, 'sum_files_more', count=len(successes) - 20))

    if failures:
        lines.append(_tr(lang, 'sum_fail_hdr'))
        for name, reason in failures[:20]:
            lines.append('  {}{}{}'.format(name, sep, reason))
        if len(failures) > 20:
            lines.append(_tr(lang, 'sum_fail_more', count=len(failures) - 20))

    if warnings:
        lines.append(_tr(lang, 'sum_warn_hdr'))
        for name, reason in warnings[:20]:
            lines.append('  {}{}{}'.format(name, sep, reason))
        if len(warnings) > 20:
            lines.append(_tr(lang, 'sum_warn_more', count=len(warnings) - 20))

    _ui.messageBox('\n'.join(lines))


def _merge_binary_stl_files(input_paths, output_path, lang=LANG_ZH):
    """合并多个二进制 STL 文件，同时重新计算三角形数量。"""
    file_info = []
    total_triangles = 0

    for path in input_paths:
        with open(path, 'rb') as source:
            data_header = source.read(84)
            if len(data_header) < 84:
                raise RuntimeError(_tr(lang, 'err_stl_header', path=path))
            triangle_count = struct.unpack('<I', data_header[80:84])[0]
            expected_size = 84 + triangle_count * 50
            source.seek(0, os.SEEK_END)
            if source.tell() < expected_size:
                raise RuntimeError(_tr(lang, 'err_stl_body', path=path))
            file_info.append((path, triangle_count))
            total_triangles += triangle_count

    if total_triangles > 0xFFFFFFFF:
        raise RuntimeError(_tr(lang, 'err_stl_tri_limit'))

    temporary_output = output_path + '.tmp'
    try:
        with open(temporary_output, 'wb') as target:
            header = bytearray(80)
            header_text = b'FusionQuickSlice merged STL'
            header[:len(header_text)] = header_text
            target.write(header)
            target.write(struct.pack('<I', total_triangles))

            for path, triangle_count in file_info:
                remaining = triangle_count * 50
                with open(path, 'rb') as source:
                    source.seek(84)
                    while remaining:
                        chunk = source.read(min(1024 * 1024, remaining))
                        if not chunk:
                            raise RuntimeError(_tr(lang, 'err_stl_eof', path=path))
                        target.write(chunk)
                        remaining -= len(chunk)
        os.replace(temporary_output, output_path)
    finally:
        if os.path.exists(temporary_output):
            os.remove(temporary_output)


def _merge_ascii_stl_files(input_paths, output_path):
    """合并多个 ASCII STL 文件，并生成一个新的 solid 包装。"""
    temporary_output = output_path + '.tmp'
    try:
        with open(temporary_output, 'w', encoding='ascii', errors='replace', newline='\n') as target:
            target.write('solid FusionQuickSlice_Merged\n')
            for path in input_paths:
                with open(path, 'r', encoding='ascii', errors='replace') as source:
                    for line in source:
                        stripped = line.strip().lower()
                        if stripped.startswith('solid') or stripped.startswith('endsolid'):
                            continue
                        target.write(line.rstrip('\r\n') + '\n')
            target.write('endsolid FusionQuickSlice_Merged\n')
        os.replace(temporary_output, output_path)
    finally:
        if os.path.exists(temporary_output):
            os.remove(temporary_output)


def _merge_stl_files(input_paths, output_path, binary_format, lang=LANG_ZH):
    """根据编码方式合并多个 STL 临时文件。"""
    if not input_paths:
        raise RuntimeError(_tr(lang, 'err_stl_empty'))
    if binary_format:
        _merge_binary_stl_files(input_paths, output_path, lang=lang)
    else:
        _merge_ascii_stl_files(input_paths, output_path)


# ----------------------------- 事件处理器 -----------------------------

class ExportCommandCreatedHandler(adsk.core.CommandCreatedEventHandler):
    """处理工具栏按钮点击并建立统一命令面板。"""

    def __init__(self):
        super().__init__()

    def notify(self, args):
        lang = _resolve_language()
        try:
            command = adsk.core.Command.cast(args.command)
            session = ExportSession(command)
            _sessions.append(session)
            session.initialize()
        except Exception:
            if _ui:
                _ui.messageBox(_tr(lang, 'err_open_dialog', err=traceback.format_exc()))


class ExportExecuteHandler(adsk.core.CommandEventHandler):
    """处理命令确认后的导出或发送切片操作。"""

    def __init__(self, session):
        super().__init__()
        self.session = session

    def notify(self, args):
        self.session.execute()


class ExportInputChangedHandler(adsk.core.InputChangedEventHandler):
    """处理面板中各类输入变化与按钮点击。"""

    def __init__(self, session):
        super().__init__()
        self.session = session

    def notify(self, args):
        self.session.input_changed(args)


class ExportValidateInputsHandler(adsk.core.ValidateInputsEventHandler):
    """控制确定按钮是否可用。"""

    def __init__(self, session):
        super().__init__()
        self.session = session

    def notify(self, args):
        self.session.validate_inputs(args)


class ExportDestroyHandler(adsk.core.CommandEventHandler):
    """命令关闭时释放会话引用，并在确认完成时触发延迟 STEP 导出事件。"""

    def __init__(self, session):
        super().__init__()
        self.session = session

    def notify(self, args):
        self.session.destroy(args)


class StepExportCustomEventHandler(adsk.core.CustomEventHandler):
    """在命令生命周期外安全执行 STEP 临时文档导出。"""

    def __init__(self):
        super().__init__()

    def notify(self, args):
        try:
            job_id = getattr(args, 'additionalInfo', '')
            job = _pending_step_jobs.pop(job_id, None)
            if job:
                _run_deferred_step_job(job)
        except Exception:
            if _ui:
                _ui.messageBox(_tr(_resolve_language(), 'err_execute', err=traceback.format_exc()))


# ----------------------------- 统一命令会话实现 -----------------------------

class ExportSession:
    """保存一次导出 / 发送切片命令的输入值和事件处理器。"""

    def __init__(self, command):
        self.command = command
        self.settings = _load_settings()
        self.lang = _resolve_language(self.settings)

        self.folder = _last_folder if _last_folder and os.path.isdir(_last_folder) else _get_default_folder()
        self.slicer_entries = _build_slicer_entries(self.settings)

        self.selection_input = None
        self.action_mode_input = None
        self.slicer_select_input = None
        self.slicer_browse_button = None
        self.folder_button = None
        self.create_subfolder_input = None
        self.subfolder_name_input = None
        self.format_input = None
        self.export_scope_input = None
        self.quality_input = None
        self.binary_input = None
        self.hide_input = None
        self.language_input = None
        self.help_text_input = None

        self._folder_dialog_open = False
        self._slicer_dialog_open = False
        self._updating_language = False
        self._format_includes_step = None
        self._pending_step_job = None

        self.handlers = []

    def _t(self, key, **kwargs):
        return _tr(self.lang, key, **kwargs)

    def _current_action_mode(self):
        if not self.action_mode_input or not self.action_mode_input.selectedItem:
            return 'slicer'
        return _get_action_mode(self.action_mode_input.selectedItem.name)

    def _current_format_name(self):
        if not self.format_input or not self.format_input.selectedItem:
            return 'STL'
        fmt, _ = _get_format_info(self.format_input.selectedItem.name)
        return fmt

    def _current_scope(self):
        if not self.export_scope_input or not self.export_scope_input.selectedItem:
            return 'separate'
        return _get_export_scope(self.export_scope_input.selectedItem.name)

    def _current_quality_key(self):
        if not self.quality_input or not self.quality_input.selectedItem:
            return 'high'
        return _normalize_quality_key(self.quality_input.selectedItem.name)

    def _should_send_to_slicer(self):
        return self._current_action_mode() in ('slicer', 'both')

    def _should_save_to_local_folder(self):
        return self._current_action_mode() in ('local', 'both')

    def _get_selected_slicer_info(self):
        if not self.slicer_select_input or not self.slicer_entries:
            return '', ''
        selected = self.slicer_select_input.selectedItem
        if not selected:
            return '', ''
        for label, path in self.slicer_entries:
            if label == selected.name:
                return label, path
        return '', ''

    def _populate_action_dropdown(self, selected_mode):
        self.action_mode_input.listItems.clear()
        for mode_key, text_key in (
            ('slicer', 'action_slicer'),
            ('local', 'action_local'),
            ('both', 'action_both'),
        ):
            self.action_mode_input.listItems.add(self._t(text_key), mode_key == selected_mode, '')

    def _populate_format_dropdown(self, selected_fmt, allow_step=True):
        if not allow_step and selected_fmt == 'STEP':
            selected_fmt = 'STL'
        choices = [
            ('STL', 'format_stl'),
            ('3MF', 'format_3mf'),
            ('OBJ', 'format_obj'),
        ]
        if allow_step:
            choices.append(('STEP', 'format_step'))
        self.format_input.listItems.clear()
        for fmt_key, text_key in choices:
            self.format_input.listItems.add(self._t(text_key), fmt_key == selected_fmt, '')
        self._format_includes_step = allow_step

    def _populate_scope_dropdown(self, selected_scope):
        self.export_scope_input.listItems.clear()
        self.export_scope_input.listItems.add(self._t('scope_separate'), selected_scope != 'whole', '')
        self.export_scope_input.listItems.add(self._t('scope_whole'), selected_scope == 'whole', '')

    def _populate_quality_dropdown(self, selected_quality_key):
        self.quality_input.listItems.clear()
        for q_key, text_key in (
            ('high', 'quality_high'),
            ('medium', 'quality_medium'),
            ('low', 'quality_low'),
        ):
            self.quality_input.listItems.add(self._t(text_key), q_key == selected_quality_key, '')

    def _populate_slicer_dropdown(self, preferred_path=''):
        if not self.slicer_select_input:
            return

        self.slicer_select_input.listItems.clear()
        if not self.slicer_entries:
            self.slicer_select_input.listItems.add(self._t('slicer_placeholder'), True, '')
            self.slicer_select_input.tooltip = self._t('slicer_empty_tip')
            if self.slicer_browse_button:
                self.slicer_browse_button.tooltip = self._t('slicer_browse_tip_empty')
            return

        target_key = _normalize_path_key(preferred_path or self.settings.get('last_slicer', ''))
        selected_index = 0
        if target_key:
            for idx, (_, path) in enumerate(self.slicer_entries):
                if _normalize_path_key(path) == target_key:
                    selected_index = idx
                    break

        for idx, (label, _) in enumerate(self.slicer_entries):
            self.slicer_select_input.listItems.add(label, idx == selected_index, '')

        self._update_slicer_tooltips()

    def _update_slicer_tooltips(self):
        label, path = self._get_selected_slicer_info()
        if path:
            if self.slicer_select_input:
                self.slicer_select_input.tooltip = self._t('slicer_selected_tip', label=label, path=path)
            if self.slicer_browse_button:
                self.slicer_browse_button.tooltip = self._t('slicer_browse_tip_selected', path=path)
        else:
            if self.slicer_select_input:
                self.slicer_select_input.tooltip = self._t('slicer_empty_tip')
            if self.slicer_browse_button:
                self.slicer_browse_button.tooltip = self._t('slicer_browse_tip_empty')

    def _apply_language_to_inputs(self, preserve_state=True):
        """将当前语言实时应用到面板所有标签、下拉选项、按钮与提示文字。"""
        self._updating_language = True
        try:
            if preserve_state:
                cur_action = self._current_action_mode()
                cur_fmt = self._current_format_name()
                cur_scope = self._current_scope()
                cur_quality = self._current_quality_key()
                _, cur_slicer_path = self._get_selected_slicer_info()
            else:
                cur_action = _get_action_mode(self.settings.get('last_action', 'slicer'))
                cur_fmt = str(self.settings.get('last_format', self.settings.get('slicer_format', 'STL'))).upper()
                if cur_fmt not in ('STL', '3MF', 'OBJ', 'STEP'):
                    cur_fmt = 'STL'
                cur_scope = self.settings.get('last_scope', self.settings.get('slicer_scope', 'separate'))
                cur_quality = _normalize_quality_key(
                    self.settings.get('last_quality', self.settings.get('slicer_quality', 'high'))
                )
                cur_slicer_path = self.settings.get('last_slicer', '')

            label_pairs = (
                (self.selection_input, 'selection_label'),
                (self.action_mode_input, 'action_label'),
                (self.slicer_select_input, 'slicer_label'),
                (self.slicer_browse_button, 'slicer_browse_label'),
                (self.folder_button, 'folder_label'),
                (self.create_subfolder_input, 'subfolder_check_label'),
                (self.subfolder_name_input, 'subfolder_name_label'),
                (self.format_input, 'format_label'),
                (self.export_scope_input, 'scope_label'),
                (self.quality_input, 'quality_label'),
                (self.binary_input, 'binary_label'),
                (self.hide_input, 'hide_label'),
                (self.language_input, 'language_label'),
            )
            for ctrl, key in label_pairs:
                if ctrl:
                    try:
                        ctrl.name = self._t(key)
                    except Exception:
                        pass

            if self.selection_input:
                try:
                    self.selection_input.commandPrompt = self._t('selection_prompt')
                except Exception:
                    pass

            self._populate_action_dropdown(cur_action)
            self._populate_slicer_dropdown(preferred_path=cur_slicer_path)
            self._populate_format_dropdown(cur_fmt, allow_step=(cur_action in ('local', 'both')))
            self._populate_scope_dropdown(cur_scope)
            self._populate_quality_dropdown(cur_quality)

            if self.action_mode_input:
                self.action_mode_input.tooltip = self._t('action_tooltip')
            if self.slicer_browse_button:
                self.slicer_browse_button.text = self._t('slicer_browse_btn')
            if self.folder_button:
                self.folder_button.text = _display_folder(self.folder, lang=self.lang)
                self.folder_button.tooltip = self.folder or self._t('folder_choose_tip')
            if self.create_subfolder_input:
                self.create_subfolder_input.tooltip = self._t('subfolder_check_tip')
            if self.subfolder_name_input:
                if self.subfolder_name_input.value in ('模型导出', 'MeshExport', ''):
                    self.subfolder_name_input.value = self._t('subfolder_name_default')
                self.subfolder_name_input.tooltip = self._t('subfolder_name_tip')
            if self.quality_input:
                self.quality_input.tooltip = self._t('quality_tip')
            if self.binary_input:
                self.binary_input.tooltip = self._t('binary_tip')
            if self.hide_input:
                self.hide_input.tooltip = self._t('hide_tip')
            if self.language_input:
                self.language_input.tooltip = self._t('language_tip')

            self._update_slicer_tooltips()
            self._update_dynamic_visibility()
            _sync_command_definition_language(self.lang)
        finally:
            self._updating_language = False

    def _update_dynamic_visibility(self):
        """根据当前输出去向、子文件夹开关和格式联动更新各控件显示与提示。"""
        action_mode = self._current_action_mode()
        show_slicer = action_mode in ('slicer', 'both')
        show_folder = action_mode in ('local', 'both')

        # STEP 仅在保存到本地（local / both）时提供；切回纯发切片模式时自动切回 STL。
        if self.format_input and self._format_includes_step != show_folder:
            cur_fmt = self._current_format_name()
            self._populate_format_dropdown(cur_fmt, allow_step=show_folder)

        if self.slicer_select_input:
            self.slicer_select_input.isVisible = show_slicer
        if self.slicer_browse_button:
            self.slicer_browse_button.isVisible = show_slicer

        if self.folder_button:
            self.folder_button.isVisible = show_folder
        if self.create_subfolder_input:
            self.create_subfolder_input.isVisible = show_folder
        if self.subfolder_name_input:
            self.subfolder_name_input.isVisible = bool(
                show_folder and self.create_subfolder_input and self.create_subfolder_input.value
            )

        format_name = self._current_format_name()

        # STEP 为精确 CAD 实体格式，无需网格细分精度与二进制 STL 开关。
        if self.quality_input:
            self.quality_input.isVisible = format_name != 'STEP'

        if self.binary_input:
            self.binary_input.isVisible = bool(show_folder and format_name == 'STL')

        if self.export_scope_input:
            if format_name in ('STL', 'STEP'):
                self.export_scope_input.tooltip = self._t('scope_tip_supported', fmt=format_name)
            else:
                self.export_scope_input.tooltip = self._t('scope_tip_non_whole', fmt=format_name)

        if self.help_text_input:
            if action_mode == 'slicer':
                help_msg = self._t('help_slicer')
            elif action_mode == 'both':
                help_msg = self._t('help_both')
            else:
                help_msg = self._t('help_local')
            try:
                self.help_text_input.text = help_msg
            except Exception:
                pass

    def initialize(self):
        """创建统一命令面板并连接事件。"""
        inputs = self.command.commandInputs

        self.selection_input = inputs.addSelectionInput(
            SELECTION_INPUT_ID,
            self._t('selection_label'),
            self._t('selection_prompt'),
        )
        self.selection_input.addSelectionFilter('SolidBodies')
        self.selection_input.addSelectionFilter('Occurrences')
        self.selection_input.setSelectionLimits(1, 0)
        try:
            self.selection_input.hasFocus = True
        except Exception:
            pass

        self.action_mode_input = inputs.addDropDownCommandInput(
            ACTION_MODE_INPUT_ID,
            self._t('action_label'),
            adsk.core.DropDownStyles.TextListDropDownStyle,
        )

        self.slicer_select_input = inputs.addDropDownCommandInput(
            SLICER_SELECT_INPUT_ID,
            self._t('slicer_label'),
            adsk.core.DropDownStyles.TextListDropDownStyle,
        )
        self.slicer_browse_button = inputs.addBoolValueInput(
            SLICER_BROWSE_BUTTON_ID,
            self._t('slicer_browse_label'),
            False,
            '',
            False,
        )

        self.folder_button = inputs.addBoolValueInput(
            FOLDER_BUTTON_ID,
            self._t('folder_label'),
            False,
            '',
            False,
        )

        self.create_subfolder_input = inputs.addBoolValueInput(
            CREATE_SUBFOLDER_INPUT_ID,
            self._t('subfolder_check_label'),
            True,
            '',
            False,
        )

        self.subfolder_name_input = inputs.addStringValueInput(
            SUBFOLDER_NAME_INPUT_ID,
            self._t('subfolder_name_label'),
            self._t('subfolder_name_default'),
        )
        self.subfolder_name_input.isVisible = False

        self.format_input = inputs.addDropDownCommandInput(
            FORMAT_INPUT_ID,
            self._t('format_label'),
            adsk.core.DropDownStyles.TextListDropDownStyle,
        )

        self.export_scope_input = inputs.addDropDownCommandInput(
            EXPORT_SCOPE_INPUT_ID,
            self._t('scope_label'),
            adsk.core.DropDownStyles.TextListDropDownStyle,
        )

        self.quality_input = inputs.addDropDownCommandInput(
            QUALITY_INPUT_ID,
            self._t('quality_label'),
            adsk.core.DropDownStyles.TextListDropDownStyle,
        )

        saved_binary = bool(self.settings.get('last_binary', True))
        self.binary_input = inputs.addBoolValueInput(
            BINARY_INPUT_ID,
            self._t('binary_label'),
            True,
            '',
            saved_binary,
        )

        saved_hide = bool(self.settings.get('last_hide_after', self.settings.get('slicer_hide_after', False)))
        self.hide_input = inputs.addBoolValueInput(
            HIDE_INPUT_ID,
            self._t('hide_label'),
            True,
            '',
            saved_hide,
        )

        self.language_input = inputs.addDropDownCommandInput(
            LANGUAGE_INPUT_ID,
            self._t('language_label'),
            adsk.core.DropDownStyles.TextListDropDownStyle,
        )
        for code, display in LANG_CHOICES:
            self.language_input.listItems.add(display, code == self.lang, '')

        self.help_text_input = inputs.addTextBoxCommandInput(
            HELP_TEXT_INPUT_ID,
            '',
            '',
            3,
            True,
        )

        self._apply_language_to_inputs(preserve_state=False)

        execute_handler = ExportExecuteHandler(self)
        input_changed_handler = ExportInputChangedHandler(self)
        validate_handler = ExportValidateInputsHandler(self)
        destroy_handler = ExportDestroyHandler(self)

        self.command.execute.add(execute_handler)
        self.command.inputChanged.add(input_changed_handler)
        self.command.validateInputs.add(validate_handler)
        self.command.destroy.add(destroy_handler)

        self.handlers.extend([
            execute_handler,
            input_changed_handler,
            validate_handler,
            destroy_handler,
        ])

    def _browse_slicer_executable(self):
        if self._slicer_dialog_open:
            return
        self._slicer_dialog_open = True
        try:
            file_dialog = _ui.createFileDialog()
            file_dialog.isMultiSelectEnabled = False
            file_dialog.title = self._t('dlg_slicer_title')
            if sys.platform.startswith('win'):
                file_dialog.filter = self._t('dlg_slicer_filter_win')
            elif sys.platform == 'darwin':
                file_dialog.filter = self._t('dlg_slicer_filter_mac')

            _, current_path = self._get_selected_slicer_info()
            if current_path:
                initial_dir = os.path.dirname(current_path)
                if os.path.isdir(initial_dir):
                    file_dialog.initialDirectory = initial_dir

            result = file_dialog.showOpen()
            if result == adsk.core.DialogResults.DialogOK:
                picked_path = file_dialog.filename
                if _is_valid_slicer_path(picked_path):
                    _remember_custom_slicer(picked_path)
                    self.settings = _load_settings()
                    self.slicer_entries = _build_slicer_entries(self.settings)
                    self._populate_slicer_dropdown(preferred_path=picked_path)
                else:
                    _ui.messageBox(self._t('err_invalid_slicer_pick', path=picked_path))
        except Exception:
            if _ui:
                _ui.messageBox(self._t('err_pick_slicer', err=traceback.format_exc()))
        finally:
            self._slicer_dialog_open = False

    def input_changed(self, args):
        if self._updating_language:
            return
        try:
            changed_input = args.input

            if changed_input.id == LANGUAGE_INPUT_ID:
                selected = self.language_input.selectedItem
                new_lang = _get_lang_code(selected.name if selected else LANG_ZH)
                if new_lang != self.lang:
                    self.lang = new_lang
                    _save_settings({'last_lang': self.lang})
                    self._apply_language_to_inputs(preserve_state=True)
                return

            if changed_input.id in (
                ACTION_MODE_INPUT_ID,
                CREATE_SUBFOLDER_INPUT_ID,
                FORMAT_INPUT_ID,
                EXPORT_SCOPE_INPUT_ID,
            ):
                self._update_dynamic_visibility()
                return

            if changed_input.id == SLICER_SELECT_INPUT_ID:
                self._update_slicer_tooltips()
                return

            if changed_input.id == SLICER_BROWSE_BUTTON_ID:
                changed_input.value = False
                self._browse_slicer_executable()
                return

            if changed_input.id != FOLDER_BUTTON_ID or self._folder_dialog_open:
                return

            changed_input.value = False
            self._folder_dialog_open = True

            folder_dialog = _ui.createFolderDialog()
            folder_dialog.title = self._t('dlg_folder_title')
            if self.folder and os.path.isdir(self.folder):
                folder_dialog.initialDirectory = self.folder

            result = folder_dialog.showDialog()
            if result == adsk.core.DialogResults.DialogOK:
                selected_folder = folder_dialog.folder
                if selected_folder and os.path.isdir(selected_folder):
                    self.folder = selected_folder
                    changed_input.text = _display_folder(selected_folder, lang=self.lang)
                    changed_input.tooltip = selected_folder
                    global _last_folder
                    _last_folder = selected_folder
                    _save_settings({'last_folder': selected_folder})
        except Exception:
            if _ui:
                _ui.messageBox(self._t('err_input_changed', err=traceback.format_exc()))
        finally:
            self._folder_dialog_open = False

    def validate_inputs(self, args):
        args.areInputsValid = True

        if not self.selection_input or self.selection_input.selectionCount < 1:
            args.areInputsValid = False
            return

        if self._should_send_to_slicer():
            _, slicer_path = self._get_selected_slicer_info()
            if not _is_valid_slicer_path(slicer_path):
                args.areInputsValid = False
                return

        if self._should_save_to_local_folder():
            if not self.folder or not os.path.isdir(self.folder):
                args.areInputsValid = False
                return
            if self.create_subfolder_input and self.create_subfolder_input.value:
                if not _safe_folder_name(self.subfolder_name_input.value):
                    args.areInputsValid = False
                    return

        format_name = self._current_format_name()
        export_scope = self._current_scope()
        if export_scope == 'whole' and format_name not in ('STL', 'STEP'):
            args.areInputsValid = False
            return

        for index in range(self.selection_input.selectionCount):
            entity = self.selection_input.selection(index).entity
            geometry, _, _ = _resolve_entity(entity, lang=self.lang)
            if not geometry:
                args.areInputsValid = False
                return

    def execute(self):
        global _last_folder

        try:
            design = adsk.fusion.Design.cast(_app.activeProduct)
            if not design:
                _ui.messageBox(self._t('err_not_design'))
                return

            entities = []
            for index in range(self.selection_input.selectionCount):
                entity = self.selection_input.selection(index).entity
                if not entity:
                    continue
                if not any(entity == previous for previous in entities):
                    entities.append(entity)

            if not entities:
                _ui.messageBox(self._t('err_no_entities'))
                return

            action_mode = self._current_action_mode()
            send_to_slicer = action_mode in ('slicer', 'both')
            save_locally = action_mode in ('local', 'both')

            format_item = self.format_input.selectedItem
            format_label = format_item.name if format_item else 'STL'
            format_name, extension = _get_format_info(format_label)
            export_scope = self._current_scope()
            if export_scope == 'whole' and format_name not in ('STL', 'STEP'):
                _ui.messageBox(self._t('err_whole_format_only'))
                return

            quality_key = self._current_quality_key()
            quality_value = _get_quality_value(quality_key)
            if action_mode == 'slicer':
                binary_format = format_name == 'STL'
            else:
                binary_format = format_name == 'STL' and bool(self.binary_input.value)
            hide_after_export = bool(self.hide_input.value)

            slicer_label, slicer_path = self._get_selected_slicer_info()
            if send_to_slicer and not _is_valid_slicer_path(slicer_path):
                _ui.messageBox(self._t('err_no_valid_slicer'))
                return

            subfolder_name = ''
            if save_locally:
                export_folder = os.path.normpath(self.folder)
                if self.create_subfolder_input and self.create_subfolder_input.value:
                    subfolder_name = _safe_folder_name(self.subfolder_name_input.value)
                    if not subfolder_name:
                        _ui.messageBox(self._t('err_invalid_subfolder'))
                        return

                    export_folder = os.path.normpath(os.path.join(self.folder, subfolder_name))
                    try:
                        os.makedirs(export_folder, exist_ok=True)
                        if not os.path.isdir(export_folder):
                            raise RuntimeError(self._t('err_not_dir'))
                    except Exception as folder_error:
                        _ui.messageBox(self._t('err_create_subfolder', err=folder_error))
                        return
            else:
                try:
                    export_folder = os.path.normpath(_create_slicer_temp_dir())
                except Exception as temp_error:
                    _ui.messageBox(self._t('err_create_temp', err=temp_error))
                    return

            settings_updates = {
                'last_lang': self.lang,
                'last_action': action_mode,
                'last_format': format_name,
                'last_scope': export_scope,
                'last_quality': quality_key,
                'last_hide_after': hide_after_export,
            }
            if save_locally:
                settings_updates['last_binary'] = bool(self.binary_input.value)
                if self.folder and os.path.isdir(self.folder):
                    settings_updates['last_folder'] = os.path.normpath(self.folder)
            if send_to_slicer and _is_valid_slicer_path(slicer_path):
                settings_updates['last_slicer'] = os.path.normpath(slicer_path)

            # STEP 导出可能需要临时文档，为避免与 Command.execute() 事务冲突，
            # 这里先在内存中抓取全部实体快照，命令关闭后通过 CustomEvent 安全写出。
            if format_name == 'STEP':
                used_paths = set()
                initial_failures = []
                tasks = []
                temp_brep_mgr = adsk.fusion.TemporaryBRepManager.get()

                if export_scope == 'whole':
                    resolved_entities = []
                    for entity in entities:
                        geometry, display_name, hide_target = _resolve_entity(entity, lang=self.lang)
                        if geometry:
                            resolved_entities.append((geometry, display_name, hide_target))
                        else:
                            initial_failures.append((self._t('unknown_entity'), self._t('err_unsupported_entity')))

                    if resolved_entities:
                        try:
                            document_name = design.parentDocument.name
                        except Exception:
                            document_name = ''
                        whole_name = _safe_filename(document_name or self._t('whole_default_name'), lang=self.lang)
                        output_path = _unique_path(export_folder, whole_name, used_paths, extension, lang=self.lang)

                        groups = []
                        hide_targets = []
                        for geometry, display_name, hide_target in resolved_entities:
                            bodies = _collect_entity_world_bodies(geometry, temp_brep_mgr)
                            if bodies:
                                groups.append((display_name, bodies))
                            hide_targets.append((display_name, hide_target))

                        if groups:
                            tasks.append({
                                'label': self._t('whole_export_item'),
                                'output_path': output_path,
                                'direct_entity': None,
                                'groups': groups,
                                'hide_targets': hide_targets,
                            })
                        else:
                            initial_failures.append((self._t('whole_export_item'), self._t('err_step_no_bodies')))
                else:
                    for entity in entities:
                        geometry, display_name, hide_target = _resolve_entity(entity, lang=self.lang)
                        if not geometry:
                            initial_failures.append((self._t('unknown_entity'), self._t('err_unsupported_entity')))
                            continue

                        output_path = _unique_path(export_folder, display_name, used_paths, extension, lang=self.lang)
                        occ = adsk.fusion.Occurrence.cast(geometry)
                        comp = adsk.fusion.Component.cast(geometry)
                        direct_entity = geometry if (occ is not None or comp is not None) else None
                        bodies = _collect_entity_world_bodies(geometry, temp_brep_mgr)
                        if not bodies and direct_entity is None:
                            initial_failures.append((display_name, self._t('err_step_no_bodies')))
                            continue

                        tasks.append({
                            'label': display_name,
                            'output_path': output_path,
                            'direct_entity': direct_entity,
                            'groups': [(display_name, bodies)] if bodies else [],
                            'hide_targets': [(display_name, hide_target)],
                        })

                self._pending_step_job = {
                    'lang': self.lang,
                    'orig_doc': _app.activeDocument,
                    'orig_design': design,
                    'action_mode': action_mode,
                    'export_scope': export_scope,
                    'quality_key': quality_key,
                    'save_locally': save_locally,
                    'base_folder': os.path.normpath(self.folder) if self.folder else '',
                    'export_folder': export_folder,
                    'subfolder_name': subfolder_name,
                    'send_to_slicer': send_to_slicer,
                    'slicer_label': slicer_label,
                    'slicer_path': slicer_path,
                    'hide_after_export': hide_after_export,
                    'settings_updates': settings_updates,
                    'initial_failures': initial_failures,
                    'tasks': tasks,
                }
                return

            export_manager = design.exportManager
            used_paths = set()
            successes = []
            exported_hide_targets = []
            failures = []
            warnings = []
            hidden_count = 0

            if export_scope == 'whole':
                resolved_entities = []
                for entity in entities:
                    geometry, display_name, hide_target = _resolve_entity(entity, lang=self.lang)
                    if geometry:
                        resolved_entities.append((geometry, display_name, hide_target))
                    else:
                        failures.append((self._t('unknown_entity'), self._t('err_unsupported_entity')))

                if resolved_entities:
                    try:
                        try:
                            document_name = design.parentDocument.name
                        except Exception:
                            document_name = ''
                        whole_name = _safe_filename(document_name or self._t('whole_default_name'), lang=self.lang)
                        output_path = _unique_path(
                            export_folder,
                            whole_name,
                            used_paths,
                            extension,
                            lang=self.lang,
                        )
                        temp_dir = tempfile.mkdtemp(prefix='FusionQuickSlice_')
                        temp_paths = []
                        try:
                            for index, (geometry, _, _) in enumerate(resolved_entities):
                                temp_path = os.path.join(temp_dir, 'part_{}.stl'.format(index))
                                _export_geometry(
                                    export_manager,
                                    geometry,
                                    temp_path,
                                    'STL',
                                    binary_format,
                                    quality_value,
                                    lang=self.lang,
                                )
                                temp_paths.append(temp_path)
                                try:
                                    adsk.doEvents()
                                except Exception:
                                    pass

                            _merge_stl_files(temp_paths, output_path, binary_format, lang=self.lang)
                        finally:
                            shutil.rmtree(temp_dir, ignore_errors=True)

                        successes.append(output_path)
                        for _, display_name, hide_target in resolved_entities:
                            exported_hide_targets.append((display_name, hide_target))
                    except Exception as export_error:
                        failures.append((self._t('whole_export_item'), str(export_error)))
            else:
                for entity in entities:
                    geometry, display_name, hide_target = _resolve_entity(entity, lang=self.lang)
                    if not geometry:
                        failures.append((self._t('unknown_entity'), self._t('err_unsupported_entity')))
                        continue

                    output_path = _unique_path(export_folder, display_name, used_paths, extension, lang=self.lang)
                    try:
                        _export_geometry(
                            export_manager,
                            geometry,
                            output_path,
                            format_name,
                            binary_format,
                            quality_value,
                            lang=self.lang,
                        )
                        successes.append(output_path)
                        exported_hide_targets.append((display_name, hide_target))
                    except Exception as export_error:
                        failures.append((display_name, str(export_error)))

                    try:
                        adsk.doEvents()
                    except Exception:
                        pass

            slicer_launched = False
            slicer_error = ''
            if send_to_slicer and successes:
                try:
                    _launch_slicer(slicer_path, successes, lang=self.lang)
                    slicer_launched = True
                except Exception as launch_err:
                    slicer_error = str(launch_err)
                    failures.append((
                        self._t('err_launch_slicer_item', name=slicer_label or slicer_path),
                        slicer_error,
                    ))

            allow_hide = hide_after_export and (not send_to_slicer or slicer_launched)
            if allow_hide:
                for display_name, hide_target in exported_hide_targets:
                    if not hide_target:
                        continue
                    try:
                        if _hide_entity(hide_target):
                            hidden_count += 1
                        else:
                            warnings.append((display_name, self._t('warn_no_lightbulb')))
                    except Exception as hide_error:
                        warnings.append((display_name, self._t('warn_hide_failed', err=hide_error)))

            if save_locally and self.folder and os.path.isdir(self.folder):
                _last_folder = os.path.normpath(self.folder)
            _save_settings(settings_updates)

            _show_result_summary(
                lang=self.lang,
                action_mode=action_mode,
                format_name=format_name,
                binary_format=binary_format,
                export_scope=export_scope,
                quality_key=quality_key,
                save_locally=save_locally,
                export_folder=export_folder,
                subfolder_name=subfolder_name,
                send_to_slicer=send_to_slicer,
                slicer_launched=slicer_launched,
                slicer_label=slicer_label,
                slicer_path=slicer_path,
                slicer_error=slicer_error,
                hide_after_export=hide_after_export,
                hidden_count=hidden_count,
                successes=successes,
                failures=failures,
                warnings=warnings,
            )
        except Exception:
            if _ui:
                _ui.messageBox(self._t('err_execute', err=traceback.format_exc()))

    def destroy(self, args=None):
        pending_job = self._pending_step_job
        self._pending_step_job = None
        try:
            if self in _sessions:
                _sessions.remove(self)
            self.handlers = []
        except Exception:
            pass

        if pending_job:
            completed = True
            try:
                completed_enum = getattr(adsk.core.CommandTerminationReason, 'CompletedTerminationReason', None)
                if args is not None and completed_enum is not None:
                    completed = (args.terminationReason == completed_enum)
            except Exception:
                completed = True

            if completed:
                job_id = uuid.uuid4().hex
                _pending_step_jobs[job_id] = pending_job
                try:
                    _app.fireCustomEvent(STEP_CUSTOM_EVENT_ID, job_id)
                except Exception:
                    job = _pending_step_jobs.pop(job_id, None)
                    if job:
                        _run_deferred_step_job(job)


# ----------------------------- 插件生命周期 -----------------------------

def _remove_toolbar_items():
    """删除本插件创建的工具栏控件和命令定义（含旧版残留）。"""
    global _toolbar_control, _toolbar_panel, _command_definition

    all_command_ids = (COMMAND_ID,) + _LEGACY_COMMAND_IDS

    try:
        if _toolbar_control:
            _toolbar_control.deleteMe()
    except Exception:
        pass

    try:
        panel = _toolbar_panel
        if not panel and _ui:
            panel = _ui.allToolbarPanels.itemById(PANEL_ID)
        if panel:
            for cmd_id in all_command_ids:
                try:
                    control = panel.controls.itemById(cmd_id)
                    if control:
                        control.deleteMe()
                except Exception:
                    pass
    except Exception:
        pass

    try:
        if _command_definition:
            _command_definition.deleteMe()
    except Exception:
        pass

    if _ui:
        for cmd_id in all_command_ids:
            try:
                definition = _ui.commandDefinitions.itemById(cmd_id)
                if definition:
                    definition.deleteMe()
            except Exception:
                pass

    _toolbar_control = None
    _toolbar_panel = None
    _command_definition = None


def _unregister_step_custom_event():
    """清理自定义 STEP 延迟导出事件。"""
    global _step_custom_event
    try:
        if _app:
            _app.unregisterCustomEvent(STEP_CUSTOM_EVENT_ID)
    except Exception:
        pass
    _step_custom_event = None
    _pending_step_jobs.clear()


def run(context):
    """Fusion 360 加载插件时调用。"""
    global _app, _ui, _command_definition, _toolbar_panel, _toolbar_control, _detected_slicers_cache, _step_custom_event

    lang = LANG_ZH
    try:
        _app = adsk.core.Application.get()
        _ui = _app.userInterface
        lang = _resolve_language()

        _remove_toolbar_items()
        _unregister_step_custom_event()
        _handlers.clear()
        _sessions.clear()
        _detected_slicers_cache = None

        try:
            _step_custom_event = _app.registerCustomEvent(STEP_CUSTOM_EVENT_ID)
            step_event_handler = StepExportCustomEventHandler()
            _step_custom_event.add(step_event_handler)
            _handlers.append(step_event_handler)
        except Exception:
            _step_custom_event = None

        _command_definition = _ui.commandDefinitions.addButtonDefinition(
            COMMAND_ID,
            _tr(lang, 'cmd_name'),
            _tr(lang, 'cmd_tooltip'),
            '',
        )

        created_handler = ExportCommandCreatedHandler()
        _command_definition.commandCreated.add(created_handler)
        _handlers.append(created_handler)

        workspace = _ui.workspaces.itemById(WORKSPACE_ID)
        if workspace:
            _toolbar_panel = workspace.toolbarPanels.itemById(PANEL_ID)

        if not _toolbar_panel:
            _toolbar_panel = _ui.allToolbarPanels.itemById(PANEL_ID)

        if not _toolbar_panel:
            raise RuntimeError(_tr(lang, 'err_no_panel'))

        _toolbar_control = _toolbar_panel.controls.addCommand(_command_definition)
        try:
            _toolbar_control.isPromotedByDefault = True
            _toolbar_control.isPromoted = True
        except Exception:
            pass

        adsk.autoTerminate(False)
    except Exception:
        if _ui:
            _ui.messageBox(_tr(lang, 'err_load', err=traceback.format_exc()))


def stop(context):
    """Fusion 360 卸载插件时调用。"""
    global _detected_slicers_cache
    lang = _resolve_language()
    try:
        _remove_toolbar_items()
        _unregister_step_custom_event()
        _handlers.clear()
        _sessions.clear()
        _detected_slicers_cache = None
    except Exception:
        if _ui:
            _ui.messageBox(_tr(lang, 'err_unload', err=traceback.format_exc()))
