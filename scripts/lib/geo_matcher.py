#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
规则匹配引擎 — 按用户定义的几何组合规则从 DXF 模型空间中查找匹配

用法:
    from lib.geo_matcher import find_matches
    matches = find_matches(msp_entities, rules)

匹配流程:
    1. 按 composition 中每个 type 过滤并约束图元
    2. 搜索符合 composition 数量 + 空间关系的组合
    3. 对每个有效组合计算插入点和旋转角度
    4. 去重后返回
"""
import math
from collections import defaultdict
from lib.geo_detect_utils import (
    get_entity_midpoint,
    get_entity_endpoint,
    get_entity_direction,
    get_entity_center,
    get_entity_length,
    get_entity_radius,
    endpoint_distance_between_entities,
    min_distance_between_entities,
    angle_between_vectors,
    direction_from_points,
    distance_between_points,
    filter_entities_by_type,
    filter_by_constraints,
)


def find_matches(msp_entities, rules):
    """执行所有规则的匹配

    Args:
        msp_entities: list[entity], DXF 模型空间的图元列表
        rules: list[dict], 规则定义列表
    
    Returns:
        list[dict]: 匹配到的几何目标列表
    """
    all_matches = []

    for rule in rules:
        rule_matches = _match_single_rule(msp_entities, rule)
        all_matches.extend(rule_matches)

    # 全局去重
    all_matches = _deduplicate(all_matches)

    return all_matches


def _match_single_rule(msp_entities, rule):
    """对单条规则执行匹配"""
    composition = rule['composition']
    spatial_rules = rule.get('spatial_rules', [])
    insertion_spec = rule.get('insertion', {})
    label = rule.get('label', rule.get('name', 'unknown'))
    xscale_rule = rule.get('xscale_rule', 'hardcoded')

    # 1. 按类型过滤并应用约束
    candidates_by_type = {}
    for comp in composition:
        etype = comp['type']
        count = comp.get('count', 1)
        constraints = comp.get('constraints', {})
        layers = comp.get('layers', None)

        typed = filter_entities_by_type(msp_entities, etype, layers=layers)
        typed = filter_by_constraints(typed, constraints)

        if len(typed) < count:
            return []
        candidates_by_type[etype] = typed

    # 2. 搜索组合
    type_slots = []
    for comp in composition:
        etype = comp['type']
        count = comp.get('count', 1)
        for _ in range(count):
            type_slots.append(etype)

    if len(set(type_slots)) == 1:
        # 单类型匹配：纯 ARC / 纯 CIRCLE 等
        matches = _match_single_type(type_slots, candidates_by_type, spatial_rules)
    else:
        # 多类型组合：LINE + ARC 等
        matches = _search_combinations(
            type_slots, candidates_by_type, spatial_rules, msp_entities
        )

    # 3. 计算插入点和旋转
    result = []
    for match in matches:
        point_result = _compute_insertion_point_and_rotation(match, insertion_spec)
        if point_result is None or point_result[0] is None:
            continue
        px, py, rot = point_result

        handles = [str(e.dxf.handle) for e in match.values()]
        handle_sig = tuple(sorted(handles))

        xs = _compute_xscale(match, xscale_rule)

        result.append({
            'block_name': label,
            'x': round(px, 4),
            'y': round(py, 4),
            'rotation': round(rot, 2),
            'xscale': xs,
            'source': 'geo',
            'rule_name': rule.get('name', label),
            'entity_handles': sorted(handles),
            '_handle_sig': handle_sig,
        })

    return result


def _search_combinations(type_slots, candidates_by_type, spatial_rules, msp_entities):
    """搜索图元组合

    策略: 对每种类型，取第一个 count 个候选与另一种类型的候选组合验证

    Args:
        type_slots: list[str], 如 ["LINE", "ARC"]
        candidates_by_type: dict[str, list[entity]], 按类型分组的候选列表
        spatial_rules: list[dict], 空间关系规则
        msp_entities: list[entity], 原始图元列表

    Returns:
        list[dict]: 每个元素是 {(type, index): entity} 的映射
    """
    # 统计每种类型需要的数量
    type_counts = defaultdict(int)
    for t in type_slots:
        type_counts[t] += 1

    # 选取主类型（候选最少的那种，缩小搜索空间）
    main_type = min(type_counts.keys(), key=lambda t: len(candidates_by_type.get(t, [])))

    # 确定主要组合方式: 获取主类型的候选列表
    main_candidates = candidates_by_type.get(main_type, [])
    if not main_candidates:
        return []

    # 对主类型的每个候选，查找其他类型的配对候选
    matches = []
    used_entities = set()  # 避免图元被多个组合重复使用

    for main_ent in main_candidates:
        if id(main_ent) in used_entities:
            continue

        # 搜索该主图元的配对
        found = _search_for_main_entity(
            main_ent, main_type, type_counts, candidates_by_type,
            spatial_rules, used_entities
        )
        if found:
            matches.append(found)
            # 标记所有使用的图元
            for e in found.values():
                used_entities.add(id(e))

    return matches


def _search_for_main_entity(main_ent, main_type, type_counts, candidates_by_type,
                            spatial_rules, used_entities):
    """为一个主图元搜索完整组合

    构建: {("LINE", 0): ent, ("ARC", 0): ent, ...}
    """
    # 初始化组合映射
    combo = {(main_type, 0): main_ent}

    # 其他类型
    other_types = [t for t in type_counts if t != main_type]

    # 对每种其他类型，找最匹配的候选
    for otype in other_types:
        need_count = type_counts[otype]
        candidates = candidates_by_type.get(otype, [])

        # 过滤已使用的
        available = [e for e in candidates if id(e) not in used_entities and e != main_ent]

        if len(available) < need_count:
            return None

        # 按距离主图元的距离排序（由近到远）
        scored = []
        for e in available:
            dist = min_distance_between_entities(main_ent, e)
            scored.append((dist, e))
        scored.sort(key=lambda x: x[0])

        # 取最近的 need_count 个
        for i in range(need_count):
            if i < len(scored):
                combo[(otype, i)] = scored[i][1]

    # 验证所有空间规则
    if _validate_spatial_rules(combo, spatial_rules):
        return combo

    return None


def _match_single_type(type_slots, candidates_by_type, spatial_rules):
    """单类型图元匹配 — 当 composition 中只有一种图元类型时使用

    count=1: 每个候选图元独立为一个目标
    count=2+: 图元间配对，通过 spatial_rules 验证

    Args:
        type_slots: list[str], 如 ["ARC", "ARC"] 或 ["CIRCLE"]
        candidates_by_type: dict[str, list[entity]]
        spatial_rules: list[dict]

    Returns:
        list[dict]: 组合列表，每个元素是 {(type, index): entity}
    """
    etype = type_slots[0]
    count = len(type_slots)
    candidates = candidates_by_type.get(etype, [])

    if len(candidates) < count:
        return []

    combos = []
    used = set()

    if count == 1:
        for ent in candidates:
            if id(ent) in used:
                continue
            combo = {(etype, 0): ent}
            if _validate_spatial_rules(combo, spatial_rules):
                combos.append(combo)
                used.add(id(ent))
    else:
        # 多图元配对
        for i in range(len(candidates)):
            if id(candidates[i]) in used:
                continue
            for j in range(i + 1, len(candidates)):
                if id(candidates[j]) in used:
                    continue
                combo = {(etype, 0): candidates[i],
                         (etype, 1): candidates[j]}
                if _validate_spatial_rules(combo, spatial_rules):
                    combos.append(combo)
                    used.add(id(candidates[i]))
                    used.add(id(candidates[j]))
                    break

    return combos


def _validate_spatial_rules(combo, spatial_rules):
    """验证一组组合是否满足所有空间关系规则

    combo: {(type, index): entity}

    支持的 spatial_rules:
        - {"relation": "endpoint_connect", "entity_a": "LINE", "entity_b": "ARC",
           "max_distance": 10}
        - {"relation": "angle_between", "entity_a": "LINE", "entity_b": "ARC",
           "min_deg": 80, "max_deg": 100}
        - {"relation": "parallel", "entity_a": "LINE", "entity_b": "LINE",
           "max_angle_diff": 10}
        - {"relation": "perpendicular", "entity_a": "...", "entity_b": "...",
           "max_angle_diff": 10}
        - {"relation": "endpoint_connect", "entity_a0": "LINE0", "entity_b0": "ARC0",
           "entity_a1": "LINE1", "entity_b1": "ARC1", "max_distance": 10}
    """
    if not spatial_rules:
        return True

    for rule in spatial_rules:
        relation = rule.get('relation', '')

        if relation == 'endpoint_connect':
            # 解析实体对
            pairs = _parse_entity_pairs(rule, combo)
            for (e_a, e_b), max_dist in pairs:
                if e_a is None or e_b is None:
                    return False
                dist = endpoint_distance_between_entities(e_a, e_b)
                if dist > max_dist:
                    return False

        elif relation == 'angle_between':
            e_a = _resolve_entity(rule.get('entity_a'), combo)
            e_b = _resolve_entity(rule.get('entity_b'), combo)
            if e_a is None or e_b is None:
                return False
            dir_a = get_entity_direction(e_a)
            dir_b = get_entity_direction(e_b)
            angle = angle_between_vectors(dir_a, dir_b)
            min_deg = rule.get('min_deg', 0)
            max_deg = rule.get('max_deg', 180)
            if angle < min_deg or angle > max_deg:
                return False

        elif relation == 'parallel':
            e_a = _resolve_entity(rule.get('entity_a'), combo)
            e_b = _resolve_entity(rule.get('entity_b'), combo)
            if e_a is None or e_b is None:
                return False
            dir_a = get_entity_direction(e_a)
            dir_b = get_entity_direction(e_b)
            angle = angle_between_vectors(dir_a, dir_b)
            max_diff = rule.get('max_angle_diff', 15)
            # 平行 = 夹角接近 0 或 180
            if angle > max_diff and (180 - angle) > max_diff:
                return False

        elif relation == 'perpendicular':
            e_a = _resolve_entity(rule.get('entity_a'), combo)
            e_b = _resolve_entity(rule.get('entity_b'), combo)
            if e_a is None or e_b is None:
                return False
            dir_a = get_entity_direction(e_a)
            dir_b = get_entity_direction(e_b)
            angle = angle_between_vectors(dir_a, dir_b)
            max_diff = rule.get('max_angle_diff', 15)
            # 垂直 = 夹角接近 90
            if abs(angle - 90) > max_diff:
                return False

        else:
            # 未知关系类型，跳过
            pass

    return True


def _parse_entity_pairs(rule, combo):
    """解析 endpoint_connect 规则中的实体对

    支持:
        - 单一对: entity_a, entity_b
        - 多对: entity_a0+entity_b0, entity_a1+entity_b1 (用于双门)
    """
    pairs = []
    max_dist = rule.get('max_distance', 10)

    # 检查是否有 entity_a0 这样的多对格式
    multi = False
    for key in rule:
        if key.startswith('entity_a') and len(key) > len('entity_a'):
            multi = True
            break

    if multi:
        # 多对格式: entity_a0, entity_a1, entity_b0, entity_b1
        i = 0
        while f'entity_a{i}' in rule and f'entity_b{i}' in rule:
            e_a = _resolve_entity(rule[f'entity_a{i}'], combo)
            e_b = _resolve_entity(rule[f'entity_b{i}'], combo)
            pairs.append(((e_a, e_b), max_dist))
            i += 1
    else:
        # 单一对
        e_a = _resolve_entity(rule.get('entity_a'), combo)
        e_b = _resolve_entity(rule.get('entity_b'), combo)
        pairs.append(((e_a, e_b), max_dist))

    return pairs


def _resolve_entity(entity_ref, combo):
    """从组合中解析出实体

    entity_ref: "LINE" -> 使用索引0的LINE
                 "LINE0" -> 使用索引0的LINE
                 "LINE1" -> 使用索引1的LINE
    """
    if entity_ref is None:
        return None

    # 解析类型和索引
    import re
    m = re.match(r'([A-Z_]+)(\d*)', entity_ref)
    if not m:
        return None
    etype = m.group(1)
    idx_str = m.group(2)
    idx = int(idx_str) if idx_str else 0

    return combo.get((etype, idx))


def _compute_insertion_point_and_rotation(combo, insertion_spec):
    """根据插入点规则计算 (x, y, rotation)

    Args:
        combo: {(type, index): entity}
        insertion_spec: dict
            ref_entity: str, 参考图元类型（如 "LINE"）
            point_type: str, 点类型
                "midpoint" - 中点
                "endpoint_start" - 起点
                "endpoint_end" - 终点
                "center" - 圆心/弧心
            rotation_ref: str, 旋转参考图元类型
            rotation_axis: str, "direction" - 方向 / "normal" - 法线

    Returns:
        tuple: (x, y, rotation_deg) 或 (None, None, None)
    """
    if not insertion_spec:
        return (None, None, None)

    ref_entity = _resolve_entity(insertion_spec.get('ref_entity', ''), combo)
    rot_entity = _resolve_entity(insertion_spec.get('rotation_ref',
                                                     insertion_spec.get('ref_entity', '')), combo)

    if ref_entity is None or rot_entity is None:
        return (None, None, None)

    # 计算插入点
    point_type = insertion_spec.get('point_type', 'midpoint')
    if point_type == 'midpoint':
        pt = get_entity_midpoint(ref_entity)
    elif point_type == 'endpoint_start':
        pt = get_entity_endpoint(ref_entity, 'start')
    elif point_type == 'endpoint_end':
        pt = get_entity_endpoint(ref_entity, 'end')
    elif point_type == 'center':
        pt = get_entity_center(ref_entity)
    else:
        pt = get_entity_midpoint(ref_entity)

    if pt is None:
        return (None, None, None)

    # 计算旋转
    rotation_axis = insertion_spec.get('rotation_axis', 'direction')
    if rotation_axis == 'direction':
        rot = get_entity_direction(rot_entity)
    elif rotation_axis == 'normal':
        # 法线 = 方向 + 90度
        rot = (get_entity_direction(rot_entity) + 90) % 360
    else:
        rot = get_entity_direction(rot_entity)

    return (pt[0], pt[1], rot)


def _deduplicate(matches):
    """按 _handle_sig 去重，相同句柄集合只保留第一个"""
    seen = set()
    result = []
    for m in matches:
        sig = m.get('_handle_sig')
        if sig and sig not in seen:
            seen.add(sig)
            # 去掉内部使用的 _handle_sig
            m_copy = {k: v for k, v in m.items() if k != '_handle_sig'}
            result.append(m_copy)
        elif not sig:
            result.append(m)
    return result


def _compute_xscale(combo, xscale_rule):
    """根据 xscale 规则计算 xscale 值

    Args:
        combo: {(type, index): entity}
        xscale_rule: str
            'hardcoded' — 固定 -1.0 (默认，向后兼容)
            'from_extrusion' — 根据实体 extrusion Z 判定 (Z<0→-1.0, Z>0→1.0)

    Returns:
        float: -1.0 或 1.0
    """
    if xscale_rule == 'from_extrusion':
        first_ent = next(iter(combo.values()))
        try:
            ext_z = first_ent.dxf.extrusion[2]
            return -1.0 if ext_z < 0 else 1.0
        except (AttributeError, IndexError):
            return -1.0
    return -1.0
