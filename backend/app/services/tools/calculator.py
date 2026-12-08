"""Safe AST-based calculator tool supporting arithmetic, percentages, powers, and square roots."""

import ast
import math
import operator
import re
from dataclasses import dataclass

_MAX_EXPRESSION_LENGTH = 200
_MAX_EXPONENT = 1000
_MAX_MAGNITUDE = 1e15

_BINARY_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_PERCENT_OF_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*%\s+of\s+(-?\d+(?:\.\d+)?|\([^)]+\))",
    re.IGNORECASE,
)
_ADD_SUB_PERCENT_RE = re.compile(
    r"(\d+(?:\.\d+)?|\([^)]+\))\s*([+-])\s*(\d+(?:\.\d+)?)\s*%"
)
_STANDALONE_PERCENT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*%")


class CalculatorError(ValueError):
    """Raised when an arithmetic expression is invalid, unsafe, or out of bounds."""


@dataclass(frozen=True, slots=True)
class CalculationResult:
    """Structured result returned by CalculatorService."""

    original_expression: str
    normalized_expression: str
    result: float
    formatted_result: str


class CalculatorService:
    """Safely evaluates mathematical expressions without Python eval()."""

    @staticmethod
    def normalize_expression(expression: str) -> str:
        """Normalize user-friendly notations (^, percentages, unicode symbols) into Python AST syntax."""
        expr = (expression or "").strip()
        if not expr:
            raise CalculatorError("Expression must not be empty.")
        if len(expr) > _MAX_EXPRESSION_LENGTH:
            raise CalculatorError(f"Expression exceeds {_MAX_EXPRESSION_LENGTH} characters.")

        expr = expr.replace("×", "*").replace("÷", "/").replace("^", "**")
        expr = _PERCENT_OF_RE.sub(r"((\1/100)*(\2))", expr)
        expr = _ADD_SUB_PERCENT_RE.sub(r"(\1 \2 (\1*(\3/100)))", expr)
        expr = _STANDALONE_PERCENT_RE.sub(r"(\1/100)", expr)
        return expr

    @classmethod
    def calculate(cls, expression: str) -> CalculationResult:
        """Parse and safely evaluate a mathematical expression."""
        normalized = cls.normalize_expression(expression)
        try:
            tree = ast.parse(normalized, mode="eval")
        except SyntaxError as exc:
            raise CalculatorError("Invalid mathematical expression syntax.") from exc

        value = cls._eval_node(tree.body)
        if not math.isfinite(value) or abs(value) > _MAX_MAGNITUDE:
            raise CalculatorError("Calculation result is out of safe numeric bounds.")

        rounded = round(value, 10)
        if rounded.is_integer():
            formatted = str(int(rounded))
        else:
            formatted = f"{rounded:.10f}".rstrip("0").rstrip(".")

        return CalculationResult(
            original_expression=expression.strip(),
            normalized_expression=normalized,
            result=float(rounded),
            formatted_result=formatted,
        )

    @classmethod
    def _eval_node(cls, node: ast.AST) -> float:
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(
            node.value, bool
        ):
            val = float(node.value)
            if abs(val) > _MAX_MAGNITUDE:
                raise CalculatorError("Numeric literal exceeds safe bounds.")
            return val

        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
            return _UNARY_OPS[type(node.op)](cls._eval_node(node.operand))

        if isinstance(node, ast.BinOp) and type(node.op) in _BINARY_OPS:
            left = cls._eval_node(node.left)
            right = cls._eval_node(node.right)

            if isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)) and right == 0:
                raise CalculatorError("Division by zero is not allowed.")
            if isinstance(node.op, ast.Pow) and abs(right) > _MAX_EXPONENT:
                raise CalculatorError(f"Exponent exceeds safe limit ({_MAX_EXPONENT}).")

            try:
                res = float(_BINARY_OPS[type(node.op)](left, right))
            except OverflowError as exc:
                raise CalculatorError("Numeric overflow during calculation.") from exc
            return res

        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            func_name = node.func.id.lower()
            if func_name == "sqrt" and len(node.args) == 1 and not node.keywords:
                arg = cls._eval_node(node.args[0])
                if arg < 0:
                    raise CalculatorError("Square root of a negative number is not supported.")
                return math.sqrt(arg)
            if func_name == "abs" and len(node.args) == 1 and not node.keywords:
                return abs(cls._eval_node(node.args[0]))
            raise CalculatorError(f"Unsupported function '{node.func.id}'. Allowed: sqrt, abs.")

        raise CalculatorError("Unsupported or unsafe expression construct.")
