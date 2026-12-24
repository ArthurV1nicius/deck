"""Como instalar, em cada distribuição, os programas que o Deck usa."""
import functools
import platform

INSTALAR = {"arch": "sudo pacman -S", "debian": "sudo apt install", "fedora": "sudo dnf install",
            "suse": "sudo zypper install"}
# Pacote de cada programa. "" vale para as que não aparecem; None quer dizer que a distribuição não tem um que sirva.
PACOTES = {
    "adb": {"": "android-tools", "debian": "adb"},
    "wpctl": {"": "wireplumber"},
    "pactl": {"": "pulseaudio-utils", "arch": "libpulse"},
    "playerctl": {"": "playerctl"},
    "ydotool": {"": "ydotool", "suse": None},
    "qrencode": {"": "qrencode"},
}


@functools.lru_cache
def distribuicao():
    """A família da distribuição: uma das chaves de INSTALAR, ou "" se não for nenhuma delas."""
    try:
        dados = platform.freedesktop_os_release()
    except OSError:
        return ""
    # ID_LIKE diz de quem ela deriva, da mais próxima para a mais distante: "ubuntu debian" no Linux Mint.
    nomes = [dados.get("ID", ""), *dados.get("ID_LIKE", "").split()]
    return next((n for n in nomes if n in INSTALAR), "")


def como_instalar(programa):
    """(aviso, comando) para um programa que falta. O comando é None quando não dá para saber qual é."""
    familia, nomes = distribuicao(), PACOTES.get(programa, {})
    pacote = nomes.get(familia, nomes.get("", programa))
    if pacote is None:
        return f"Falta o {programa}, que esta distribuição não oferece", None
    if not familia or programa not in PACOTES:
        return f"Falta instalar o {programa}", None
    return f"Falta instalar o {pacote}", f"{INSTALAR[familia]} {pacote}"
