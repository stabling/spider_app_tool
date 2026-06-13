# analyze_deps.py
import ast
import os
from pathlib import Path
import pkg_resources
import sys
import importlib

# 标准库列表
STDLIB_MODULES = {
    'os', 'sys', 'ast', 'pathlib', 'pkg_resources', 'importlib', 'collections',
    'datetime', 'dateutil', 'hashlib', 'json', 'logging', 'random', 'string',
    'struct', 'threading', 'time', 'typing', 'urllib', 'uuid', 'base64',
    'configparser', 'socket', 'ipaddress', 'asyncio', 'PIL', 'cv2', 'snowflake'
}


def find_imports(directory):
    imports = set()
    main_imports = set()

    # 分析 xiecheng_hot_air_tool_main.py
    main_path = os.path.join(directory, 'xiecheng_hot_air_tool_main.py')
    if os.path.exists(main_path):
        try:
            with open(main_path, 'r', encoding='utf-8', errors='ignore') as f:
                tree = ast.parse(f.read())
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for name in node.names:
                            module_name = name.name.split('.')[0]
                            if module_name not in STDLIB_MODULES and not module_name.startswith('apps.'):
                                main_imports.add(module_name)
                    elif isinstance(node, ast.ImportFrom):
                        if node.module:
                            module_name = node.module.split('.')[0]
                            if module_name not in STDLIB_MODULES and not module_name.startswith('apps.'):
                                main_imports.add(module_name)
        except Exception as e:
            print(f"Error parsing xiecheng_hot_air_tool_main.py: {e}")

    # 遍历 apps 目录
    apps_dir = os.path.join(directory, 'apps')
    if not os.path.exists(apps_dir):
        print(f"错误：找不到 apps 目录: {apps_dir}")
        return imports, main_imports

    for root, dirs, files in os.walk(apps_dir):
        for file in files:
            if file.endswith('.py'):
                file_path = os.path.join(root, file)
                try:
                    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                        tree = ast.parse(f.read())
                        for node in ast.walk(tree):
                            if isinstance(node, ast.Import):
                                for name in node.names:
                                    module_name = name.name.split('.')[0]
                                    if module_name not in STDLIB_MODULES and not module_name.startswith('apps.'):
                                        imports.add(module_name)
                            elif isinstance(node, ast.ImportFrom):
                                if node.module:
                                    module_name = node.module.split('.')[0]
                                    if module_name not in STDLIB_MODULES and not module_name.startswith('apps.'):
                                        imports.add(module_name)
                except Exception as e:
                    print(f"Error parsing {file_path}: {e}")
    return imports, main_imports


def get_package_version(package_name):
    try:
        return pkg_resources.get_distribution(package_name).version
    except:
        return "标准库"


if __name__ == "__main__":
    project_dir = Path(__file__).parent
    imports, main_imports = find_imports(project_dir)

    print("\nxiecheng_hot_air_tool_main.py 使用的第三方模块：")
    print("=" * 50)
    print("包名\t\t版本")
    print("-" * 50)
    for imp in sorted(main_imports):
        version = get_package_version(imp)
        print(f"{imp}\t\t{version}")

    print("\napps 目录使用的第三方模块：")
    print("=" * 50)
    print("包名\t\t版本")
    print("-" * 50)
    for imp in sorted(imports):
        version = get_package_version(imp)
        print(f"{imp}\t\t{version}")

    print("\n所有模块的并集：")
    print("=" * 50)
    print("包名\t\t版本")
    print("-" * 50)
    all_imports = sorted(imports.union(main_imports))
    for imp in all_imports:
        version = get_package_version(imp)
        print(f"{imp}\t\t{version}")