"""Música em qualquer player e no Spotify, pelo controle de mídia do Windows 10 e 11."""
import asyncio
import time
from datetime import datetime, timezone

from comum_windows import no_fio
from config import Erro

midia = no_fio("deck-midia")
TOCANDO = 4  # GlobalSystemMediaTransportControlsSessionPlaybackStatus.PLAYING


async def _sessoes():
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Gerente
    return list((await Gerente.request_async()).get_sessions())


def _estado(s, acao="tocar"):
    """Se está tocando, em ordem aleatória ou como repete, conforme a ação. None em próxima e anterior.
    Também é None por um instante, de vez em quando: o Windows fica sem informação do player."""
    info = s.get_playback_info()
    if info is None:
        return None
    return {"tocar": int(info.playback_status) == TOCANDO, "aleatorio": info.is_shuffle_active,
            "repetir": info.auto_repeat_mode}.get(acao)


def _eh_spotify(s):
    return "spotify" in s.source_app_user_model_id.lower()


async def _spotify():
    s = next((s for s in await _sessoes() if _eh_spotify(s)), None)
    if not s:
        raise Erro("O Spotify não está aberto")
    return s


@midia
def players():
    """{identificação: está tocando}."""
    async def ler():
        return {s.source_app_user_model_id: bool(_estado(s)) for s in await _sessoes()}
    return asyncio.run(ler())


async def _acionar(s, acao):
    antes = _estado(s, acao)
    if acao == "tocar":
        certo = await s.try_toggle_play_pause_async()
    elif acao == "proxima":
        certo = await s.try_skip_next_async()
    elif acao == "anterior":
        certo = await s.try_skip_previous_async()
    elif acao == "aleatorio":
        certo = await s.try_change_shuffle_active_async(not antes)
    else:  # repetir: nada → lista → música → nada
        from winrt.windows.media import MediaPlaybackAutoRepeatMode as Modo
        ordem = {Modo.NONE: Modo.LIST, Modo.LIST: Modo.TRACK, Modo.TRACK: Modo.NONE}
        certo = await s.try_change_auto_repeat_mode_async(ordem.get(antes, Modo.LIST))
    if not certo:
        raise Erro("O player não aceitou este comando agora")
    # Entre tocar e pausar, o Windows escolhe pelo último estado que o player mostrou, e ele demora a mostrar
    # o novo. Sem esperar, um segundo toque logo em seguida repetiria o primeiro e se perderia.
    limite = time.monotonic() + 1
    while antes is not None and _estado(s, acao) in (antes, None) and time.monotonic() < limite:
        await asyncio.sleep(0.01)


@midia
def acionar(player, acao):
    async def fazer():
        s = next((s for s in await _sessoes() if s.source_app_user_model_id == player), None)
        if not s:
            raise Erro("O player foi fechado")
        await _acionar(s, acao)
    asyncio.run(fazer())


@midia
def acionar_spotify(acao):
    async def fazer():
        await _acionar(await _spotify(), acao)
    asyncio.run(fazer())


@midia
def ler_spotify():
    """O que está tocando no Spotify, ou None se ele não tem nada carregado."""
    async def ler():
        try:
            s = await _spotify()
        except Erro:
            return None
        info, tempo = s.get_playback_info(), s.get_timeline_properties()
        if info is None or tempo is None:
            raise Erro("O player não respondeu")  # o celular continua mostrando a leitura anterior
        dados = await s.try_get_media_properties_async()
        toca, duracao = int(info.playback_status) == TOCANDO, tempo.end_time.total_seconds()
        # O Windows só anota a posição de vez em quando; soma o que passou desde então.
        posicao = tempo.position.total_seconds()
        if toca and posicao:
            passou = (datetime.now(timezone.utc) - tempo.last_updated_time).total_seconds()
            posicao += passou if 0 < passou < 86400 else 0  # sem anotação, a data vem de 1601
        repete = info.auto_repeat_mode
        titulo, artista = (dados.title, dados.artist) if dados else ("", "")
        return {"aberto": True, "titulo": titulo, "artista": artista,
                # A capa vem do PC; este texto só muda quando a música muda.
                "capa": f"{artista} - {titulo}" if dados and dados.thumbnail else "",
                "posicao": min(posicao, duracao) if duracao else posicao, "duracao": duracao,
                "sp_tocar": toca, "sp_aleatorio": bool(info.is_shuffle_active),
                # No Windows: 0 nada, 1 música, 2 lista. No celular: 1 lista, 2 música.
                "sp_repetir": {1: 2, 2: 1}.get(int(repete), 0) if repete is not None else 0}
    return asyncio.run(ler())


@midia
def ler_capa():
    async def ler():
        from winrt.windows.storage.streams import Buffer, InputStreamOptions
        dados = await (await _spotify()).try_get_media_properties_async()
        if not dados or not dados.thumbnail:
            raise Erro("Sem capa")
        entrada = await dados.thumbnail.open_read_async()
        tamanho = entrada.size
        if not 0 < tamanho <= 3_000_000:
            raise Erro("Sem capa")
        lido = await entrada.read_async(Buffer(tamanho), tamanho, InputStreamOptions.NONE)
        return bytes(memoryview(lido))
    dados = asyncio.run(ler())
    for inicio, tipo in ((b"\xff\xd8", "image/jpeg"), (b"\x89PNG", "image/png"), (b"RIFF", "image/webp")):
        if dados.startswith(inicio):
            return dados, tipo
    raise Erro("Sem capa")
