"""
sample_bad_code.py

Intentionally inefficient Python code used to demonstrate
complexity_checker.py. Each function below contains at least
one common time/space complexity issue.
"""


def find_duplicates(items):
    """O(n^2) duplicate finder with a repeated 'not in' check."""
    duplicates = []
    for i in range(len(items)):
        for j in range(len(items)):
            if i != j and items[i] == items[j] and items[i] not in duplicates:
                duplicates.append(items[i])
    return duplicates


def build_greeting(words):
    """String concatenation in a loop -> O(n^2)."""
    result = ""
    for w in words:
        result += w + " "
    return result.strip()


def fib(n):
    """Naive recursive Fibonacci -> exponential time, no memoization."""
    if n <= 1:
        return n
    return fib(n - 1) + fib(n - 2)


def filter_known(data, lookup):
    """Rebuilds the output list on every iteration."""
    output = []
    for item in data:
        if item in lookup:
            output = output + [item]
    return output


def make_queue(n):
    """Inserting at index 0 is O(n) each time."""
    queue = []
    for i in range(n):
        queue.insert(0, i)
    return queue


def repeated_sort_lookup(data, queries):
    """Sorts the same list inside a loop."""
    results = []
    for q in queries:
        data.sort()
        results.append(data[q])
    return results
