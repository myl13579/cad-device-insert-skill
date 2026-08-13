#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Step1: DWG → DXF 转换
========================
从 project.json 读取 DWG 路径，自动转换为 DXF。
支持 LibreDWG → 浩辰CAD COM 降级链路。

用法:
  python step1_convert_dwg.py --project 项目目录/project.json
"""
import sys
import os
import subprocess
import json
import argparse

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
import config as cfg

from lib.com_utils import get_gcad


def find_libredwg():
    """查找 LibreDWG 的 dwg2dxf.exe"""
    candidates = [
        'D:/LibreDWG/dwg2dxf.exe',
        'D:/LibreDWG/bin/dwg2dxf.exe',
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    try:
        result = subprocess.run(
            ['where.exe', 'dwg2dxf'],
            capture_output=True, encoding='gbk', errors='ignore',
            timeout=5
        )
        if result.returncode == 0 and result.stdout:
            return result.stdout.strip().split('\n')[0]
    except Exception:
        pass
    return None


def convert_libredwg(dwg_path, dxf_path):
    """方法1: 使用 LibreDWG dwg2dxf 转换"""
    exe = find_libredwg()
    if not exe:
        print(f'  [LibreDWG] 未找到 dwg2dxf.exe，跳过')
        return False

    print(f'  [LibreDWG] 使用: {exe}')
    import shutil
    out_dir = os.path.dirname(dxf_path)
    os.makedirs(out_dir, exist_ok=True)

    tmp_out = os.path.splitext(dwg_path)[0] + '.dxf'
    if os.path.exists(tmp_out):
        os.remove(tmp_out)

    try:
        result = subprocess.run(
            [exe, dwg_path],
            capture_output=True,
            encoding='gbk', errors='ignore',
            timeout=60
        )
        if os.path.exists(tmp_out):
            os.makedirs(os.path.dirname(dxf_path), exist_ok=True)
            if os.path.abspath(tmp_out) != os.path.abspath(dxf_path):
                shutil.move(tmp_out, dxf_path)
            print(f'  ✓ LibreDWG 转换成功: {dxf_path}')
            return True
        elif result.returncode != 0:
            print(f'  [LibreDWG] 转换失败 (code={result.returncode})')
            if result.stderr:
                print(f'  stderr: {result.stderr.strip()[:200]}')
        else:
            print(f'  [LibreDWG] 未生成输出文件')
    except Exception as e:
        print(f'  [LibreDWG] 异常: {e}')

    return False


def convert_gcad(dwg_path, dxf_path):
    """方法2: 使用浩辰CAD COM 接口另存为 DXF"""
    try:
        import pythoncom
        import win32com.client
    except ImportError:
        print(f'  [浩辰CAD] 未安装 pywin32，跳过')
        return False

    print('  [浩辰CAD] 尝试通过 COM 接口转换...')
    cad = None
    doc = None
    try:
        pythoncom.CoInitialize()
        cad = get_gcad('GCAD.Application')
        cad.Visible = False

        doc = cad.Documents.Open(dwg_path)
        if not doc:
            print('  [浩辰CAD] 打开图纸失败')
            return False

        os.makedirs(os.path.dirname(dxf_path), exist_ok=True)
        doc.SaveAs(dxf_path, 61)
        doc.Close()

        if os.path.exists(dxf_path):
            print(f'  ✓ 浩辰CAD 转换成功: {dxf_path}')
            return True
        else:
            print('  [浩辰CAD] 保存未生成文件')
    except Exception as e:
        print(f'  [浩辰CAD] 异常: {e}')
    finally:
        try:
            if doc:
                try: doc.Close()
                except: pass
            if cad:
                try: cad.Quit()
                except: pass
            pythoncom.CoUninitialize()
        except:
            pass

    return False


def main():
    parser = argparse.ArgumentParser(description='Step1: DWG→DXF转换')
    parser.add_argument('--project', help='project.json路径')
    args = parser.parse_args()

    project = cfg.load_project(args.project)
    dwg_path = project['file']['dwg']
    dxf_path = project['file']['dxf']

    print('=' * 60)
    print('[Step1] DWG → DXF 转换')
    print('=' * 60)
    print(f'输入 DWG: {dwg_path}')
    print(f'输出 DXF: {dxf_path}')
    print()

    # DXF 已存在且为最新则跳过
    if os.path.exists(dxf_path) and os.path.exists(dwg_path):
        if os.path.getmtime(dxf_path) >= os.path.getmtime(dwg_path):
            print(f'DXF 文件已为最新，跳过转换')
            sys.exit(0)

    if not os.path.exists(dwg_path):
        print(f'错误: DWG 文件不存在: {dwg_path}')
        print('请检查 project.json 中的 file.dwg')
        sys.exit(1)

    print('开始转换...')
    if convert_libredwg(dwg_path, dxf_path):
        sys.exit(0)
    if convert_gcad(dwg_path, dxf_path):
        sys.exit(0)

    print()
    print('✗ 自动转换失败，请手动在浩辰CAD中另存为 DXF。')
    sys.exit(1)


if __name__ == '__main__':
    main()
