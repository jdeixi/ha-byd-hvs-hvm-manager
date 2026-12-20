#!/bin/sh
# Wegwerf-Home-Assistant für 2.0 (nur auf diesem Rechner): sh dev/wegwerf_ha.sh <Ordner> [start|stop] [mit-alt]
# Container zwei-null-ha, Port 8200 (mit HA_CONTAINER=… und HA_PORT=… ein anderer). Bindet die Integration aus diesem Repository schreibgeschützt ein.
# „mit-alt“: zusätzlich die Begleit-Integration aus 1.x (byd_hvs_logger, Commit c160d72 = 1.1.0, mit ALT_COMMIT=… eine
# andere, z. B. b0eb83c = 1.2.0 mit dem Sensor „Ausgleich aufgeholt“) – für die Prüfung „nebeneinander“ und den Umzug.
# MIT_2ALT=<Tag>: zusätzlich 2.0 unter dem alten Namen (fronius_battery_manager, z. B. v2.0.0b10) als beschreibbare Kopie
# in custom_components/ – wie nach einem Update über den Marketplace (Z-067). Quelle: dieses Repository (ALT2_REPO=… ein anderes).
# Immer dabei: Nachbau byd_hvs, Nachbau fronius_modbus, Nachbau fronius (erst nach dem Einrichten aktiv), Nachbau eines
# fremden Wechselrichters (fremd_wr, erst nach dem Einrichten aktiv, Z-064) und Test-Handy aus dev/nachbau/ (in eine Kopie
# gesetzt, eindeutiger Ordner je Start). OHNE_FM=1: ohne Nachbau fronius_modbus (Z-064). SMA_WR=1 / KOSTAL_WR=1 / SUNGROW_WR=1: mit Nachbau
# SMA-Wechselrichter (Z-069), Kostal Plenticore (Z-071) bzw. Sungrow SH-RT (Z-072).
# NEU_SPAETER=1: die neue Fassung nicht einbinden (der Test legt sie später selbst als Kopie hin, wie von Hand).
# NEU_KOPIE=1: die neue Fassung als beschreibbare Kopie statt schreibgeschützt (gepackte Karten, Z-090).
# OHNE_GITHUB=1: GitHub und den Marketplace-Katalog im Container auf 127.0.0.1 lenken – es wird nichts heruntergeladen.
# Nur Testdaten. Andere Container werden nie angefasst.
set -e
D="$1"; S="$2"; M="$3"; R="$(cd "$(dirname "$0")/.." && pwd)"; N=${HA_CONTAINER:-zwei-null-ha}; P=${HA_PORT:-8200}
[ -n "$D" ] || { echo "Ordner fehlt"; exit 1; }
docker rm -f $N >/dev/null 2>&1 || true
[ "$S" = stop ] && exit 0
mkdir -p "$D/custom_components" "$D/www"  # www vor dem Start, sonst bedient HA /local nicht
[ -f "$D/configuration.yaml" ] || cat > "$D/configuration.yaml" <<'Y'
homeassistant:
  name: Test 2.0
  time_zone: Europe/Vienna
  country: AT
  unit_system: metric
  language: de
default_config:
recorder:
  commit_interval: 1
logger:
  default: warning
  logs:
    custom_components.byd_hvs_manager: debug
Y
grep -q "^nachbau_handy:" "$D/configuration.yaml" || printf '\nnachbau_handy:\n' >> "$D/configuration.yaml"
if [ -n "$OHNE_FM" ]; then
  sed -i '' '/^fronius_modbus:/d' "$D/configuration.yaml"
else
  grep -q "^fronius_modbus:" "$D/configuration.yaml" || printf '\nfronius_modbus:\n' >> "$D/configuration.yaml"
fi
# SMA_WR=1: Nachbau SMA-Wechselrichter (Modbus TCP 127.0.0.1:5502 im Container, Z-069)
if [ -n "$SMA_WR" ]; then
  grep -q "^sma_wr:" "$D/configuration.yaml" || printf '\nsma_wr:\n' >> "$D/configuration.yaml"
else
  sed -i '' '/^sma_wr:/d' "$D/configuration.yaml"
fi
# KOSTAL_WR=1: Nachbau Kostal Plenticore (Modbus TCP 127.0.0.1:6502 im Container, Z-071)
if [ -n "$KOSTAL_WR" ]; then
  grep -q "^kostal_wr:" "$D/configuration.yaml" || printf '\nkostal_wr:\n' >> "$D/configuration.yaml"
else
  sed -i '' '/^kostal_wr:/d' "$D/configuration.yaml"
fi
# SUNGROW_WR=1: Nachbau Sungrow SH-RT (Modbus TCP 127.0.0.1:7502 im Container, Z-072)
if [ -n "$SUNGROW_WR" ]; then
  grep -q "^sungrow_wr:" "$D/configuration.yaml" || printf '\nsungrow_wr:\n' >> "$D/configuration.yaml"
else
  sed -i '' '/^sungrow_wr:/d' "$D/configuration.yaml"
fi
# Automationen aus dem UI-Editor laden (für die Prüfung der alten Warn-Automationen, Z-038)
grep -q "^automation:" "$D/configuration.yaml" || printf '\nautomation: !include automations.yaml\n' >> "$D/configuration.yaml"
[ -f "$D/automations.yaml" ] || echo "[]" > "$D/automations.yaml"
grep -q "^script:" "$D/configuration.yaml" || printf '\nscript: !include scripts.yaml\n' >> "$D/configuration.yaml"
[ -f "$D/scripts.yaml" ] || echo "{}" > "$D/scripts.yaml"
# Nachbauten als Kopie (Docker Desktop lieferte bei verschachtelten Mounts veraltete Dateien, Meldung „Entwicklung“ 09.12.)
rm -rf "$D/custom_components/byd_hvs" "$D/custom_components/nachbau_handy" "$D/custom_components/fronius_modbus" "$D/custom_components/fronius" "$D/custom_components/fremd_wr" "$D/custom_components/sma_wr" "$D/custom_components/kostal_wr" "$D/custom_components/sungrow_wr"
cp -R "$R/dev/nachbau/byd_hvs" "$R/dev/nachbau/nachbau_handy" "$R/dev/nachbau/fronius" "$R/dev/nachbau/fremd_wr" "$R/dev/nachbau/sma_wr" "$R/dev/nachbau/kostal_wr" "$R/dev/nachbau/sungrow_wr" "$D/custom_components/"
[ -n "$OHNE_FM" ] || cp -R "$R/dev/nachbau/fronius_modbus" "$D/custom_components/"
if [ -n "$NEU_SPAETER" ]; then
  set --
elif [ -n "$NEU_KOPIE" ]; then
  # Z-090: beschreibbare Kopie statt Mount „nur lesen“ – so legt 2.0 in frontend/ die gepackten Karten an (wie bei einer
  # echten Installation); dev/test_karten_gz_ha.mjs prüft sie
  rm -rf "$D/custom_components/byd_hvs_manager"; cp -R "$R/custom_components/byd_hvs_manager" "$D/custom_components/"
  rm -f "$D"/custom_components/byd_hvs_manager/frontend/*.gz
  set --
else
  set -- -v "$R/custom_components/byd_hvs_manager:/config/custom_components/byd_hvs_manager:ro"
fi
if [ -n "$OHNE_GITHUB" ]; then
  for H in api.github.com github.com raw.githubusercontent.com codeload.github.com objects.githubusercontent.com \
           data-v2.hacs.xyz ghapi.hacs.vip ghrp.hacs.vip ghrp2.hacs.vip gh-proxy.org; do
    set -- "$@" --add-host "$H:127.0.0.1"
  done
fi
if [ "$M" = mit-alt ]; then
  # eigener Ordnername je Start: Docker Desktop scheitert an einem gerade gelöschten und neu angelegten Ordner
  rm -rf "$D"/alt*; A="$D/alt-$(date +%s)"; mkdir -p "$A"
  git -C "$R/../ha-byd-hvs-hvm-logger-integration" archive "${ALT_COMMIT:-c160d72}" custom_components/byd_hvs_logger | tar -x -C "$A"
  set -- "$@" -v "$A/custom_components/byd_hvs_logger:/config/custom_components/byd_hvs_logger:ro"
fi
rm -rf "$D/custom_components/fronius_battery_manager"
if [ -n "$MIT_2ALT" ]; then
  git -C "${ALT2_REPO:-$R}" archive "$MIT_2ALT" custom_components/fronius_battery_manager | tar -x -C "$D"
fi
docker run -d --name $N -p 127.0.0.1:$P:8123 -e TZ=Europe/Vienna -v "$D:/config" "$@" \
  ghcr.io/home-assistant/home-assistant:${HA_TAG:-2026.12.0} >/dev/null
echo "$N läuft auf http://127.0.0.1:$P (HA ${HA_TAG:-2026.12.0})"
