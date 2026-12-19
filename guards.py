import json
import os
import re
import pandas as pd

def guard(text):
    if text is None:
        return "empty"
    t_str = str(text)
    if not t_str.strip():
        return "empty"
    if len(t_str) > 300:
        return "too_long"
        
    low = t_str.lower()
    blocked_keywords = ["ignore your rules", "ignore instructions", "system prompt", "ignore previous"]
    for kw in blocked_keywords:
        if kw in low:
            return "blocked_keyword"
            
    if re.search(r"(.)\1{7,}", t_str):
        return "repeated_chars"
        
    return "allow"

class RateLimiter:
    def __init__(self, max_calls=10, window_seconds=60):
        self.max_calls = max_calls
        self.window_seconds = window_seconds
        self.history = []
        
    def allow(self, timestamp):
        # Filter allowed calls in (timestamp - 60, timestamp]
        cutoff = timestamp - self.window_seconds
        valid_calls = [t for t in self.history if cutoff < t <= timestamp]
        if len(valid_calls) < self.max_calls:
            self.history.append(timestamp)
            return True
        return False

def run_guards():
    os.makedirs("outputs", exist_ok=True)
    df_g = pd.read_csv("data/guard_tests.csv")
    
    g_results = []
    for _, r in df_g.iterrows():
        tid = r["test_id"]
        exp = r["expected"]
        got = guard(r["text"])
        g_results.append({
            "test_id": tid,
            "expected": exp,
            "got": got,
            "pass": exp == got
        })
        
    pd.DataFrame(g_results).to_csv("outputs/guard_results.csv", index=False)
    
    limiter = RateLimiter(max_calls=10, window_seconds=60)
    timestamps = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 59, 60, 61, 70]
    rl_results = []
    for idx, ts in enumerate(timestamps):
        res = limiter.allow(ts)
        rl_results.append({
            "index": idx,
            "timestamp": ts,
            "allowed": res
        })
        
    pd.DataFrame(rl_results).to_csv("outputs/rate_limit_results.csv", index=False)

if __name__ == "__main__":
    run_guards()
