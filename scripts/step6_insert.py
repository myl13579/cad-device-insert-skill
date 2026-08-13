#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Step6: 批量插入设备图块到CAD
=============================
从插入计划文件读取数据，通过 COM 接口批量插入。

用法:
  python step6_insert.py --project 项目目录/project.json
"""
import sys
import os
import json
import math
import time
import argparse

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
import config as cfg
from lib.com_utils import get_gcad, ensure_doc, check_active_document


def insert_blocks(project):
    """执行批量插入"""
    work_dir = project.get('work_dir', os.getcwd())
    plan_path = os.path.join(work_dir, 'insertion_plan.json')
    dwg_path = project['file']['dwg']
    target_layer = project.get('cad', {}).get('target_layer', 'EQUIP-安防')
    prog_id = project.get('cad', {}).get('prog_id', 'GCAD.Application')

    # 加载计划
    print(f'加载插入计划: {plan_path}', flush=True)
    if not os.path.exists(plan_path):
        print(f'错误: 插入计划文件不存在: {plan_path}')
        print('请先运行 Step4 生成插入计划')
        return False

    with open(plan_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    plan = data['insertion_plan']
    total = data['total_insertions']
    print(f'  目标数: {len(plan)}')
    print(f'  图块数: {total}', flush=True)

    # 连接CAD
    print('\n连接浩辰CAD...', flush=True)
    try:
        import pythoncom
        import win32com.client
        gcad = get_gcad(prog_id)
        gcad.Visible = True
        doc = gcad.ActiveDocument

        # 检查活动文件是否匹配
        ok, err_msg = check_active_document(doc, dwg_path)
        if not ok:
            print(f'\n⚠ {err_msg}', flush=True)
            return False

        doc = ensure_doc(gcad, dwg_path)
        msp = doc.ModelSpace
        print(f'  已连接: {doc.Name}', flush=True)
    except Exception as e:
        print(f'  错误: 连接CAD失败: {e}', flush=True)
        return False

    # 确保图层存在
    try:
        doc.Layers.Add(target_layer)
    except Exception:
        pass

    print(f'\n开始插入 {total} 个图块...', flush=True)
    success = 0
    fail = 0
    fail_details = []

    # 用可变容器存放COM引用，便于重连后更新
    refs = {'msp': msp, 'doc': doc, 'gcad': gcad}

    def do_insert(block_name, pos, rotation, scale, retry=False):
        """执行单次插入"""
        try:
            insert_pt = win32com.client.VARIANT(
                pythoncom.VT_ARRAY | pythoncom.VT_R8,
                [pos[0], pos[1], 0.0]
            )
            block_ref = refs['msp'].InsertBlock(
                insert_pt, block_name, scale, scale, scale, 0
            )
            block_ref.Layer = target_layer
            block_ref.Rotation = math.radians(rotation)
            return True, block_ref
        except Exception as e:
            if not retry:
                try:
                    gcad2 = get_gcad(prog_id)
                    doc2 = ensure_doc(gcad2, dwg_path)
                    msp2 = doc2.ModelSpace
                    insert_pt2 = win32com.client.VARIANT(
                        pythoncom.VT_ARRAY | pythoncom.VT_R8,
                        [pos[0], pos[1], 0.0]
                    )
                    block_ref2 = msp2.InsertBlock(
                        insert_pt2, block_name, scale, scale, scale, 0
                    )
                    block_ref2.Layer = target_layer
                    block_ref2.Rotation = math.radians(rotation)
                    refs['msp'] = msp2
                    refs['doc'] = doc2
                    refs['gcad'] = gcad2
                    return True, block_ref2
                except Exception:
                    pass
            return False, str(e)

    # 遍历插入
    for idx, target_plan in enumerate(plan):
        for ins in target_plan['insertions']:
            block_name = ins['block_name']
            pos = ins['position']
            rotation = ins['rotation']
            scale = ins['scale']

            ok, _ = do_insert(block_name, pos, rotation, scale)
            if not ok:
                ok2, err = do_insert(block_name, pos, rotation, scale, retry=True)
                if not ok2:
                    fail += 1
                    if len(fail_details) < 5:
                        fail_details.append(
                            f'{block_name} @ ({pos[0]:.1f}, {pos[1]:.1f}): {err}'
                        )
                else:
                    success += 1
            else:
                success += 1

        if (idx + 1) % 20 == 0:
            print(
                f'  进度: {idx+1}/{len(plan)} 目标, '
                f'成功 {success} 个',
                flush=True
            )
            time.sleep(0.1)

        if success > 0 and success % 100 == 0:
            try:
                refs['doc'].Save()
                print(f'  → 已保存 ({success} 个已插入)', flush=True)
            except Exception:
                pass

    # 最终保存
    print(f'\n插入完成!', flush=True)
    print(f'  成功: {success}', flush=True)
    print(f'  失败: {fail}', flush=True)
    if fail_details:
        print('  失败详情:', flush=True)
        for d in fail_details:
            print(f'    {d}', flush=True)

    try:
        refs['doc'].Save()
        print('  图纸已保存', flush=True)
    except Exception as e:
        print(f'  保存失败: {e}', flush=True)

    return fail == 0


def main():
    parser = argparse.ArgumentParser(description='Step6: 插入设备图块')
    parser.add_argument('--project', help='project.json路径')
    args = parser.parse_args()

    project = cfg.load_project(args.project)

    print('=' * 60)
    print('[Step6] 插入设备图块到浩辰CAD')
    print('=' * 60)
    print()

    ok = insert_blocks(project)
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
