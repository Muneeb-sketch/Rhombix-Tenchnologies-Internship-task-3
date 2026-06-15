# Complexity Checker

A command-line static analysis tool that scans Python source files for
common patterns that lead to poor **time** or **space** complexity, and
reports them with line numbers, severity, and concrete suggestions for
fixing them.

It works by parsing your code into an Abstract Syntax Tree (AST) with
Python's built-in `ast` module — no third-party dependencies required.

## Requirements

- Python 3.8+ (standard library only)

## Usage

```bash
# Scan one file
python3 complexity_checker.py myscript.py

# Scan multiple files
python3 complexity_checker.py file1.py file2.py

# Output machine-readable JSON (useful for CI pipelines)
python3 complexity_checker.py myscript.py --json

# Disable colored terminal output
python3 complexity_checker.py myscript.py --no-color
```

### Exit codes

| Code | Meaning                                  |
|------|------------------------------------------|
| 0    | No issues, or only LOW/MEDIUM issues      |
| 1    | A file was missing or failed to parse     |
| 2    | At least one HIGH severity issue found    |

This makes it easy to wire into a CI step that fails the build only on
serious issues.

## What it checks for

| Check | Severity | Why it matters |
|---|---|---|
| Nested `for`/`while` loops | MEDIUM (2 levels) / HIGH (3+) | Each level of nesting typically multiplies runtime, e.g. O(n²), O(n³) |
| `result += x` inside a loop | MEDIUM | Repeated string/list concatenation can degrade to O(n²) |
| `result = result + [...]` inside a loop | MEDIUM | Rebuilds the entire list every iteration |
| `x in some_list` / `x not in some_list` inside a loop | LOW | List/tuple membership tests are O(n); a `set` gives O(1) |
| `.sort()` / `sorted()` inside a loop | MEDIUM | Sorting is O(n log n) — expensive to repeat |
| `.insert(0, x)` inside a loop | MEDIUM | Inserting at the front of a list is O(n); use `collections.deque` |
| New list/dict/set literal created inside a loop | LOW | Wastes memory and allocation time if it doesn't depend on the loop variable |
| Recursive function with no memoization | HIGH | Can cause exponential blow-up (classic example: naive Fibonacci) |

## Example

`sample_bad_code.py` is included as a demo file containing one example of
each issue above. Run:

```bash
python3 complexity_checker.py sample_bad_code.py
```

You should see 9 issues reported (1 HIGH, 5 MEDIUM, 3 LOW).

`good_code.py` is a small clean example that produces no warnings, to show
what a passing scan looks like.

## How it works (for your write-up / demo)

1. **Parse**: `ast.parse()` turns the source file into a tree of nodes
   (`For`, `While`, `FunctionDef`, `Call`, `Compare`, etc.).
2. **Walk**: A custom `ast.NodeVisitor` subclass (`ComplexityVisitor`)
   walks the tree, tracking how deep we are inside nested loops.
3. **Pattern-match**: Inside each loop body, it looks for specific node
   shapes that correspond to known inefficient patterns (listed above).
4. **Report**: Each match becomes an `Issue` with a line number, severity,
   category (Time/Space), description, and suggested fix. Issues are
   sorted by line number and printed (or emitted as JSON).

A small `_flagged` set prevents the same line from being reported multiple
times when it sits inside multiple levels of nested loops.

## Extending it

To add a new check:

1. Decide whether it applies generally (add to `_scan_loop_body`) or only
   inside function definitions (add to `visit_FunctionDef`).
2. Match the relevant AST node type (use `ast.dump(tree)` on a test
   snippet to see what the tree looks like).
3. Append an `Issue(...)` with an appropriate severity, category, message,
   and suggestion.

## Limitations

This is a **heuristic** static analyzer, not a full complexity prover:

- It can produce false positives (e.g., a `+=` on integers, not strings/lists,
  is flagged the same way).
- It can't know the actual size or type of variables at runtime.
- It won't catch complexity issues hidden behind function calls to other
  modules/libraries.

These are good discussion points if you need to explain design tradeoffs
during your internship review — the goal is to quickly surface *likely*
hotspots for a human to review, not to be a perfect oracle.
