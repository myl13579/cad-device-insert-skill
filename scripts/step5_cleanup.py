#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Step5: 清理旧设备图块
======================
通过 SendCommand 发送 LISP 命令删除指定设备块名的所有块参照。

用法:
  python step5_cleanup.py --project 项目目录/project.json
"""
import sys
import os
import time
import argparse

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
import config as cfg
from lib.com_utils import get_gcad, ensure_doc


def cleanup(project):
    """删除所有设备图块"""
    device_blocks = list(project['devices'].keys())
    dwg_path = project['file']['dwg']
    prog_id = project.get('cad', {}).get('prog_id', 'GCAD.Application')
    target_layer = project.get('cad', {}).get('target_layer', 'EQUIP-安防')

    print('连接浩辰CAD...', flush=True)
    try:
        gcad = get_gcad(prog_id)
        gcad.Visible = True
        doc = ensure_doc(gcad, dwg_path)
        if not doc:
            print('  错误: 无法打开目标图纸', flush=True)
            return False
        print(f'  已连接: {doc.Name}', flush=True)
    except Exception as e:
        print(f'  错误: 连接CAD失败: {e}', flush=True)
        return False

    # 对每种设备块发送LISP删除命令
    for block_name in device_blocks:
        lisp = (
            f'(progn '
            f'(setq ss (ssget "x" (list \'(0 . "INSERT") \'(2 . "{block_name}")))) '
            f'(if ss (progn '
            f'  (setq i 0) '
            f'  (while (< i (sslength ss)) '
            f'    (entdel (ssname ss i)) '
            f'    (setq i (1+ i)) '
            f'  ) '
            f'  (princ (strcat "\\n已删除 {block_name} 共 " (itoa (sslength ss)) " 个")) '
            f') '
            f'  (princ (strcat "\\n未找到 {block_name}")) '
            f') '
            f'(princ))'
        )
        doc.SendCommand('\x1b')
        time.sleep(0.3)
        doc.SendCommand(lisp + '\n')
        label = project['devices'].get(block_name, {}).get('label', block_name)
        print(f'  清理: {label} ({block_name})...', flush=True)
        time.sleep(5)

    print('  等待CAD处理完毕...', flush=True)
    time.sleep(3)

    try:
        doc.Save()
        print('  图纸已保存', flush=True)
    except Exception as e:
        print(f'  保存失败: {e}', flush=True)

    return True


def main():
    parser = argparse.ArgumentParser(description='Step5: 清理旧设备图块')
    parser.add_argument('--project', help='project.json路径')
    args = parser.parse_args()

    project = cfg.load_project(args.project)

    print('=' * 60)
    print('[Step5] 清理旧设备图块')
    print('=' * 60)
    print(f'目标图纸: {project["file"]["dwg"]}')
    print()

    ok = cleanup(project)
    print()
    if ok:
        print('清理完成！')
    else:
        print('清理失败！')
        sys.exit(1)


if __name__ == '__main__':
    main()
