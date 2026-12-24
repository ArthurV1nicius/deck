"""Uso do processador, da memória, da placa de vídeo, do disco e da rede, com o último minuto de cada."""
import os
import re
import shutil
import time
from pathlib import Path

from comum import consultar
from sistema_comum import antes as _antes
from sistema_comum import disco, ler, ler_nvidia, preparar, trava  # noqa: F401

SYS, PROC = Path("/sys"), Path("/proc")
SENSORES_CPU = ("k10temp", "coretemp", "zenpower", "cpu_thermal")
_placas = {}  # {placa: (hora, validade, dados)}
_nomes = {}  # nome comercial de cada peça
_placa_atual = None


def _ler(arq):
    try:
        return Path(arq).read_text().strip()
    except (OSError, UnicodeDecodeError):
        return ""


def _numero(arq):
    texto = _ler(arq)
    return int(texto) if texto.lstrip("-").isdigit() else None


# --- processador ---
def _tempos_cpu():
    n = [int(x) for x in _ler(PROC / "stat").splitlines()[0].split()[1:9]]
    return sum(n), n[3] + n[4]  # total e parado (ocioso + esperando disco)


def _uso_cpu():
    antes, agora = _antes.get("cpu"), _tempos_cpu()
    if not antes:  # a primeira leitura precisa de dois momentos
        antes = agora
        time.sleep(0.2)
        agora = _tempos_cpu()
    _antes["cpu"] = agora
    total = agora[0] - antes[0]
    return max(0, min(100, round(100 * (1 - (agora[1] - antes[1]) / total)))) if total > 0 else 0


def _nome_cpu():
    if "cpu" not in _nomes:
        m = re.search(r"^model name\s*:\s*(.+)$", _ler(PROC / "cpuinfo"), re.M)
        nome = re.sub(r"\((R|TM|tm|r)\)", "", m[1]) if m else ""
        nome = re.sub(r" (with|w/) .*| @.*| CPU\b.*| \S+-Core Processor.*|^\d+th Gen ", "", nome)
        _nomes["cpu"] = " ".join(re.sub(r"\b(AMD|Intel|Core)\b", "", nome).split())[:40]
    return _nomes["cpu"]


def _temperatura():
    """Temperatura do processador em °C: o sensor do pacote inteiro, se houver."""
    for nome in SENSORES_CPU:
        for pasta in (SYS / "class/hwmon").glob("hwmon*"):
            if _ler(pasta / "name") != nome:
                continue
            valores = {_ler(str(a).replace("_input", "_label")): v
                       for a in sorted(pasta.glob("temp*_input")) if (v := _numero(a)) is not None}
            for rotulo in ("Package id 0", "Tdie", "Tctl"):
                if rotulo in valores:
                    return round(valores[rotulo] / 1000)
            if valores:
                return round(max(valores.values()) / 1000)
    for zona in (SYS / "class/thermal").glob("thermal_zone*"):
        if _ler(zona / "type") in ("x86_pkg_temp", "cpu-thermal", "acpitz"):
            if v := _numero(zona / "temp"):
                return round(v / 1000)
    return None


def _medidores_energia():
    """Contadores de energia do processador inteiro. Apesar do nome, valem também para AMD."""
    return [p for p in (SYS / "class/powercap").glob("intel-rapl:*")
            if p.name.count(":") == 1 and _ler(p / "name").startswith("package")]


def situacao_watts():
    """"ok", "bloqueado" (falta rodar liberar-watts.sh) ou "" se o processador não informa."""
    medidores = _medidores_energia()
    if not medidores:
        return ""
    return "ok" if any(_numero(p / "energy_uj") is not None for p in medidores) else "bloqueado"


def _watts_cpu():
    agora, total = time.monotonic(), 0
    antes, leituras = _antes.get("energia"), {}
    for p in _medidores_energia():
        if (v := _numero(p / "energy_uj")) is not None:
            leituras[p.name] = v
            if antes and p.name in antes[1]:
                gasto = v - antes[1][p.name]
                if gasto < 0:  # o contador deu a volta
                    gasto += _numero(p / "max_energy_range_uj") or 0
                total += max(0, gasto)
    _antes["energia"] = (agora, leituras)
    if not leituras or not antes or not antes[1] or agora <= antes[0]:
        return None
    return round(total / 1e6 / (agora - antes[0]))


# --- placa de vídeo ---
def _nome_placa(disp):
    chave = disp.resolve().name  # endereço da placa, como 0000:03:00.0
    if chave not in _nomes:
        partes = re.findall(r'"([^"]*)"', consultar("lspci", "-mm", "-s", chave) or "")
        nome = partes[2] if len(partes) > 2 else ""
        if m := re.search(r"\[([^\]]+)\]\s*$", nome):  # "Navi 23 [Radeon RX 6600]"
            nome = m[1]
        _nomes[chave] = nome.split(" / ")[0][:40]
    return _nomes[chave]


def _ler_amd(disp):
    uso = _numero(disp / "gpu_busy_percent")
    if uso is None:
        return None
    primeiro = lambda *nomes: next((v for n in nomes for a in disp.glob(f"hwmon/hwmon*/{n}")
                                    if (v := _numero(a)) is not None), None)
    temp, watts = primeiro("temp1_input"), primeiro("power1_average", "power1_input")
    usada, total = _numero(disp / "mem_info_vram_used"), _numero(disp / "mem_info_vram_total")
    return {"uso": uso, "temperatura": temp and round(temp / 1000),
            "watts": None if watts is None else round(watts / 1e6),
            "vram": [round(usada / 2**30, 1), round(total / 2**30, 1)] if usada is not None and total else None,
            "nome": _nome_placa(disp)}


def _video():
    global _placa_atual
    achadas = {}
    for pasta in sorted((SYS / "class/drm").glob("card[0-9]")):
        disp = pasta / "device"
        nvidia = _ler(disp / "vendor") == "0x10de" and shutil.which("nvidia-smi")
        if not nvidia and not (disp / "gpu_busy_percent").exists():
            continue
        # Em notebooks a placa dedicada dorme para poupar bateria. Ler os dados
        # dela a acordaria, então só o estado de repouso é mostrado.
        if _ler(disp / "power/runtime_status") == "suspended":
            antiga = _placas.pop(pasta.name, (0, 0, None))[2] or {}
            _nomes.setdefault(pasta.name, antiga.get("nome", ""))
            achadas[pasta.name] = {"uso": 0, "temperatura": None, "watts": None, "vram": None,
                                   "nome": _nomes[pasta.name], "repouso": True}
            continue
        hora, validade, dados = _placas.get(pasta.name, (0, 0, None))
        if not dados or time.monotonic() - hora > validade:
            dados = ler_nvidia() if nvidia else _ler_amd(disp)
            if not dados:
                continue
            _nomes[pasta.name] = dados["nome"]
            # Parada e com permissão para dormir: ler toda hora não a deixaria pegar no sono.
            pode_dormir = (_ler(disp / "power/control") == "auto" and _ler(disp / "boot_vga") != "1"
                           and not dados["uso"])
            validade = 15 if pode_dormir else 1.8 if nvidia else 0
            _placas[pasta.name] = (time.monotonic(), validade, dados)
        achadas[pasta.name] = {**dados, "repouso": False}
    if not achadas:
        return None
    # Com duas placas, mostra a que trabalha mais, sem ficar pulando entre as duas.
    nota = lambda n: (not achadas[n]["repouso"], achadas[n]["uso"])
    melhor, atual = max(achadas, key=nota), _placa_atual
    if (atual not in achadas or achadas[atual]["repouso"]
            or achadas[melhor]["uso"] > achadas[atual]["uso"] + 10):
        _placa_atual = melhor
    return achadas[_placa_atual]


def tem_video():
    with trava:
        return bool(_video())


# --- memória, disco e rede ---
def _memoria():
    m = {l.split(":")[0]: int(l.split()[1]) for l in _ler(PROC / "meminfo").splitlines() if ":" in l}
    total = m["MemTotal"]
    usada = total - m.get("MemAvailable", m["MemFree"])
    return {"uso": round(100 * usada / total), "usada": round(usada / 2**20, 1),
            "total": round(total / 2**20, 1)}


def _rede():
    """Velocidade em bytes por segundo, somando só as placas de rede de verdade (sem VPN e afins)."""
    redes = SYS / "class/net"
    contadores = {}
    for linha in _ler(PROC / "net/dev").splitlines()[2:]:
        nome, _, valores = linha.partition(":")
        if (redes / nome.strip() / "device").exists():
            n = valores.split()
            contadores[nome.strip()] = (int(n[0]), int(n[8]))
    agora, antes = time.monotonic(), _antes.get("rede")
    _antes["rede"] = (agora, contadores)
    velocidade = [None, None]  # a primeira leitura não tem com o que comparar
    if antes and agora > antes[0]:
        velocidade = [0, 0]
        for nome, valores in contadores.items():
            for i, v in enumerate(valores):
                velocidade[i] += max(0, v - antes[1].get(nome, valores)[i])
        velocidade = [round(v / (agora - antes[0])) for v in velocidade]
    rotas = [l.split() for l in _ler(PROC / "net/route").splitlines()[1:]]
    padrao = [r[0] for r in sorted(rotas, key=lambda r: int(r[6])) if r[1] == "00000000"]
    ligadas = [n for n in contadores if _ler(redes / n / "operstate") == "up"]
    em_uso = next((n for n in padrao if n in ligadas), ligadas[0] if ligadas else None)
    tipo = ("Sem rede" if not em_uso else
            "Wi-Fi" if (redes / em_uso / "wireless").exists() else "Cabo")
    return {"baixa": velocidade[0], "sobe": velocidade[1], "tipo": tipo}


def _ligado():
    """Há quantos segundos o PC está ligado."""
    texto = _ler(PROC / "uptime").split()
    return round(float(texto[0])) if texto else None


def _medir():
    return {"cpu": {"uso": _uso_cpu(), "nucleos": os.cpu_count(), "nome": _nome_cpu(), "watts": _watts_cpu()},
            "memoria": _memoria(), "temperatura": _temperatura(), "video": _video(),
            "disco": disco(), "rede": _rede(), "ligado": _ligado()}


preparar(_medir)
