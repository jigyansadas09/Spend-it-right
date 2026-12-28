import subprocess, sys

for script in ["filter_data.py", "make_splits.py", "baseline.py", "model.py", "unseen.py",
               "trend.py", "auditor.py", "planner.py"]:
    print(f"\n=== {script} ===", flush=True)
    subprocess.run([sys.executable, script], check=True)