#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CAD设备插入技能 — 配置加载模块
从 project.json 加载所有项目参数。
"""
import json
import os

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT_DIR = os.path.join(SKILL_DIR, 'scripts')


def load_project(project_path=None):
    """加载 project.json"""
    if project_path is None:
        project_path = os.path.join(SKILL_DIR, 'project.json')
    if not os.path.exists(project_path):
        # 尝试工作目录中的 project.json
        cwd_project = os.path.join(os.getcwd(), 'project.json')
        if os.path.exists(cwd_project):
            project_path = cwd_project
    with open(project_path, 'r', encoding='utf-8') as f:
        return json.load(f)


def resolve_work_path(project, *paths):
    """在工作目录下拼接路径"""
    work_dir = project.get('work_dir', os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))))
    return os.path.abspath(os.path.join(work_dir, *paths))
