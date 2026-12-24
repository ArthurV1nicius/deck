#!/bin/sh
# Libera para o seu usuário a leitura do consumo do processador, em watts.
# O Linux deixa essa leitura só para o administrador, por isso pede a sua senha.
# Uso: sh liberar-watts.sh             libera
#      sh liberar-watts.sh --desfazer  volta ao normal
set -e
regra=/etc/udev/rules.d/70-deck-watts.rules
dono=$(id -u)
case "${1:-}" in
  "") ;;
  --desfazer) dono=0 ;;
  *) echo "Opção desconhecida: $1" >&2; exit 1 ;;
esac
if [ "$(id -u)" = 0 ]; then
  echo "Rode sem sudo, com o seu usuário. A senha é pedida na hora certa." >&2; exit 1
fi
if ! ls -d /sys/class/powercap/intel-rapl:* >/dev/null 2>&1 && [ "$dono" != 0 ]; then
  echo "Este processador não informa o consumo. Nada foi mudado."; exit 0
fi
if [ "$dono" = 0 ]; then
  sudo rm -f "$regra"
else
  # Vale de novo a cada vez que o PC liga. Muda só o dono do contador de energia.
  echo "ACTION==\"add\", SUBSYSTEM==\"powercap\", KERNEL==\"intel-rapl:*\", RUN+=\"/usr/bin/chown -f $dono /sys%p/energy_uj\"" |
    sudo tee "$regra" >/dev/null
fi
sudo udevadm control --reload
for arq in /sys/class/powercap/intel-rapl:*/energy_uj; do
  if [ -e "$arq" ]; then sudo chown "$dono" "$arq"; fi
done
if [ "$dono" = 0 ]; then echo "Pronto. A leitura voltou a ser só do administrador."
else echo "Pronto. Os watts do processador aparecem no celular em alguns segundos."; fi
