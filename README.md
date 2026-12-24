# Deck

Transforma um celular em stream deck: uma tela de botões que controla o PC pelo cabo USB ou pelo Wi-Fi.
O celular só precisa de um navegador; não há aplicativo para instalar nele.

- **Botões** para abrir programas, sites, arquivos e comandos, enviar atalhos de teclado e controlar janelas, som,
  mídia, Spotify e OBS.
- **Várias ações** em um botão só, em ordem e com esperas.
- **Painéis** com player do Spotify, situação da live, volume por programa, saída de som, uso do PC, relógio e clima.
- **Jogos da Steam** em uma lista de capas que se atualiza sozinha, os últimos jogados primeiro, ou um por botão. O Deck
  lê os arquivos que a Steam guarda no PC, sem usar a sua conta nem a internet.
- **Troca de tela sozinha** conforme o programa em uso no PC, e volta à anterior quando você sai dele (no KDE, no
  Hyprland e no Windows).
- **Sites** no navegador padrão ou em outro que você escolher, em um perfil específico se ele tiver mais de um.
- **Editor** em uma aba do navegador do PC, para montar as telas arrastando as peças.
- **Atualização** com um botão, que volta à versão anterior se a nova não abrir.

## Instalar no Linux

Precisa do Python 3.10 ou mais novo e de um navegador. Não há pacote do Python para instalar. Na pasta do Deck e sem
`sudo`:

```bash
sh instalar.sh
```

Isso liga o Deck junto com a sessão gráfica e o põe no menu de aplicativos. Para usar só o cabo, sem abrir nada na
rede, rode `sh instalar.sh --usb`. O serviço guarda o caminho desta pasta: se mudá-la de lugar, instale de novo.

Para atualizar, use o botão do editor: veja [Atualizar](#atualizar).

Cada recurso usa um programa do sistema. Instale só os que quiser; a aba **Conexão** mostra o que falta.

| Para usar | Arch | Debian, Ubuntu | Fedora | openSUSE |
| --- | --- | --- | --- | --- |
| Cabo USB | `android-tools` | `adb` | `android-tools` | `android-tools` |
| Volume e microfone | `wireplumber` | `wireplumber` | `wireplumber` | `wireplumber` |
| Volume por programa e saídas de som | `libpulse` | `pulseaudio-utils` | `pulseaudio-utils` | `pulseaudio-utils` |
| Música e Spotify | `playerctl` | `playerctl` | `playerctl` | `playerctl` |
| Atalhos de teclado | `ydotool` | `ydotool` | `ydotool` | não tem |
| Código QR do Wi-Fi | `qrencode` | `qrencode` | `qrencode` | `qrencode` |
| Https no Wi-Fi | `openssl` | `openssl` | `openssl` | `openssl` |

O Deck reconhece essas distribuições e as que derivam delas, como Manjaro, Linux Mint e Nobara, e mostra o comando certo
de cada uma. Nas outras ele diz só o nome do programa. Os nomes do openSUSE ainda não foram testados em um de verdade.

### Atalhos de teclado

O `ydotool` precisa ser da versão 1 ou mais nova, com o serviço dele ligado.

- **Arch:** o botão da aba Conexão liga o serviço.
- **Ubuntu 24.04 e Debian 13:** o pacote deles é o 0.1.8, antigo demais. No Debian 13 há um mais novo no
  `trixie-backports`.
- **Fedora:** o serviço é do sistema, e o seu usuário precisa de acesso a ele. Rode `sudo systemctl edit ydotool`, cole
  as linhas abaixo com o número que `id -u` mostrar no lugar de `1000`, e depois
  `sudo systemctl enable --now ydotool`. Este caminho ainda não foi testado em um Fedora de verdade.

```ini
[Service]
ExecStart=
ExecStart=/usr/bin/ydotoold --socket-own=1000:1000
```

## Windows

O código foi escrito para o Windows 10 e 11 e para vir em um instalador, que **não está nesta pasta**. Sem ele, instale
o Python 3.11 ou mais novo e, na pasta do Deck, os pacotes que ele usa:

```bash
python -m pip install -r requisitos-windows.txt
```

Depois abra o editor. O Deck liga junto e passa a iniciar com o PC; dá para desligar isso na aba **Conexão**.

```bash
python deck.py --programa
```

## Atualizar

Quando há versão nova, aparece **Atualizar o Deck…** no alto do editor. Ele mostra o que muda, baixa a versão do GitHub e
reinicia o Deck. O celular volta sozinho em alguns segundos, e as suas telas não mudam.

- Só é oferecida a versão da `main` que passou nos testes automáticos.
- A versão nova é experimentada antes da troca. Se mesmo assim ela não abrir, a anterior volta sozinha.
- A versão anterior fica guardada em `.atualizacao/anterior`, na pasta do Deck, até a próxima atualização. Se você mudou
  algum arquivo do programa, a sua mudança está lá.
- Na aba **Conexão**, em Versão do Deck, dá para procurar na hora e para desligar o aviso. Com ele desligado, o Deck só
  fala com o GitHub quando você clica em **Procurar agora**.
- Se a pasta for um clone do git, o botão atualiza pelo git. Ela precisa estar na `main` e sem mudanças por guardar.

Para atualizar à mão, copie os arquivos novos por cima da pasta e rode o `instalar.sh` outra vez. No Windows, desligue o
Deck antes e abra de novo depois. O `instalar.sh` também tira o que sobrou de versões antigas, como o editor em Qt.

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
deck.py --programa   abre o editor no navegador, ligando o servidor se ele estiver parado
deck.py --iniciar    só liga o servidor, se ele estiver parado
deck.py --encerrar   desliga o servidor
```

No dia a dia, abra o **Deck** pelo menu de aplicativos: ele abre o editor no navegador padrão. As mudanças só chegam ao
celular depois de **Salvar** (Ctrl + S).

Para não montar tudo do zero, use **Duplicar** em um botão (Ctrl + D) ou em uma tela inteira. **Copiar** (Ctrl + C) leva
uma peça para outra tela, com Ctrl + V ou o botão **Colar**.

Os botões de site abrem no navegador padrão do sistema. Para usar outro, escolha em **Navegador**, na aba **Conexão**, ou
em **Abrir em**, na lateral de um botão, se for só para ele. Aparecem os navegadores instalados no PC e, se houver mais de
um, os perfis deles: Chrome, Chromium, Edge, Brave, Vivaldi, Helium, Firefox, Zen, LibreWolf, Floorp e Waterfox. Outros
navegadores, como o Opera, também podem ser escolhidos, mas sem a lista de perfis.

Tocar várias vezes seguidas em um botão vale por todos os toques, na ordem. A exceção são os que abrem alguma coisa ou
mexem na live e na gravação: enquanto o primeiro toque não termina, os outros não contam, e o celular avisa. Se a rede
falhar por até 3 segundos, o celular tenta de novo sozinho.

Quando uma tela enche, um botão dela pode abrir mais botões por cima, em um cartão, sem sair da tela. Clique em **+**,
**Abrir tela ou pasta**, **Criar botões que abrem por cima**. Para mudar um botão que já troca de tela, ligue **Abrir por
cima desta tela** na lateral dele. No celular, o cartão fecha ao tocar fora dele, em **Voltar** ou em um botão que abre
alguma coisa no PC. Uma tela com mais de uma página de botões não cabe no cartão e abre inteira.

Um botão que só abre o navegador, sem site, mostra o nome e o logo dele. Se você der outro nome ou ícone ao botão, eles
ficam como estão.

**Exportar** cria um arquivo com todas as telas, ou só a atual, e com as imagens dos botões. Serve de cópia de segurança
e para levar tudo a outro PC. **Importar** junta as telas do arquivo às suas ou troca as suas por elas, e nada é gravado
até você salvar. Antes, mostra os comandos que vêm no arquivo: só aceite se confia em quem o fez.

Fechar a aba não desliga nada, e o celular continua funcionando. Para desligar, ou para escolher se o Deck liga junto
com o PC, use a aba **Conexão**.

## Onde ficam os seus dados

Em `~/.config/deck` no Linux e em `%APPDATA%\deck` no Windows.

| Arquivo | O que é |
| --- | --- |
| `botoes.json` | Telas e botões, um botão por linha. Pode ser editado à mão |
| `botoes.anterior.json` | Como estava antes do último salvamento |
| `icones/` | Imagens escolhidas para os botões |
| `atualizacao.json` | Se o editor avisa de versão nova e se a última atualização falhou |
| `celulares.json` | Celulares conectados e o resumo da chave de cada um |
| `.chave-programa` | Chave do editor |
| `certificado/` | Certificado do https, criado neste PC |

## Segurança

- Quem tem o link ou o código QR pode acionar os seus botões. **Não compartilhe nenhum dos dois.** Cada código vale para
  um celular só; depois de usado, aparece outro.
- Cada celular tem a própria chave. Perdeu um? Na aba **Conexão**, em Celulares conectados, clique em **Remover**: ele
  para de funcionar na hora, e os outros continuam.
- Até a versão anterior todos usavam a mesma chave. Cada celular troca a dele sozinho ao abrir o Deck. Depois da primeira
  remoção a chave antiga deixa de valer, e quem ainda não tinha trocado precisa ler o código de novo.
- O celular aciona botões que já existem, mas não cria nem edita, e não recebe os comandos deles.
- Só o editor edita. Ele usa outra porta, que só atende o próprio PC, e outra chave.
- O endereço do editor sozinho não abre os seus botões. Ao abrir pelo menu, o Deck cria um código que vale uma vez e por
  um minuto; por isso, um favorito não funciona. Recarregar a aba funciona.
- Pelo Wi-Fi a conexão é em https. Sem `openssl` (ou o pacote `cryptography`) ela cai para http, sem criptografia.
- O Deck só usa a internet para a previsão do tempo (Open-Meteo), a capa do Spotify, para ver no GitHub se há versão nova
  (dá para desligar) e, no Windows, para baixar o `adb` quando você pede.
- Atualizar roda no seu PC o que está na `main` do repositório. Quem puder gravar nela pode mudar o seu Deck.

## Problemas comuns

| O que acontece | O que fazer |
| --- | --- |
| O Deck não liga no Linux | `journalctl --user -u deck -n 30 --no-pager -o cat` |
| O Deck não liga no Windows | Veja `%APPDATA%\deck\deck.log` |
| O celular não abre a página pelo Wi-Fi | Confira se estão na mesma rede e libere a porta 8765 no firewall |
| Os atalhos de teclado não funcionam | Na aba Conexão, clique em Ligar serviço. Sem esse botão, veja [Atalhos de teclado](#atalhos-de-teclado) |
| Faltam os watts do processador no Linux | `sh codigo/linux/liberar-watts.sh` (`--desfazer` volta ao normal) |
| O editor diz para abrir o Deck pelo menu | O código de entrada venceu ou já foi usado. Abra de novo pelo menu |
| `Sem perfil "…" no …` | O perfil foi apagado ou mudou de nome no navegador. Escolha outro no botão ou na aba Conexão e salve |

As portas são 8765 (celular) e 8766 (editor). Para mudar, defina `DECK_PORTA` e `DECK_PORTA_PROGRAMA`.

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
  programa.py         servidor do editor e conferência do que é salvo
  config.py           botões e chaves na pasta do usuário
  celulares.py        a chave de cada celular
  grade.py            posição e tamanho das peças (10 colunas por 6 linhas)
  acoes_comum.py      ações que existem e as regras de cada uma
  navegadores.py      em qual navegador e perfil os sites abrem
  jogos.py            jogos instalados pela Steam e as capas deles
  atualizar.py        baixa a versão nova do GitHub e troca os arquivos
  sequencia.py        botões com várias ações
  obs_ws.py           conversa com o OBS
  plataforma.py       escolhe entre os módulos do Linux e os do Windows
codigo/linux/         o que fala com o Linux, e o nome dos pacotes de cada distribuição
codigo/windows/       o mesmo, para o Windows
recursos/             ícones, logos, botões padrão e modelos de tela
recursos/celular/     a página do celular
  base.js             conversa com o PC, avisos e imagens
  botoes.js           toque, segurar, repetir e várias ações
  telas.js            deslizar, pastas e montagem da grade
  obs.js, som.js, pc.js, clima.js, jogos.js, spotify.js   um arquivo por tipo de painel
  principal.js        liga as partes e repete as leituras
recursos/editor/      a página do editor
  catalogo.js         ações oferecidas, nomes e ícones
  documento.js        telas, encaixe das peças e Desfazer
  desenho.js          desenho das peças
  dialogos.js         escolha de ação, ícone, programa e arquivo
  arquivo.js          exportar e importar
  editor.js           o resto da página
testes/
```

O Deck usa só a biblioteca padrão do Python, e as páginas não usam nenhuma biblioteca de JavaScript.

### Testes

```bash
python3 -m unittest discover -s testes
```

Não é preciso instalar nada, mas os testes do editor são pulados sem o Node.js, e os que usam as páginas em um navegador
de verdade também precisam do Playwright (`npm install -g playwright`, com o `NODE_PATH` apontando para a pasta global).
Os testes usam uma pasta temporária e portas livres, então não mexem nos seus botões nem em um Deck aberto.

A cada envio, o GitHub roda todos no Ubuntu e no Windows (`.github/workflows/testes.yml`). As máquinas dele não têm placa
de som, celular, OBS nem player de música: nessas partes os testes só conferem que o Deck responde sem travar.
