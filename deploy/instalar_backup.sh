#!/usr/bin/env bash
# Instala na VPS o temporizador da copia de seguranca diaria (padrao do Naicas: systemd).
#   cd /DATA/AppData/Cras-django && sudo bash deploy/instalar_backup.sh
# Pode rodar de novo: reescreve as unidades e reativa o temporizador.
set -Eeuo pipefail

RAIZ="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
USUARIO="${SUDO_USER:-$(id -un)}"
GRUPO_DOCKER="$(stat -c '%g' /var/run/docker.sock)"
DOCKER_CONFIG="$RAIZ/.git/cras-docker"

[[ "$GRUPO_DOCKER" -ne 0 ]] || { echo 'O socket do Docker precisa de um grupo proprio.' >&2; exit 1; }
mkdir -p "$DOCKER_CONFIG" "$RAIZ/backups"
chown "$USUARIO" "$DOCKER_CONFIG"

for unidade in cras-backup.service cras-backup.timer; do
    sed -e "s|__USUARIO__|$USUARIO|" -e "s|__GRUPO_DOCKER__|$GRUPO_DOCKER|" -e "s|__DOCKER_CONFIG__|$DOCKER_CONFIG|" \
        "$RAIZ/deploy/$unidade" > "/etc/systemd/system/$unidade"
    chmod 644 "/etc/systemd/system/$unidade"
done
systemd-analyze verify /etc/systemd/system/cras-backup.service /etc/systemd/system/cras-backup.timer
systemctl daemon-reload
systemctl enable --now cras-backup.timer
systemctl list-timers cras-backup.timer --no-pager
