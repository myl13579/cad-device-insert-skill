#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Step2: 检测目标位置
=====================
从 DXF 中自动检测所有目标块的实例。
支持直接INSERT和嵌套块两种情况。

用法:
  python step2_detect_targets.py --project 项目目录/project.json
"""
import sys
import os
import json
import argparse

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
import config as cfg
from lib.detect_nested import find_target_instances


def main():
    parser = argparse.ArgumentParser(description='Step2: 检测目标位置')
    parser.add_argument('--project', help='project.json路径')
    args = parser.parse_args()

    project = cfg.load_project(args.project)
    work_dir = project.get('work_dir', os.getcwd())
    dxf_path = project['file']['dxf']
    target_block_names = list(project['targets'].keys())

    print('=' * 60)
    print('[Step2] 检测目标位置')
    print('=' * 60)
    print(f'DXF文件: {dxf_path}')
    print(f'目标块:  {target_block_names}')
    print()

    if not os.path.exists(dxf_path):
        print(f'错误: DXF文件不存在: {dxf_path}')
        print('请先运行 Step1 转换 DWG→DXF')
        sys.exit(1)

    result = find_target_instances(dxf_path, target_block_names)

    print(f'检测结果:')
    print(f'  直接实例: {result["direct_count"]} 个')
    print(f'  嵌套实例: {result["nested_count"]} 个')
    fallback = result.get('nested_fallback_count', 0)
    if fallback:
        print(f'    ↳ 其中无父块引用的fallback: {fallback} 个')
    print(f'  去重后总计: {result["total_count"]} 个')
    print()

    if result['total_count'] == 0:
        print('⚠ 未找到任何目标块实例！')
        print('请检查 project.json 中的 targets 块名是否正确')
        print('或检查 DXF 文件中是否存在这些块。')
        sys.exit(1)

    # 统计
    by_block = {}
    for inst in result['instances']:
        by_block.setdefault(inst['block_name'], []).append(inst)
    for blk, lst in sorted(by_block.items()):
        print(f'  {blk}: {len(lst)} 个')
        if lst and 'nested_in' in lst[0] and lst[0].get('nested_in'):
            print(f'    (嵌套在 {lst[0]["nested_in"]} 内部)')

    # 保存
    output_path = os.path.join(work_dir, 'targets.json')
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    output = {
        'total_count': result['total_count'],
        'instances': result['instances']
    }
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print(f'\n已保存到: {output_path}')


if __name__ == '__main__':
    main()
