"""Previsão do tempo, sem usar a internet."""
import calendar
import unittest
from unittest import mock

import apoio  # noqa: F401 - prepara as pastas
import clima

AGORA = calendar.timegm((2026, 1, 10, 2, 30, 0))  # em Teresina ainda são 23:30 do dia 9


def resposta():
    horas = [f"2026-01-{d:02}T{h:02}:00" for d in range(9, 13) for h in range(24)]
    return {"utc_offset_seconds": -3 * 3600,
            "current": {"temperature_2m": 27.6, "apparent_temperature": 30.2, "relative_humidity_2m": 80,
                        "weather_code": 0, "is_day": 0},
            "hourly": {"time": horas, "temperature_2m": [25.0] * 96, "weather_code": [61] * 96, "is_day": [0] * 96},
            "daily": {"time": [f"2026-01-{d:02}" for d in range(9, 13)], "weather_code": [95, 0, 3, 777],
                      "temperature_2m_max": [31, 32, 33, 34], "temperature_2m_min": [22, 23, 24, 25],
                      "precipitation_probability_max": [90, None, 10, 5]}}


class Previsao(unittest.TestCase):
    def test_usa_o_horario_da_cidade(self):
        p = clima._montar(resposta(), AGORA)
        self.assertEqual((p["temperatura"], p["texto"], p["icone"]), (28, "Céu limpo", "lua"))
        self.assertEqual([h["hora"] for h in p["horas"]], ["0h", "1h", "2h", "3h", "4h", "5h"])
        self.assertEqual([d["nome"] for d in p["dias"]], ["Hoje", "Sábado", "Domingo"])

    def test_previsao_velha_demais(self):
        self.assertRaises(IndexError, clima._montar, resposta(), AGORA + 5 * 86400)

    def test_nome_das_cidades(self):
        achadas = {"results": [
            {"name": "Teresina", "admin1": "Piauí", "country_code": "BR", "country": "Brasil", "latitude": -5.089,
             "longitude": -42.801},
            {"name": "Lisboa", "admin1": "Lisboa", "country_code": "PT", "country": "Portugal", "latitude": 38.71,
             "longitude": -9.13}]}
        with mock.patch.object(clima, "_pedir", return_value=achadas):
            cidades = clima.procurar("te")
        self.assertEqual([c["nome"] for c in cidades], ["Teresina, Piauí", "Lisboa, Portugal"])
        for c in cidades:
            clima.validar_cidade(c)


if __name__ == "__main__":
    unittest.main()
