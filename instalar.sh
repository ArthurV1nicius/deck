#!/bin/sh
# Faz o Deck iniciar junto com a sessão gráfica e o coloca no menu (sem sudo).
# Uso: sh instalar.sh         (Wi-Fi e USB)
#      sh instalar.sh --usb   (só USB)
set -e
case "${1:-}" in
  ""|--usb) ;;
  *) echo "Opção desconhecida: $1" >&2; exit 1 ;;
esac
pasta=$(cd "$(dirname "$0")" && pwd)
# Até a versão anterior todos os arquivos ficavam soltos nesta pasta. Tira só os que eram do Deck.
if [ -d "$pasta/codigo" ] && [ -d "$pasta/recursos" ]; then
  for nome in acoes_comum acoes_linux acoes_windows catalogo certificado clima comum comum_windows conexao config \
      desenho dialogos_qt documento editor_qt foco grade janela_linux janela_qt janela_windows midia_windows obs_ws \
      plataforma programa sequencia sessao_linux sessao_windows sistema_comum sistema_linux sistema_windows \
      som_linux som_windows; do
    rm -f "$pasta/$nome.py" "$pasta/__pycache__/$nome".*.pyc
  done
  for nome in botoes-padrao.json logos.json modelos.json icones.js index.html certificado.html programa.html \
      deck.svg liberar-watts.sh; do
    rm -f "$pasta/$nome"
  done
  rm -f "$pasta/__pycache__"/deck.*.pyc
  # O editor era uma janela em Qt; agora é uma página, em recursos/editor.
  for nome in catalogo desenho dialogos_qt documento editor_qt janela_qt; do
    rm -f "$pasta/codigo/editor/$nome.py" "$pasta/codigo/editor/__pycache__/$nome".*.pyc
  done
  rm -f "$pasta/testes/test_catalogo.py" "$pasta/testes/test_documento.py" "$pasta/testes/test_editor_qt.py"
  rm -f "$pasta/recursos/index.html"  # a página do celular foi para recursos/celular
  rmdir "$pasta/codigo/editor/__pycache__" "$pasta/codigo/editor" 2>/dev/null || true
  rmdir "$pasta/__pycache__" 2>/dev/null || true
fi
destino="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
mkdir -p "$destino"
antes=$(systemctl --user is-enabled deck.service 2>/dev/null) || true
cat > "$destino/deck.service" <<FIM
[Unit]
Description=Deck (celular como stream deck)
After=graphical-session.target
PartOf=graphical-session.target

[Service]
ExecStart=/usr/bin/python3 "$pasta/deck.py" ${1:-}
Restart=on-failure
KillMode=process

[Install]
WantedBy=graphical-session.target
FIM
# O ícone ao lado do relógio não existe mais.
rm -f "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/deck-bandeja.desktop"
# Atalho no menu de aplicativos para o editor dos botões.
menu="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$menu"
cat > "$menu/deck-programa.desktop" <<FIM
[Desktop Entry]
Type=Application
Name=Deck
Comment=Configurar os botões do celular
Exec=/usr/bin/python3 "$pasta/deck.py" --programa
Icon=$pasta/recursos/deck.svg
Categories=Utility;
FIM
systemctl --user daemon-reload
# Quem já usava e desligou o início com o PC, na aba Conexão, continua com ele desligado.
[ "$antes" = disabled ] || systemctl --user enable deck.service
# Depois de falhar várias vezes seguidas, o sistema se recusa a ligar o serviço por um tempo. Começa a contar de novo.
systemctl --user reset-failed deck.service 2>/dev/null || true
systemctl --user restart deck.service
echo "Pronto. Abra o Deck no menu de aplicativos: a aba Conexão liga o celular, e a aba Botões muda as telas."
if ps -u "$(id -u)" -o args= | grep -F "$pasta/deck.py" | grep -q -e --bandeja -e --programa; then
  echo "O ícone antigo ao lado do relógio some quando você sair da sessão."
fi
echo "Se ele não abrir: journalctl --user -u deck -n 30 --no-pager -o cat"
