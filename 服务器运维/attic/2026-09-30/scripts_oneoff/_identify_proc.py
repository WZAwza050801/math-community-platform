import os, re
pid = "3985479"
print("=== process identity ===")
print(open(f"/proc/{pid}/cmdline").read().replace("\0", " "))
env = open(f"/proc/{pid}/environ").read().split("\0")
for e in env:
    if re.match(r"^(GLM_BASE_URL|GLM_MODEL|GLM_KEYS|CANDIDATES_JSON_PATH|ENGINE|MAX_CHARS)", e):
        print(re.sub(r"(KEYS?=?.{10}).*", r"\1***", e)[:80])
ppid = [e for e in open(f"/proc/{pid}/status") if e.startswith("PPID")][0].strip()
print(ppid)
print("=== cards db location ===")
src = open("/home/user/Wholeworks/wanganan/math_openproblem/pilot/run_pilot.py", encoding="utf-8").read()
for m in re.finditer(r'DB_PATH\s*=.*', src):
    print(m.group(0)[:120])
