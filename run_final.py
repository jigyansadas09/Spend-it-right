import os, shutil, subprocess, sys

split = sys.argv[1]  # "tune" to rehearse, "test" only after freezing
env = {**os.environ, "SPLIT": split, "PYTHONIOENCODING": "utf-8"}
keep = ["candidates.json", "plan.json"]
for name in keep:
    shutil.copy(name, name + ".bak")
try:
    with open(f"results_{split}.txt", "w", encoding="utf-8") as out:
        for script in ["llm_baseline.py", "final_intel.py", "unseen.py", "audit_test.py"]:
            out.write(f"\n=== {script} ===\n")
            run = subprocess.Popen([sys.executable, "-u", script], env=env, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, encoding="utf-8")
            for line in run.stdout:
                print(line, end="")
                out.write(line)
            if run.wait():
                raise SystemExit(f"{script} failed")
finally:
    for name in keep:
        shutil.move(name + ".bak", name)