#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Step4: 生成插入计划
=====================
从 targets.json + project.json(offsets) 生成完整的插入计划。
支持单目标/多目标、方向分组、双目标特殊处理。

用法:
  python step4_generate_plan.py --project 项目目录/project.json
"""
import sys
import os
import json
import math
import argparse

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
import config as cfg
from lib.geo_utils import rotate, compute_xscale_sign


def generate_plan(project):
    """生成插入计划"""
    work_dir = project.get('work_dir', os.getcwd())
    targets_path = os.path.join(work_dir, 'targets.json')
    offsets = project.get('offsets', {})
    target_device_map = project.get('target_device_map', {})
    double_targets = project.get('double_targets', [])
    double_ctrl_offsets = project.get('double_ctrl_offsets', {})

    # 加载目标
    if not os.path.exists(targets_path):
        print('错误: targets.json 不存在，请先运行 Step2')
        return False

    with open(targets_path, 'r', encoding='utf-8') as f:
        targets_data = json.load(f)
    targets = targets_data['instances']

    if not offsets:
        print('⚠ 警告: 未配置偏移量（offsets 为空）')
        print('请先运行 Step3 校准偏移量')
        return False

    print(f'目标实例: {len(targets)} 个')
    print(f'偏移量组: {list(offsets.keys())}')

    insertion_plan = []

    for target in targets:
        block_name = target['block_name']
        tx = target['x']
        ty = target['y']
        trot = target['rotation']
        xs = target.get('xscale', -1)
        sign = compute_xscale_sign(xs)
        group_key = f'{block_name}_{sign}'
        is_double = block_name in double_targets

        # 查找该目标需要插入的设备
        device_rules = target_device_map.get(block_name, [])
        if not device_rules:
            print(f'  跳过 {block_name}: 未在 target_device_map 中找到插入规则')
            continue

        insertions = []

        for rule in device_rules:
            dev_name = rule['block']
            count = rule.get('count', 1)
            scale = project['devices'].get(dev_name, {}).get('scale', 1.0)

            if is_double and dev_name in [c.get('block') for c in device_rules
                                          if c.get('count', 1) > 1]:
                # 双目标的特殊设备（如双门控制器）：使用 double_ctrl_offsets
                # 优先按目标类型查找，回退到全局 NEG/POS
                target_ctrl_key = f"{block_name}_{'NEG' if xs < 0 else 'POS'}"
                ctrl_offsets_list = double_ctrl_offsets.get(target_ctrl_key)
                if ctrl_offsets_list is None:
                    ctrl_offsets_list = double_ctrl_offsets.get(
                        'NEG' if xs < 0 else 'POS', [])
                for i in range(min(count, len(ctrl_offsets_list))):
                    ctrl_off = ctrl_offsets_list[i]
                    gx, gy = rotate(ctrl_off['local_x'], ctrl_off['local_y'], trot)
                    insertions.append({
                        'block_name': dev_name,
                        'position': [round(tx + gx, 2), round(ty + gy, 2)],
                        'rotation': round((trot + ctrl_off['delta_rot']) % 360, 2),
                        'scale': scale
                    })
            else:
                # 普通设备：使用偏移量表
                if group_key not in offsets or dev_name not in offsets[group_key]:
                    print(f'  警告: 缺少偏移量: {group_key}.{dev_name}')
                    continue

                off = offsets[group_key][dev_name]
                for _ in range(count):
                    gx, gy = rotate(off['local_x'], off['local_y'], trot)
                    insertions.append({
                        'block_name': dev_name,
                        'position': [round(tx + gx, 2), round(ty + gy, 2)],
                        'rotation': round((trot + off['delta_rot']) % 360, 2),
                        'scale': scale
                    })

        insertion_plan.append({
            'target_block': block_name,
            'target_position': [round(tx, 2), round(ty, 2)],
            'target_rotation': round(trot, 2),
            'xscale': xs,
            'sign': sign,
            'insertions': insertions
        })

    total_blocks = sum(len(d['insertions']) for d in insertion_plan)
    missing_count = sum(1 for d in insertion_plan if not d['insertions'])

    output = {
        'target_count': len(insertion_plan),
        'total_insertions': total_blocks,
        'insertion_plan': insertion_plan
    }

    # 保存
    plan_path = os.path.join(work_dir, 'insertion_plan.json')
    os.makedirs(os.path.dirname(plan_path), exist_ok=True)
    with open(plan_path, 'w', encoding='utf-8') as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print(f'\n插入计划生成完成:')
    print(f'  目标数: {len(insertion_plan)}')
    print(f'  图块数: {total_blocks}')
    if missing_count:
        print(f'  警告: {missing_count} 个目标无有效插入（缺少偏移量）')

    # 统计各设备类型
    dev_counts = {}
    for d in insertion_plan:
        for ins in d['insertions']:
            dev_counts[ins['block_name']] = dev_counts.get(ins['block_name'], 0) + 1
    print(f'\n设备统计:')
    for dev, cnt in sorted(dev_counts.items()):
        label = project['devices'].get(dev, {}).get('label', dev)
        print(f'  {label} ({dev}): {cnt} 个')

    print(f'\n已保存到: {plan_path}')
    return True


def main():
    parser = argparse.ArgumentParser(description='Step4: 生成插入计划')
    parser.add_argument('--project', help='project.json路径')
    args = parser.parse_args()

    project = cfg.load_project(args.project)

    print('=' * 60)
    print('[Step4] 生成插入计划')
    print('=' * 60)
    print()

    ok = generate_plan(project)
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
