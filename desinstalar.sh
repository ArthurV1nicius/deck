#!/bin/sh
# Remove o Deck do sistema: fecha tudo, tira do início do PC e do menu de aplicativos.
# Uso: sh desinstalar.sh          pergunta se apaga também os seus botões
#      sh desinstalar.sh --tudo   apaga os botões e as configurações sem perguntar
set -e
case "${1:-}" in
  ""|--tudo) ;;
  *) echo "Opção desconhecida: $1" >&2; exit 1 ;;
esac
if [ "$(id -u)" = 0 ]; then
  echo "Rode sem sudo, com o seu usuário." >&2; exit 1
fi
perguntar() { # sem terminal para responder, vale "não"
  [ -t 0 ] || return 1
  printf '%s [s/N] ' "$1"
  read -r resposta || return 1
  case "$resposta" in [sS]*) return 0 ;; *) return 1 ;; esac
}
pasta=$(cd "$(dirname "$0")" && pwd)
config="${XDG_CONFIG_HOME:-$HOME/.config}"
servico="$config/systemd/user/deck.service"

echo "Fechando o Deck..."
systemctl --user disable --now deck.service 2>/dev/null || true
python3 "$pasta/deck.py" --encerrar 2>/dev/null || true
aberta() { ps -u "$(id -u)" -o args= | grep -F "$pasta/deck.py" | grep -q -e --programa -e --bandeja; }
espera=0
while aberta; do
  if [ "$espera" -ge 40 ]; then
    echo "A janela do Deck ainda está aberta. Salve ou descarte as mudanças, feche-a e rode de novo." >&2; exit 1
  fi
  espera=$((espera + 1)); sleep 0.5
done

rm -f "$servico" "$config/autostart/deck-bandeja.desktop" \
  "${XDG_DATA_HOME:-$HOME/.local/share}/applications/deck-programa.desktop"
systemctl --user daemon-reload 2>/dev/null || true
systemctl --user reset-failed deck.service 2>/dev/null || true
echo "Removido do início do PC e do menu de aplicativos."

if [ -e /etc/udev/rules.d/70-deck-watts.rules ]; then
  if perguntar "Desfazer também a leitura dos watts do processador? Pede a sua senha."; then
    sh "$pasta/codigo/linux/liberar-watts.sh" --desfazer || echo "Não consegui desfazer a leitura dos watts."
  else
    echo "A leitura dos watts continua liberada. Para desfazer: sh '$pasta/codigo/linux/liberar-watts.sh' --desfazer"
  fi
fi

if [ -d "$config/deck" ]; then
  if [ "${1:-}" = --tudo ] || perguntar "Apagar também os seus botões e configurações? Não dá para recuperar."; then
    rm -rf "$config/deck"
    echo "Botões e configurações apagados."
  else
    echo "Seus botões continuam em $config/deck, caso instale de novo."
  fi
fi
echo "Pronto. Se quiser, apague também esta pasta: $pasta"
echo "Se instalou o certificado do Deck no celular, remova-o nas Configurações do Android, em credenciais do usuário."
