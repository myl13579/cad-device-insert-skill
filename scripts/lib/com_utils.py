#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
COM 工具模块 — 浩辰CAD COM 接口公共函数
"""
import math
import os
import time


def get_gcad(prog_id='GCAD.Application'):
    """获取CAD COM对象，优先取已运行实例，失败则创建新实例"""
    import pythoncom
    import win32com.client
    try:
        return win32com.client.GetActiveObject(prog_id)
    except Exception:
        return win32com.client.Dispatch(prog_id)


def ensure_doc(gcad, dwg_path):
    """确保目标图纸已打开并激活，若未打开则尝试打开"""
    target_name = os.path.basename(dwg_path)
    for i in range(gcad.Documents.Count):
        d = gcad.Documents.Item(i)
        if os.path.basename(d.FullName) == target_name:
            gcad.ActiveDocument = d
            return d

    print(f'  打开图纸: {dwg_path}', flush=True)
    d = gcad.Documents.Open(dwg_path)
    gcad.ActiveDocument = d
    return d


def check_active_document(doc, target_path):
    """检查活动文档是否为目标文件，路径不匹配时返回提示信息"""
    if not target_path or not os.path.exists(target_path):
        return True, None

    active_name = doc.FullName
    active_norm = os.path.normpath(os.path.abspath(active_name))
    target_norm = os.path.normpath(os.path.abspath(target_path))

    if active_norm == target_norm:
        return True, None

    msg = (
        f'活动文件与目标文件不匹配！\n'
        f'  活动文件: {active_name}\n'
        f'  目标文件: {target_path}\n\n'
        f'请在浩辰CAD中打开正确的文件后再继续。'
    )
    return False, msg


def send_lisp(doc, lisp, wait=3):
    """发送 LISP 表达式到 CAD 并等待"""
    doc.SendCommand('\x1b')
    time.sleep(0.3)
    doc.SendCommand(lisp + '\n')
    time.sleep(wait)


def insert_block_ref(msp, block_name, pos_x, pos_y, scale, rotation_deg):
    """
    在CAD模型空间中插入一个块参照。
    返回 (成功, block_ref_or_error) 元组。
    """
    import pythoncom
    import win32com.client
    import math

    insert_pt = win32com.client.VARIANT(
        pythoncom.VT_ARRAY | pythoncom.VT_R8,
        [pos_x, pos_y, 0.0]
    )
    block_ref = msp.InsertBlock(insert_pt, block_name,
                                scale, scale, scale, 0)
    block_ref.Rotation = math.radians(rotation_deg)
    return True, block_ref


def scan_blocks(msp, target_block_names, with_progress=False):
    """
    扫描CAD模型空间，统计指定块名的数量、坐标、旋转、比例。
    返回 dict: {block_name: [{x, y, rotation, x_scale, y_scale, layer}, ...]}
    """
    from collections import defaultdict
    by_name = defaultdict(list)
    total = msp.Count
    last_report = 0

    for i in range(total):
        try:
            e = msp.Item(i)
            if e.EntityName == 'AcDbBlockReference':
                n = e.Name
                if n in target_block_names:
                    pos = e.InsertionPoint
                    by_name[n].append({
                        'x': pos[0],
                        'y': pos[1],
                        'rotation': math.degrees(e.Rotation),
                        'x_scale': e.XScaleFactor,
                        'y_scale': e.YScaleFactor,
                        'layer': e.Layer
                    })
        except Exception:
            pass

        if with_progress and total > 20000:
            pct = int(i / total * 100)
            if pct >= last_report + 20:
                last_report = pct
                print(f'  扫描进度: {pct}% ({i}/{total})', flush=True)

    return dict(by_name)
