#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
嵌套块检测工具 — 自动发现目标块在图纸中的位置（直接或嵌套）
"""
import ezdxf


def find_target_instances(dxf_path, target_block_names):
    """
    从DXF中找到所有目标块的实例。
    支持直接（modelspace中）和嵌套（在其它块定义内部）两种情况。

    返回 dict:
    {
        "total_count": 数量,
        "direct": [
            {"block_name": ..., "x": ..., "y": ..., "rotation": ..., "xscale": ..., "layer": ...},
            ...
        ],
        "nested": [
            {"block_name": ..., "x": ..., "y": ..., "rotation": ..., "xscale": ..., "layer": ...,
             "nested_in": "父块名", "parent_x": ..., "parent_y": ...},
            ...
        ],
        "instances": [...]  # 合并后的所有实例
    }
    """
    target_set = set(target_block_names)
    doc = ezdxf.readfile(dxf_path)

    direct_instances = []
    nested_candidates = {}  # parent_block_name -> [child_entities]
    parent_blocks_seen = set()

    # 1. 检查模型空间中的直接INSERT
    for entity in doc.modelspace().query('INSERT'):
        if entity.dxf.name in target_set:
            direct_instances.append(_extract_info(entity, doc))

    # 2. 扫描所有块定义，找目标块被嵌套的地方
    for block in doc.blocks:
        block_name = block.name
        # 跳过匿名块（*打头）和图纸空间布局
        if block_name.startswith('*') or block_name.startswith('$'):
            continue
        # 跳过已经是目标块的块定义
        if block_name in target_set:
            continue

        for entity in block:
            if entity.dxftype() == 'INSERT' and entity.dxf.name in target_set:
                nested_candidates.setdefault(block_name, [])
                info = _extract_info(entity, doc, is_nested=True)
                info['parent_block'] = block_name
                nested_candidates[block_name].append(info)

    # 3. 对嵌套情况，找父块在modelspace中的INSERT
    nested_instances = []
    for parent_block_name, children in nested_candidates.items():
        # 找modelspace中所有父块的INSERT
        parent_refs = list(doc.modelspace().query(
            f'INSERT[name=="{parent_block_name}"]'))
        if not parent_refs:
            # 父块在模型空间中无引用时，直接使用块定义内的原始坐标
            # pw：父块可能以单位矩阵(0,0,0)插入，此时块定义坐标=模型空间坐标
            for child in children:
                nested_instances.append({
                    'block_name': child['block_name'],
                    'x': child['x'],
                    'y': child['y'],
                    'rotation': child['rotation'],
                    'xscale': child['xscale'],
                    'layer': child['layer'],
                    'nested_in': parent_block_name,
                    'fallback': True
                })
            print(f'  提示: 目标嵌套在 {parent_block_name} 中，'
                  f'模型空间无父块引用，使用块定义原始坐标（{len(children)}个）')
            continue

        for parent_ref in parent_refs:
            m = parent_ref.matrix44()
            parent_x = parent_ref.dxf.insert.x
            parent_y = parent_ref.dxf.insert.y
            parent_rot = parent_ref.dxf.rotation
            parent_xs = parent_ref.dxf.xscale

            for child in children:
                # 坐标变换：块局部坐标 → 模型空间坐标
                world = m.transform((child['x'], child['y'], 0.0))

                # 旋转：父块旋转 + 子块旋转（xscale镜像时方向反转）
                if parent_xs < 0:
                    child_rot = (-child['rotation']) % 360
                else:
                    child_rot = child['rotation']
                world_rot = (parent_rot + child_rot) % 360

                # xscale：父块 * 子块
                world_xs = parent_xs * child['xscale']

                nested_instances.append({
                    'block_name': child['block_name'],
                    'x': round(world[0], 4),
                    'y': round(world[1], 4),
                    'rotation': round(world_rot, 2),
                    'xscale': world_xs,
                    'layer': child['layer'],
                    'nested_in': parent_block_name,
                    'parent_x': round(parent_x, 4),
                    'parent_y': round(parent_y, 4),
                    'local_x': round(child['x'], 4),
                    'local_y': round(child['y'], 4),
                })

    # 4. 合并所有实例
    all_instances = direct_instances + nested_instances

    # 5. 去重（相同坐标 ±0.5 欧几里得距离内的视为重复）
    unique = _deduplicate(all_instances)

    return {
        'total_count': len(unique),
        'direct_count': len(direct_instances),
        'nested_count': len(nested_instances),
        'nested_fallback_count': sum(1 for n in nested_instances if n.get('fallback')),
        'direct': direct_instances,
        'nested': nested_instances,
        'instances': unique
    }


def _extract_info(entity, doc, is_nested=False):
    """从INSERT实体提取信息"""
    insert = entity.dxf.insert
    return {
        'block_name': entity.dxf.name,
        'x': round(insert.x, 4),
        'y': round(insert.y, 4),
        'rotation': round(entity.dxf.rotation, 2),
        'xscale': entity.dxf.xscale,
        'layer': entity.dxf.layer,
    }


def _deduplicate(instances, threshold=0.001):
    """按坐标去重：相同block_name + 坐标差 < threshold 的只保留第一个"""
    if not instances:
        return []
    unique = [instances[0]]
    for inst in instances[1:]:
        is_dup = False
        for u in unique:
            if inst['block_name'] != u['block_name']:
                continue  # 不同块名不比较
            dx = inst['x'] - u['x']
            dy = inst['y'] - u['y']
            if (dx * dx + dy * dy) < threshold * threshold:
                is_dup = True
                break
        if not is_dup:
            unique.append(inst)
    return unique
