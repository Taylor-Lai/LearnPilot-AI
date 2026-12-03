"""Evaluate introductory exercises without handing source to a language runtime."""

import ast
import json
import math
import operator
import re
import sqlite3

ARITHMETIC = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
}


def _bounded(value):
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("结果超出数值范围")
    if len(str(value)) > 4096:
        raise ValueError("单个结果超过 4096 字符")
    return value


def _expression(node, names):
    if isinstance(node, ast.Constant) and type(node.value) in (str, int, float, bool, type(None)):
        return _bounded(node.value)
    if isinstance(node, ast.Name) and node.id in names:
        return names[node.id]
    if isinstance(node, (ast.List, ast.Tuple)):
        items = []
        for item in node.elts:
            items.append(_expression(item, names))
            _bounded(items)
        return items if isinstance(node, ast.List) else tuple(items)
    if isinstance(node, ast.Dict):
        result = {}
        for key, value in zip(node.keys, node.values, strict=True):
            result[_expression(key, names)] = _expression(value, names)
            _bounded(result)
        return result
    if isinstance(node, ast.BinOp) and type(node.op) in ARITHMETIC:
        left, right = _expression(node.left, names), _expression(node.right, names)
        if type(left) not in (int, float) or type(right) not in (int, float):
            raise ValueError("算术运算只接受数字")
        return _bounded(ARITHMETIC[type(node.op)](left, right))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = _expression(node.operand, names)
        if type(value) in (int, float):
            return value if isinstance(node.op, ast.UAdd) else -value
    if isinstance(node, ast.Subscript):
        source, key = _expression(node.value, names), _expression(node.slice, names)
        return source[key]
    raise ValueError("该表达式不在练习范围内")


def _python(code: str) -> list[str]:
    tree = ast.parse(code)
    if sum(1 for _ in ast.walk(tree)) > 350:
        raise ValueError("请将练习缩短到 350 个语法节点以内")
    names, lines = {}, []
    for statement in tree.body:
        if (
            isinstance(statement, ast.Assign)
            and len(statement.targets) == 1
            and isinstance(statement.targets[0], ast.Name)
        ):
            names[statement.targets[0].id] = _expression(statement.value, names)
        elif isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Call):
            call = statement.value
            if not isinstance(call.func, ast.Name) or call.func.id != "print" or call.keywords:
                raise ValueError(f"第 {statement.lineno} 行只支持 print 输出")
            lines.append(" ".join(str(_expression(arg, names)) for arg in call.args))
        else:
            raise ValueError(f"第 {statement.lineno} 行不在练习范围内")
    return lines


def _javascript(code: str) -> list[str]:
    """One declaration or console.log per line, with JSON literals or existing bindings."""
    names, lines = {}, []
    for number, line in enumerate(code.splitlines(), 1):
        line = line.strip().removesuffix(";").strip()
        if not line or line.startswith("//"):
            continue
        declaration = re.fullmatch(r"(?:const|let)\s+([A-Za-z_$][\w$]*)\s*=\s*(.+)", line)
        output = re.fullmatch(r"console\.log\((.+)\)", line)
        if not declaration and not output:
            raise ValueError(f"第 {number} 行支持变量声明与 console.log")
        expression = (declaration.group(2) if declaration else output.group(1)).strip()
        if expression in names:
            value = names[expression]
        else:
            try:
                value = json.loads(expression)
            except ValueError as exc:
                raise ValueError(f"第 {number} 行请输入 JSON 字面量或已声明变量") from exc
        _bounded(value)
        if declaration:
            name = declaration.group(1)
            if name in names:
                raise ValueError(f"第 {number} 行重复声明变量")
            names[name] = value
        else:
            lines.append(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False))
    return lines


def _select(code: str) -> list[str]:
    """Run one bounded read-only query in a fresh, isolated, empty database."""
    if not re.match(r"^\s*(SELECT|WITH|VALUES)\b", code, re.IGNORECASE):
        raise ValueError("请输入一条 SELECT、WITH 或 VALUES 查询")
    allowed = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_RECURSIVE}
    functions = {"abs", "avg", "count", "length", "lower", "max", "min", "round", "sum", "upper"}

    def authorize(action, _arg1, arg2, _database, _trigger):
        if action in allowed or (action == sqlite3.SQLITE_FUNCTION and arg2 in functions):
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY

    db = sqlite3.connect(":memory:")
    try:
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 16384)
        db.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, 16)
        db.set_authorizer(authorize)
        db.set_progress_handler(lambda: 1, 50000)
        cursor = db.execute(code)
        rows = cursor.fetchmany(101)
        if len(rows) > 100:
            raise ValueError("最多展示 100 行结果，请使用 LIMIT")
        return [" | ".join(str(value) for value in row) for row in rows]
    finally:
        db.close()


def run_practice(language: str, code: str) -> dict:
    try:
        if not code.strip() or len(code) > 8192:
            raise ValueError("请输入 1 至 8192 个字符的代码")
        if language.lower() == "python":
            lines = _python(code)
        elif language.lower() in {"javascript", "js"}:
            lines = _javascript(code)
        elif language.lower() == "sql":
            lines = _select(code)
        else:
            raise ValueError("在线计算支持 Python、JavaScript 和 SQL；其他源文件可下载后运行")
        output = "\n".join(lines)
        if len(output) > 16384:
            raise ValueError("输出超过 16384 字符")
        return {"success": True, "output": output, "error": ""}
    except (
        ValueError,
        TypeError,
        SyntaxError,
        ArithmeticError,
        LookupError,
        RecursionError,
        sqlite3.DatabaseError,
    ) as exc:
        return {"success": False, "output": "", "error": str(exc)}
