#!/usr/bin/env python3
"""
complexity_checker.py

A command-line static analysis tool that scans Python source files for
common patterns that lead to poor time or space complexity, and reports
them with line numbers, severity, and suggested fixes.

Usage:
    python3 complexity_checker.py file1.py [file2.py ...]
    python3 complexity_checker.py --json file.py
    python3 complexity_checker.py --no-color file.py
"""

import ast
import argparse
import json
import sys
from pathlib import Path


# ANSI colors for terminal output
COLORS = {
    "HIGH": "\033[91m",    # red
    "MEDIUM": "\033[93m",  # yellow
    "LOW": "\033[94m",     # blue
    "RESET": "\033[0m",
    "BOLD": "\033[1m",
}


class Issue:
    """A single detected complexity issue."""

    def __init__(self, line, severity, category, message, suggestion):
        self.line = line
        self.severity = severity
        self.category = category
        self.message = message
        self.suggestion = suggestion

    def to_dict(self):
        return {
            "line": self.line,
            "severity": self.severity,
            "category": self.category,
            "message": self.message,
            "suggestion": self.suggestion,
        }


class ComplexityVisitor(ast.NodeVisitor):
    """Walks a Python AST and flags time/space complexity smells."""

    def __init__(self):
        self.issues = []
        self.loop_depth = 0
        self._flagged = set()  # ids of nodes already reported (avoids dupes from nested loops)

    # ------------------------------------------------------------------
    # Loops
    # ------------------------------------------------------------------
    def visit_For(self, node):
        self._enter_loop(node, "for")

    def visit_While(self, node):
        self._enter_loop(node, "while")

    def _enter_loop(self, node, kind):
        self.loop_depth += 1
        if self.loop_depth >= 2:
            self.issues.append(Issue(
                line=node.lineno,
                severity="HIGH" if self.loop_depth >= 3 else "MEDIUM",
                category="Time",
                message=(f"Nested {kind} loop at depth {self.loop_depth} "
                         f"- likely O(n^{self.loop_depth}) or worse"),
                suggestion=("Re-examine whether all levels of nesting are "
                             "needed. Look for hashing, sorting, or "
                             "precomputation that could replace inner loops."),
            ))
        self._scan_loop_body(node)
        self.generic_visit(node)
        self.loop_depth -= 1

    def _scan_loop_body(self, node):
        for child in ast.walk(node):
            if child is node or id(child) in self._flagged:
                continue

            # x += y  (string/list concatenation growth)
            if isinstance(child, ast.AugAssign) and isinstance(child.op, ast.Add):
                self._flagged.add(id(child))
                self.issues.append(Issue(
                    line=child.lineno,
                    severity="MEDIUM",
                    category="Time",
                    message="'+=' inside a loop can be O(n) per iteration for strings/lists",
                    suggestion=("For strings, build a list and use ''.join() "
                                 "at the end. For lists, use .append()/.extend() "
                                 "or a list comprehension."),
                ))

            # result = result + [...]  (list concat creating new list each time)
            if (isinstance(child, ast.Assign)
                    and isinstance(child.value, ast.BinOp)
                    and isinstance(child.value.op, ast.Add)
                    and len(child.targets) == 1
                    and isinstance(child.targets[0], ast.Name)
                    and isinstance(child.value.left, ast.Name)
                    and child.targets[0].id == child.value.left.id):
                self._flagged.add(id(child))
                self.issues.append(Issue(
                    line=child.lineno,
                    severity="MEDIUM",
                    category="Time",
                    message=(f"'{child.targets[0].id} = {child.targets[0].id} + ...' "
                             "inside a loop recreates the whole list each time (O(n) per iteration)"),
                    suggestion="Use .append()/.extend() to grow the list in place.",
                ))

            # x in some_name  /  x not in some_name
            if isinstance(child, ast.Compare):
                for op, comparator in zip(child.ops, child.comparators):
                    if isinstance(op, (ast.In, ast.NotIn)) and isinstance(comparator, ast.Name):
                        self._flagged.add(id(child))
                        self.issues.append(Issue(
                            line=child.lineno,
                            severity="LOW",
                            category="Time",
                            message=(f"Membership test against '{comparator.id}' inside a loop "
                                     "is O(n) if it's a list or tuple"),
                            suggestion=f"If '{comparator.id}' doesn't need order/duplicates, store it as a set for O(1) lookups.",
                        ))

            # sort()/sorted() inside a loop
            if isinstance(child, ast.Call):
                fname = self._call_name(child)
                if fname in ("sort", "sorted"):
                    self._flagged.add(id(child))
                    self.issues.append(Issue(
                        line=child.lineno,
                        severity="MEDIUM",
                        category="Time",
                        message=f"'{fname}()' called inside a loop - sorting is O(n log n) per call",
                        suggestion="Sort once outside the loop, or use a heap (heapq) if you need an updated order each iteration.",
                    ))
                # list.insert(0, ...) is O(n)
                if fname == "insert" and isinstance(child.func, ast.Attribute):
                    if child.args and isinstance(child.args[0], ast.Constant) and child.args[0].value == 0:
                        self._flagged.add(id(child))
                        self.issues.append(Issue(
                            line=child.lineno,
                            severity="MEDIUM",
                            category="Time",
                            message="'.insert(0, ...)' inside a loop is O(n) per call, leading to O(n^2) overall",
                            suggestion="Use collections.deque and .appendleft() for O(1) insertion at the front.",
                        ))

            # New collection literal created inside the loop body
            if isinstance(child, (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp)):
                self._flagged.add(id(child))
                self.issues.append(Issue(
                    line=child.lineno,
                    severity="LOW",
                    category="Space",
                    message="New list/dict/set literal created on every loop iteration",
                    suggestion="If its contents don't depend on the loop variable, build it once before the loop.",
                ))

    @staticmethod
    def _call_name(node):
        func = node.func
        if isinstance(func, ast.Attribute):
            return func.attr
        if isinstance(func, ast.Name):
            return func.id
        return None

    # ------------------------------------------------------------------
    # Functions
    # ------------------------------------------------------------------
    def visit_FunctionDef(self, node):
        if self._is_recursive(node) and not self._has_memoization(node):
            self.issues.append(Issue(
                line=node.lineno,
                severity="HIGH",
                category="Time",
                message=f"Function '{node.name}' calls itself but has no caching/memoization",
                suggestion="Add @functools.lru_cache(maxsize=None) above the def, or store results in a dict keyed by the arguments.",
            ))
        self.generic_visit(node)

    @staticmethod
    def _is_recursive(node):
        return any(
            isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == node.name
            for n in ast.walk(node)
        )

    @staticmethod
    def _has_memoization(node):
        for dec in node.decorator_list:
            dec_name = dec.id if isinstance(dec, ast.Name) else getattr(dec, "attr", None)
            if dec_name in ("lru_cache", "cache"):
                return True
        names = [n.id for n in ast.walk(node) if isinstance(n, ast.Name)]
        return any("memo" in n.lower() or "cache" in n.lower() for n in names)


# ----------------------------------------------------------------------
# Driver
# ----------------------------------------------------------------------
def analyze_file(filepath):
    source = Path(filepath).read_text()
    tree = ast.parse(source, filename=str(filepath))
    visitor = ComplexityVisitor()
    visitor.visit(tree)
    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    return sorted(visitor.issues, key=lambda i: (i.line, order.get(i.severity, 99)))


def print_report(filepath, issues, use_color=True):
    bold = COLORS["BOLD"] if use_color else ""
    reset = COLORS["RESET"] if use_color else ""
    print(f"\n{bold}{filepath}{reset}")
    print("-" * 60)
    if not issues:
        print("  No obvious time/space complexity issues found.")
        return
    for issue in issues:
        color = COLORS.get(issue.severity, "") if use_color else ""
        print(f"  {color}[{issue.severity}]{reset} Line {issue.line} ({issue.category}): {issue.message}")
        print(f"      -> {issue.suggestion}")
    counts = {}
    for issue in issues:
        counts[issue.severity] = counts.get(issue.severity, 0) + 1
    summary = ", ".join(f"{counts[s]} {s}" for s in ("HIGH", "MEDIUM", "LOW") if s in counts)
    print(f"\n  Total: {len(issues)} issue(s) -> {summary}")


def main():
    parser = argparse.ArgumentParser(
        description="Scan Python files for common time/space complexity issues."
    )
    parser.add_argument("files", nargs="+", help="One or more .py files to scan")
    parser.add_argument("--json", action="store_true", help="Output results as JSON")
    parser.add_argument("--no-color", action="store_true", help="Disable colored output")
    args = parser.parse_args()

    all_results = {}
    exit_code = 0

    for filepath in args.files:
        path = Path(filepath)
        if not path.exists():
            print(f"Error: '{filepath}' not found", file=sys.stderr)
            exit_code = 1
            continue
        try:
            issues = analyze_file(path)
        except SyntaxError as e:
            print(f"Error: could not parse '{filepath}': {e}", file=sys.stderr)
            exit_code = 1
            continue

        if any(i.severity == "HIGH" for i in issues):
            exit_code = 2

        if args.json:
            all_results[str(filepath)] = [i.to_dict() for i in issues]
        else:
            print_report(filepath, issues, use_color=not args.no_color)

    if args.json:
        print(json.dumps(all_results, indent=2))

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
