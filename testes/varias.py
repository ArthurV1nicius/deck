import os, subprocess, sys
ruim = 0
for n in range(5):
    r = subprocess.run([sys.executable, "-m", "unittest", "-v", "test_celular"], capture_output=True, text=True, encoding="utf-8", errors="replace", cwd="testes", env={**os.environ, "PYTHONUTF8": "1"})
    print("RESULTADO test_celular", "ok" if not r.returncode else "FALHOU", flush=True)
    if r.returncode: ruim += 1; print(r.stdout[-6000:], r.stderr[-6000:], flush=True)
sys.exit(bool(ruim))
