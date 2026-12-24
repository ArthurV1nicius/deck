# Deck

Transforma um celular em stream deck: uma tela de botões que controla o PC pelo cabo USB ou pelo Wi-Fi.
O celular só precisa de um navegador; não há aplicativo para instalar nele.

- **Botões** para abrir programas, sites, arquivos e comandos, enviar atalhos de teclado e controlar janelas, som,
  mídia, Spotify e OBS.
- **Várias ações** em um botão só, em ordem e com esperas.
- **Painéis** com player do Spotify, situação da live, volume por programa, saída de som, uso do PC, relógio e clima.
- **Troca de tela sozinha** conforme o programa em uso no PC (no KDE, no Hyprland e no Windows).
- **Editor** no PC para montar as telas arrastando as peças.

## Instalar no Linux

Precisa do Python 3.10 ou mais novo. No Arch e derivados:

```bash
sudo pacman -S --needed pyside6 qt6-svg openssl
```

Depois, na pasta do Deck e sem `sudo`:

```bash
sh instalar.sh
```

Isso liga o Deck junto com a sessão gráfica e o põe no menu de aplicativos. Para usar só o cabo, sem abrir nada na
rede, rode `sh instalar.sh --usb`. O serviço guarda o caminho desta pasta: se mudá-la de lugar, instale de novo.

Cada recurso usa um programa do sistema. Instale só os que quiser; a aba **Conexão** mostra o que falta.

| Para usar | Pacote no Arch |
| --- | --- |
| Cabo USB | `android-tools` |
| Volume e microfone | `wireplumber` |
| Volume por programa e saídas de som | `libpulse` |
| Música e Spotify | `playerctl` |
| Atalhos de teclado | `ydotool`, com o serviço ligado |
| Código QR do Wi-Fi | `qrencode` |
| Https no Wi-Fi | `openssl` |

As mensagens do Deck citam o `pacman`. Em outras distribuições, use o gerenciador de pacotes dela; alguns nomes mudam.

## Windows

O código foi escrito para o Windows 10 e 11 e para vir em um instalador, que **não está nesta pasta**. Ele traz o
Python e os pacotes que o Deck usa: `PySide6`, `comtypes`, `pycaw`, `psutil`, `segno`, `cryptography` e os módulos de
mídia do `winrt`.

## Conectar o celular

**Pelo cabo (Android):** ative a Depuração USB no celular, ligue o cabo e toque em Permitir. A página abre sozinha. É a
conexão mais estável, e a tela fica acesa.

**Pelo Wi-Fi:** abra o Deck no PC, vá à aba **Conexão** e leia o código QR com a câmera. Os dois precisam estar na mesma
rede. O navegador avisa que a conexão não é particular porque o certificado foi criado pelo seu PC; o botão
**Tirar o aviso…** mostra como instalar o certificado no Android.

Para usar os botões do OBS, ative o servidor WebSocket nas configurações dele. O Deck lê a porta e a senha sozinho.

## Usar

```text
deck.py              servidor para o celular, pelo cabo e pelo Wi-Fi
deck.py --usb        servidor só pelo cabo
deck.py --programa   abre a janela de configuração
deck.py --bandeja    só o ícone ao lado do relógio
deck.py --encerrar   fecha a janela, o ícone e o servidor
```

As mudanças feitas na janela só chegam ao celular depois de **Salvar**.

## Onde ficam os seus dados

Em `~/.config/deck` no Linux e em `%APPDATA%\deck` no Windows.

| Arquivo | O que é |
| --- | --- |
| `botoes.json` | Telas e botões, um botão por linha. Pode ser editado à mão |
| `botoes.anterior.json` | Como estava antes do último salvamento |
| `icones/` | Imagens escolhidas para os botões |
| `.token` | Chave do celular, que vai no link e no código QR |
| `.chave-programa` | Chave da janela de configuração |
| `certificado/` | Certificado do https, criado neste PC |

## Segurança

- Quem tem o link ou o código QR pode acionar os seus botões. **Não compartilhe nenhum dos dois.** Para trocar a chave,
  apague `.token`, reinicie o Deck e leia o código de novo.
- O celular aciona botões que já existem, mas não cria nem edita, e não recebe os comandos deles.
- Só a janela de configuração edita. Ela usa outra porta, que só atende o próprio PC, e outra chave.
- Pelo Wi-Fi a conexão é em https. Sem `openssl` (ou o pacote `cryptography`) ela cai para http, sem criptografia.
- O Deck só usa a internet para a previsão do tempo (Open-Meteo), a capa do Spotify e, no Windows, para baixar o `adb`
  quando você pede.

## Problemas comuns

| O que acontece | O que fazer |
| --- | --- |
| O Deck não liga no Linux | `journalctl --user -u deck -n 30 --no-pager -o cat` |
| O Deck não liga no Windows | Veja `%APPDATA%\deck\deck.log` |
| O celular não abre a página pelo Wi-Fi | Confira se estão na mesma rede e libere a porta 8765 no firewall |
| Os atalhos de teclado não funcionam | Na aba Conexão, clique em Ligar serviço |
| Faltam os watts do processador no Linux | `sh codigo/linux/liberar-watts.sh` (`--desfazer` volta ao normal) |
| `Sem perfil "…" no Brave` | Escolha outro perfil na aba Conexão e salve |

As portas são 8765 (celular) e 8766 (janela). Para mudar, defina `DECK_PORTA` e `DECK_PORTA_PROGRAMA`.

## Desinstalar

```bash
sh desinstalar.sh
```

Ele pergunta antes de apagar os seus botões. Com `--tudo`, apaga sem perguntar.

## Para mexer no código

```text
deck.py               só abre o programa
codigo/               o que vale para os dois sistemas
  servidor.py         servidor do celular e ponto de partida
  programa.py         servidor da janela e conferência do que é salvo
  config.py           botões e chaves na pasta do usuário
  grade.py            posição e tamanho das peças (10 colunas por 6 linhas)
  acoes_comum.py      ações que existem e as regras de cada uma
  sequencia.py        botões com várias ações
  obs_ws.py           conversa com o OBS
  plataforma.py       escolhe entre os módulos do Linux e os do Windows
codigo/linux/         o que fala com o Linux
codigo/windows/       o mesmo, para o Windows
codigo/editor/        a janela, em Qt; documento.py e catalogo.py não dependem dele
recursos/             página do celular, ícones, botões padrão e modelos de tela
testes/
```

O servidor usa só a biblioteca padrão do Python. O PySide6 é usado apenas pela janela.

### Testes

```bash
python3 -m unittest discover -s testes
```

Não é preciso instalar nada. Sem o PySide6, os testes da janela são pulados. Os testes usam uma pasta temporária e
portas livres, então não mexem nos seus botões nem em um Deck aberto.

Eles não cobrem a página do celular no navegador, o cabo USB nem os módulos do Windows.
