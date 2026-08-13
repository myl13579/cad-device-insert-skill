#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Step2b: 几何图形目标检测
=========================
从 DXF 中自动检测几何图元组合（LINE+ARC等），作为插入目标。
支持用户自定义 Python 规则脚本。

这是 Step2 的补充步骤，与块检测并行执行或替代执行。

用法:
  python step_geo_detect.py --project 项目目录/project.json
  python step_geo_detect.py --project ... --rules path/to/rule.py  # 覆盖 project.json 中的规则路径

输出文件:
  - geo_targets.json:        几何检测结果（geo_only 或 hybrid 模式均输出）
  - merged_targets.json:     合并结果（仅 hybrid 模式，块目标+几何目标）

project.json 配置:
  {
    "geo_detect": {
      "enabled": true,
      "rule_script": "D:/project/geo_rules/door_rule.py",
      "mode": "hybrid"     // "hybrid" | "geo_only" | "block_only"
    }
  }
"""
import sys
import os
import json
import importlib.util
import argparse

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
import config as cfg
import ezdxf


def load_rule_script(rule_script_path):
    """动态加载规则脚本，返回 detect_geo_targets 函数"""
    if not os.path.exists(rule_script_path):
        print(f'错误: 规则脚本不存在: {rule_script_path}')
        return None

    # 将脚本所在目录加入 sys.path，使其能 import lib 模块
    script_dir = os.path.dirname(rule_script_path)
    skill_lib = os.path.join(SCRIPT_DIR, 'lib')
    for p in [script_dir, skill_lib, SCRIPT_DIR]:
        if p not in sys.path:
            sys.path.insert(0, p)

    spec = importlib.util.spec_from_file_location("geo_rule", rule_script_path)
    if spec is None or spec.loader is None:
        print(f'错误: 无法加载规则脚本: {rule_script_path}')
        return None

    try:
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    except Exception as e:
        print(f'错误: 加载规则脚本失败: {e}')
        return None

    if not hasattr(module, 'detect_geo_targets'):
        print(f'错误: 规则脚本缺少 detect_geo_targets() 函数')
        return None

    return module.detect_geo_targets


def merge_targets(block_targets_path, geo_targets_list):
    """合并块目标和几何目标

    只从 targets.json 中取 source != 'geo' 的块目标，
    避免多次运行时几何目标重复叠加。
    """
    all_instances = list(geo_targets_list)

    if os.path.exists(block_targets_path):
        with open(block_targets_path, 'r', encoding='utf-8') as f:
            block_data = json.load(f)
        block_instances = [
            t for t in block_data.get('instances', [])
            if t.get('source') != 'geo'  # 排除之前写入的几何目标
        ]
        all_instances.extend(block_instances)
        print(f'  合并: 块目标 {len(block_instances)} 个 + 几何目标 {len(geo_targets_list)} 个')
    else:
        print(f'  未发现块目标文件，仅使用几何目标 {len(geo_targets_list)} 个')

    return all_instances


def main():
    parser = argparse.ArgumentParser(description='Step2b: 几何图形目标检测')
    parser.add_argument('--project', help='project.json路径')
    parser.add_argument('--rules', help='规则脚本路径（覆盖 project.json 中的配置）')
    args = parser.parse_args()

    project = cfg.load_project(args.project)
    work_dir = project.get('work_dir', os.getcwd())
    dxf_path = project['file']['dxf']

    # 获取 geo_detect 配置
    geo_config = project.get('geo_detect', {})
    enabled = geo_config.get('enabled', True)
    mode = geo_config.get('mode', 'geo_only')
    rule_script_path = args.rules or geo_config.get('rule_script', '')

    print('=' * 60)
    print('[Step2b] 几何图形目标检测')
    print('=' * 60)
    print(f'DXF文件: {dxf_path}')
    print(f'模式:    {mode}')
    print(f'规则:    {rule_script_path}')

    if not enabled:
        print('\n⚠ geo_detect.enabled = false，跳过几何检测')
        sys.exit(0)

    if not rule_script_path:
        print('\n错误: 未指定规则脚本路径')
        print('请在 project.json 中配置 geo_detect.rule_script')
        print('或通过 --rules 参数指定')
        sys.exit(1)

    if not os.path.exists(dxf_path):
        print(f'\n错误: DXF文件不存在: {dxf_path}')
        print('请先运行 Step1 转换 DWG→DXF')
        sys.exit(1)

    # 加载规则脚本
    print('\n加载规则脚本...', flush=True)
    detect_fn = load_rule_script(rule_script_path)
    if detect_fn is None:
        sys.exit(1)
    print(f'  已加载: {rule_script_path}')

    # 读取 DXF
    print('\n读取 DXF...', flush=True)
    try:
        doc = ezdxf.readfile(dxf_path)
        print(f'  已读取: {dxf_path}')
        print(f'  模型空间图元数: {len(list(doc.modelspace()))}')
    except Exception as e:
        print(f'  错误: 读取 DXF 失败: {e}')
        sys.exit(1)

    # 执行检测
    print('\n执行几何检测...', flush=True)
    try:
        geo_targets = detect_fn(doc) or []
    except Exception as e:
        print(f'  错误: 检测执行失败: {e}')
        import traceback
        traceback.print_exc()
        sys.exit(1)

    if not geo_targets:
        print('\n⚠ 未找到任何几何目标！')
        print('请检查规则脚本定义是否与图纸中的几何图元匹配')
    else:
        # 统计
        by_type = {}
        for t in geo_targets:
            label = t.get('block_name', 'unknown')
            by_type.setdefault(label, []).append(t)
        print(f'\n检测结果:')
        print(f'  总计: {len(geo_targets)} 个目标')
        for label, lst in sorted(by_type.items()):
            print(f'  {label}: {len(lst)} 个')

    # 输出 geo_targets.json
    geo_output = {
        'total_count': len(geo_targets),
        'source': 'geo',
        'instances': geo_targets,
    }
    geo_output_path = os.path.join(work_dir, 'geo_targets.json')
    os.makedirs(os.path.dirname(geo_output_path), exist_ok=True)
    with open(geo_output_path, 'w', encoding='utf-8') as f:
        json.dump(geo_output, f, indent=2, ensure_ascii=False)
    print(f'\n已保存几何目标: {geo_output_path}')

    # 处理合并（hybrid 模式）
    if mode == 'hybrid':
        block_targets_path = os.path.join(work_dir, 'targets.json')
        merged = merge_targets(block_targets_path, geo_targets)

        merged_output = {
            'total_count': len(merged),
            'instances': merged,
        }
        # 覆盖写入 targets.json，供后续步骤直接使用
        merged_path = os.path.join(work_dir, 'targets.json')
        with open(merged_path, 'w', encoding='utf-8') as f:
            json.dump(merged_output, f, indent=2, ensure_ascii=False)
        print(f'已保存合并目标: {merged_path}（覆盖 targets.json，总计 {len(merged)} 个）')
    elif mode == 'geo_only':
        # geo_only 模式：将 geo_targets 写入 targets.json
        geo_only_output = {
            'total_count': len(geo_targets),
            'instances': geo_targets,
        }
        targets_path = os.path.join(work_dir, 'targets.json')
        with open(targets_path, 'w', encoding='utf-8') as f:
            json.dump(geo_only_output, f, indent=2, ensure_ascii=False)
        print(f'已覆盖 targets.json（geo_only 模式，{len(geo_targets)} 个几何目标）')

    print('\n[Step2b] 完成！')


if __name__ == '__main__':
    main()
