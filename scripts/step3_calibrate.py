#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Step3: 偏移量校准（交互式）
============================
用户已在CAD中手动插入了1个或多个正确位置的设备样本。
本脚本通过COM连接CAD，提取样本坐标，反算局部偏移量。

用法:
  python step3_calibrate.py --project 项目目录/project.json
"""
import sys
import os
import json
import math
from collections import defaultdict
import argparse

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
import config as cfg
from lib.geo_utils import world_to_local, compute_xscale_sign, mirror_delta_rot
from lib.com_utils import get_gcad, ensure_doc, scan_blocks


def do_calibrate(project):
    """执行校准"""
    work_dir = project.get('work_dir', os.getcwd())
    dwg_path = project['file']['dwg']
    target_block_names = list(project['targets'].keys())
    device_block_names = list(project['devices'].keys())
    targets_path = os.path.join(work_dir, 'targets.json')

    # 读取目标位置
    if not os.path.exists(targets_path):
        print('错误: targets.json 不存在，请先运行 Step2')
        return False

    with open(targets_path, 'r', encoding='utf-8') as f:
        targets_data = json.load(f)

    targets = targets_data['instances']
    print(f'目标位置: {len(targets)} 个')

    # 连接CAD
    print('\n连接浩辰CAD...', flush=True)
    try:
        import pythoncom
        import win32com.client
        gcad = get_gcad(project.get('cad', {}).get('prog_id', 'GCAD.Application'))
        gcad.Visible = True
        doc = ensure_doc(gcad, dwg_path)
        msp = doc.ModelSpace
        print(f'  已连接: {doc.Name}', flush=True)
    except Exception as e:
        print(f'  错误: 连接CAD失败: {e}', flush=True)
        return False

    # 扫描当前图纸中已存在的设备
    print('\n扫描已有设备...', flush=True)
    existing_devices = scan_blocks(msp, device_block_names)

    total_devices = sum(len(v) for v in existing_devices.values())
    print(f'  找到设备: {total_devices} 个')

    if total_devices == 0:
        print('\n⚠ 未在图纸中找到任何设备图块！')
        print('请在CAD中手动插入1个正确位置的设备（每个类型插1个），')
        print('然后重新运行本脚本。')
        return False

    # 配对：对每个目标，在半径内查找最近的设备
    SEARCH_RADIUS = 5000  # 5米
    offsets_raw = defaultdict(lambda: defaultdict(list))

    for t in targets:
        tx, ty = t['x'], t['y']
        trot = t['rotation']
        xs = t.get('xscale', -1)
        sign = compute_xscale_sign(xs)
        group_key = f"{t['block_name']}_{sign}"

        # 查找目标附近的设备
        for dev_name, dev_list in existing_devices.items():
            for dev in dev_list:
                dx, dy = dev['x'], dev['y']
                dist = math.sqrt((dx - tx) ** 2 + (dy - ty) ** 2)
                if dist > SEARCH_RADIUS:
                    continue

                # 计算局部偏移
                global_dx = dx - tx
                global_dy = dy - ty
                local_x, local_y = world_to_local(global_dx, global_dy, trot)
                delta_rot = (dev['rotation'] - trot) % 360

                offsets_raw[group_key][dev_name].append({
                    'local_x': local_x,
                    'local_y': local_y,
                    'delta_rot': delta_rot,
                    'distance': dist
                })
                print(f'  配对: {group_key} + {dev_name} '
                      f'dist={dist:.1f}  local=({local_x:.1f},{local_y:.1f}) '
                      f'delta_rot={delta_rot:.1f}°')

    # 汇总配对结果
    if not offsets_raw:
        print('\n⚠ 未找到任何目标-设备配对！')
        print('请确保设备插入在目标附近 5 米范围内。')
        return False

    # 计算平均偏移量
    offsets_out = {}
    for group_key, dev_dict in offsets_raw.items():
        blk_name, sign = group_key.rsplit('_', 1)
        offsets_out[group_key] = {
            'target_block': blk_name,
            'xscale_sign': sign
        }

        for dev_name, samples in dev_dict.items():
            if not samples:
                continue
            avg_lx = sum(s['local_x'] for s in samples) / len(samples)
            avg_ly = sum(s['local_y'] for s in samples) / len(samples)

            # 角度向量平均
            rads = [math.radians(s['delta_rot']) for s in samples]
            avg_drot = math.degrees(math.atan2(
                sum(math.sin(r) for r in rads),
                sum(math.cos(r) for r in rads)
            )) % 360

            offsets_out[group_key][dev_name] = {
                'local_x': round(avg_lx, 2),
                'local_y': round(avg_ly, 2),
                'delta_rot': round(avg_drot, 2),
                'samples': len(samples)
            }
            print(f'  ◇ 平均: {group_key} + {dev_name} → '
                  f'({avg_lx:.1f}, {avg_ly:.1f}) rot={avg_drot:.1f}° '
                  f'({len(samples)}个样本)')

    # 自动生成POS方向偏移量（如果只有NEG样本）
    has_direction = project.get('has_direction', False)
    if has_direction:
        neg_keys = [k for k in offsets_out if k.endswith('_NEG')]
        for neg_key in neg_keys:
            pos_key = neg_key.replace('_NEG', '_POS')
            if pos_key in offsets_out:
                continue  # 用户已提供了POS样本
            blk_name = neg_key.rsplit('_', 1)[0]

            offsets_out[pos_key] = {
                'target_block': blk_name,
                'xscale_sign': 'POS'
            }
            for dev_name in device_block_names:
                if dev_name not in offsets_out[neg_key]:
                    continue
                neg_off = offsets_out[neg_key][dev_name]
                # 通过镜像生成POS
                offsets_out[pos_key][dev_name] = {
                    'local_x': round(-neg_off['local_x'], 2),
                    'local_y': round(neg_off['local_y'], 2),
                    'delta_rot': round(mirror_delta_rot(neg_off['delta_rot']), 2),
                    'samples': 0
                }
            print(f'\n  → 自动生成 {pos_key}（从{neg_key}镜像）')

    # 保存到 project.json
    project['offsets'] = offsets_out
    project_path = args.project or os.path.join(
        project.get('work_dir', SCRIPT_DIR), 'project.json')
    with open(project_path, 'w', encoding='utf-8') as f:
        json.dump(project, f, indent=2, ensure_ascii=False)

    print(f'\n偏移量已保存到: {project_path}')
    print(f'  {len(offsets_out)} 组')
    total_pairs = sum(len(v) - 2 for v in offsets_out.values())  # -2 for metadata keys
    print(f'  {total_pairs} 个设备偏移对')

    return True


def main():
    parser = argparse.ArgumentParser(description='Step3: 偏移量校准')
    parser.add_argument('--project', help='project.json路径')
    global args
    args = parser.parse_args()

    project = cfg.load_project(args.project)

    print('=' * 60)
    print('[Step3] 偏移量校准')
    print('=' * 60)
    print('请在CAD中手动插入1个或多个正确位置的设备样本后运行本脚本。')
    print()

    ok = do_calibrate(project)
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
