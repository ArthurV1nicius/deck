"""Previsão do tempo do Open-Meteo (gratuito, sem cadastro). Só consulta quando um celular mostra o painel."""
import json
import threading
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from config import Erro

PREVISAO = "https://api.open-meteo.com/v1/forecast"
CIDADES = "https://geocoding-api.open-meteo.com/v1/search"
VALIDADE, NOVA_TENTATIVA = 15 * 60, 60
SEMANA = ("Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo")
# Código do tempo: (texto, ícone de dia, ícone de noite)
TEMPO = {0: ("Céu limpo", "sol", "lua"), 1: ("Quase limpo", "sol", "lua"),
         2: ("Parcialmente nublado", "parcial", "parcialnoite"), 3: ("Nublado",) + ("nublado",) * 2}
for codigos, texto, icone in (((45, 48), "Neblina", "neblina"), ((51, 53, 55), "Garoa", "garoa"),
                              ((56, 57, 66, 67), "Chuva congelante", "chuva"), ((61,), "Chuva fraca", "garoa"),
                              ((63,), "Chuva", "chuva"), ((65,), "Chuva forte", "chuva"),
                              ((71, 73, 75, 77, 85, 86), "Neve", "neve"), ((80, 81), "Pancadas de chuva", "chuva"),
                              ((82,), "Pancadas fortes", "chuva"), ((95, 96, 99), "Trovoadas", "trovoada")):
    TEMPO.update({c: (texto, icone, icone) for c in codigos})
trava = threading.Lock()
_guardado = {}  # {(lat, lon): {"lido", "tentado", "buscando", "dados"}}


def _pedir(endereco, **campos):
    pedido = urllib.request.Request(f"{endereco}?{urlencode(campos)}", headers={"User-Agent": "Deck"})
    try:
        with urllib.request.urlopen(pedido, timeout=8) as r:
            return json.loads(r.read(500_000))
    except (OSError, ValueError) as e:
        raise Erro("Sem resposta do serviço de clima. Confira a internet") from e


def procurar(nome):
    """Cidades com esse nome, para escolher no programa."""
    nome = nome.strip()[:80]
    if len(nome) < 2:
        return []
    achadas = _pedir(CIDADES, name=nome, count=8, language="pt", format="json").get("results") or []
    return [{"nome": ", ".join(dict.fromkeys(x for x in (
                 c["name"], c.get("admin1"), None if c.get("country_code") == "BR" else c.get("country")) if x))[:120],
             "lat": round(c["latitude"], 2), "lon": round(c["longitude"], 2)} for c in achadas]


def _buscar(chave, g):
    try:
        dados = _pedir(PREVISAO, latitude=chave[0], longitude=chave[1], timezone="auto", forecast_days=4,
                       current="temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,is_day",
                       hourly="temperature_2m,weather_code,is_day",
                       daily="weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max")
        _montar(dados, time.time())  # resposta incompleta não substitui a anterior
        g.update(dados=dados, lido=time.time())
    except (Erro, KeyError, TypeError, IndexError, ValueError):
        pass  # continua mostrando a previsão anterior
    finally:
        g["buscando"] = False


def ler(cidade):
    """Previsão guardada. Se estiver velha, busca outra sem fazer o celular esperar."""
    chave = (cidade["lat"], cidade["lon"])
    with trava:
        g = _guardado.setdefault(chave, {"lido": 0, "tentado": 0, "buscando": False, "dados": None})
        agora = time.time()
        if (not g["buscando"] and not 0 <= agora - g["lido"] < VALIDADE
                and not 0 <= agora - g["tentado"] < NOVA_TENTATIVA):
            g.update(buscando=True, tentado=agora)
            threading.Thread(target=_buscar, args=(chave, g), daemon=True).start()
        dados, lido, buscando = g["dados"], g["lido"], g["buscando"]
    if dados:
        try:
            pronto = _montar(dados, agora)
            if agora - lido > 2 * VALIDADE:
                pronto["de"] = time.strftime("%H:%M", time.localtime(lido))
                if agora - lido > 86400:
                    pronto["de"] = time.strftime("%d/%m, ", time.localtime(lido)) + pronto["de"]
            return pronto
        except IndexError:
            pass  # tão velha que não sobrou nenhuma hora futura
    return {"buscando": True} if buscando else {"erro": "Sem resposta do serviço de clima. Confira a internet"}


def _tempo(codigo, dia=1):
    texto, de_dia, de_noite = TEMPO.get(codigo, ("Tempo indefinido", "nublado", "nublado"))
    return texto, de_dia if dia else de_noite


def _montar(d, agora):
    """Escolhe, na resposta, o que vale a partir de agora no horário da cidade."""
    local = datetime.fromtimestamp(agora, timezone(timedelta(seconds=d["utc_offset_seconds"])))
    atual, horas, dias = d["current"], d["hourly"], d["daily"]
    texto, icone = _tempo(atual["weather_code"], atual["is_day"])
    h = next((i for i, t in enumerate(horas["time"]) if t > local.strftime("%Y-%m-%dT%H:%M")), None)
    j = next((i for i, t in enumerate(dias["time"]) if t >= local.strftime("%Y-%m-%d")), None)
    if h is None or j is None:
        raise IndexError
    return {
        "temperatura": round(atual["temperature_2m"]), "sensacao": round(atual["apparent_temperature"]),
        "umidade": round(atual["relative_humidity_2m"]), "texto": texto, "icone": icone,
        "horas": [{"hora": f"{int(horas['time'][i][11:13])}h", "temperatura": round(horas["temperature_2m"][i]),
                   "icone": _tempo(horas["weather_code"][i], horas["is_day"][i])[1]}
                  for i in range(h, min(h + 6, len(horas["time"]))) if horas["temperature_2m"][i] is not None],
        "dias": [{"nome": "Hoje" if dias["time"][i] == local.strftime("%Y-%m-%d")
                  else SEMANA[datetime.strptime(dias["time"][i], "%Y-%m-%d").weekday()],
                  "icone": _tempo(dias["weather_code"][i])[1], "chuva": dias["precipitation_probability_max"][i],
                  "min": round(dias["temperature_2m_min"][i]), "max": round(dias["temperature_2m_max"][i])}
                 for i in range(j, min(j + 3, len(dias["time"])))
                 if dias["temperature_2m_max"][i] is not None]}


def validar_cidade(c):
    numero = lambda v, limite: type(v) in (int, float) and -limite <= v <= limite
    if (not isinstance(c, dict) or set(c) != {"nome", "lat", "lon"} or not isinstance(c["nome"], str)
            or not 0 < len(c["nome"]) <= 120 or not numero(c["lat"], 90) or not numero(c["lon"], 180)):
        raise Erro("cidade inválida")
