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
  rmdir "$pasta/__pycache__" 2>/dev/null || true
fi
destino="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
mkdir -p "$destino"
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
# Atalho no menu de aplicativos para o programa de configuração.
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
systemctl --user enable deck.service
systemctl --user restart deck.service
echo "Pronto. Para mudar os botões, abra o Deck no menu de aplicativos."
python3 -c "import PySide6.QtSvg" 2>/dev/null || echo "Falta instalar o que a janela usa: sudo pacman -S --needed pyside6 qt6-svg"
echo "Para ver o link: journalctl --user -u deck -n 30 --no-pager -o cat"
