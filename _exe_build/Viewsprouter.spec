# -*- mode: python ; coding: utf-8 -*-
# 由 build_exe.py 生成，请勿手工维护。
import os

PROJECT_ROOT = 'C:\\Users\\15573\\Desktop\\Viewsprouter (副本)\\信息破茧'
MB = 'C:\\Users\\15573\\Desktop\\Viewsprouter (副本)\\信息破茧\\minibuddy'
DATAS = [('C:\\Users\\15573\\Desktop\\Viewsprouter (副本)\\信息破茧\\minibuddy\\frontend\\app.js', 'minibuddy\\frontend'), ('C:\\Users\\15573\\Desktop\\Viewsprouter (副本)\\信息破茧\\minibuddy\\frontend\\douyin_console.js', 'minibuddy\\frontend'), ('C:\\Users\\15573\\Desktop\\Viewsprouter (副本)\\信息破茧\\minibuddy\\frontend\\index.html', 'minibuddy\\frontend'), ('C:\\Users\\15573\\Desktop\\Viewsprouter (副本)\\信息破茧\\minibuddy\\frontend\\motion.js', 'minibuddy\\frontend'), ('C:\\Users\\15573\\Desktop\\Viewsprouter (副本)\\信息破茧\\minibuddy\\frontend\\style.css', 'minibuddy\\frontend'), ('C:\\Users\\15573\\Desktop\\Viewsprouter (副本)\\信息破茧\\minibuddy\\workspace\\hunt_cache.seed.json', 'minibuddy\\workspace'), ('C:\\Users\\15573\\Desktop\\Viewsprouter (副本)\\信息破茧\\minibuddy\\workspace\\keyword_cache.seed.json', 'minibuddy\\workspace'), ('C:\\Users\\15573\\Desktop\\Viewsprouter (副本)\\信息破茧\\minibuddy\\workspace\\up_fans.seed.json', 'minibuddy\\workspace'), ('C:\\Users\\15573\\Desktop\\Viewsprouter (副本)\\信息破茧\\samples\\demo_balanced.csv', 'samples'), ('C:\\Users\\15573\\Desktop\\Viewsprouter (副本)\\信息破茧\\samples\\demo_cocoon.csv', 'samples'), ('C:\\Users\\15573\\Desktop\\Viewsprouter (副本)\\信息破茧\\samples\\demo_fav.csv', 'samples'), ('C:\\Users\\15573\\Desktop\\Viewsprouter (副本)\\信息破茧\\cpp-engine\\engine.exe', 'cpp-engine'), ('C:\\Users\\15573\\Desktop\\Viewsprouter (副本)\\信息破茧\\assets\\icon\\icon-N17.ico', 'assets\\icon'), ('C:\\Users\\15573\\Desktop\\Viewsprouter (副本)\\信息破茧\\_exe_build\\tools_modules.json', '.')]
HIDDEN = ['runtime_paths', 'app', 'sandbox', 'session_store', 'agent.loop', 'agent.reviewer', 'tools.base', 'tools.registry', 'tools.cocoon_progress', 'tools.answer', 'tools.bubble_map', 'tools.cocoon_progress', 'tools.compute_metrics', 'tools.creator_hunt', 'tools.douyin_search', 'tools.evidence', 'tools.export_docx', 'tools.export_pptx', 'tools.interests', 'tools.keyword_pool', 'tools.make_chart', 'tools.make_report', 'tools.make_table', 'tools.make_visuals', 'tools.office', 'tools.profile_psych', 'tools.query_records', 'tools.read_file', 'tools.read_records', 'tools.search_resources']
EXCLUDES = ['tkinter', 'matplotlib', 'numpy', 'PIL', 'pytest', 'IPython', 'jupyter', 'scipy', 'pandas', 'PyQt5', 'PySide2', 'wx']
ICON = 'C:\\Users\\15573\\Desktop\\Viewsprouter (副本)\\信息破茧\\assets\\icon\\icon-N17.ico'
ENTRY = 'C:\\Users\\15573\\Desktop\\Viewsprouter (副本)\\信息破茧\\_exe_build\\exe_entry.py'

a = Analysis(
    [ENTRY],
    pathex=[PROJECT_ROOT, MB, 'C:\\Users\\15573\\Desktop\\Viewsprouter (副本)\\信息破茧\\_exe_build'],
    binaries=[],
    datas=DATAS,
    hiddenimports=HIDDEN,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Viewsprouter',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,                       # 静默启动，日志写用户目录
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=ICON,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='Viewsprouter',
)
