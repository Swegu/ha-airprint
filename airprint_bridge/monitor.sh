#!/usr/bin/env bash
set -uo pipefail

QUEUES=/tmp/airprint-queues
NOTIFIED=/tmp/airprint-notified
STATUS=/srv/status.json
PID_FILE=/run/airprint-monitor.pid
CORE=http://supervisor/core/api
INTERVAL=60
SLEEP_PID=""

echo $$ > "${PID_FILE}"
trap 'if [ -n "${SLEEP_PID}" ]; then kill "${SLEEP_PID}" 2>/dev/null || true; fi' USR1
touch "${NOTIFIED}"

notify() {
	curl -sS -o /dev/null -m 10 \
		-H "Authorization: Bearer ${SUPERVISOR_TOKEN}" \
		-H "Content-Type: application/json" \
		-X POST -d "$(jq -nc --arg t "$1" --arg m "$2" --arg i "airprint_$3" \
			'{title:$t, message:$m, notification_id:$i}')" \
		"${CORE}/services/persistent_notification/create" || true
}

dismiss() {
	curl -sS -o /dev/null -m 10 \
		-H "Authorization: Bearer ${SUPERVISOR_TOKEN}" \
		-H "Content-Type: application/json" \
		-X POST -d "$(jq -nc --arg i "airprint_$1" '{notification_id:$i}')" \
		"${CORE}/services/persistent_notification/dismiss" || true
}

snmp() {
	snmpget -v1 -c public -t 2 -r 0 -Oqv "$1" "$2" 2>/dev/null | tr -d '"'
}

alive() {
	[ -n "$(snmp "$1" 1.3.6.1.2.1.1.3.0)" ]
}

error_reasons() {
	local hex
	hex=$(snmpget -v1 -c public -t 2 -r 0 -Oqvx "$1" 1.3.6.1.2.1.25.3.5.1.2.1 2>/dev/null | tr -cd '0-9A-Fa-f')
	[ -n "${hex}" ] || return 0

	local bits=$((16#${hex:0:2}))
	local reasons=()

	((bits & 0x80)) && reasons+=("Paper low")
	((bits & 0x40)) && reasons+=("Out of paper")
	((bits & 0x20)) && reasons+=("Toner low")
	((bits & 0x10)) && reasons+=("Out of toner")
	((bits & 0x08)) && reasons+=("Door open")
	((bits & 0x04)) && reasons+=("Paper jam")
	((bits & 0x02)) && reasons+=("Offline")
	((bits & 0x01)) && reasons+=("Needs attention")

	printf '%s\n' "${reasons[@]}"
}

collect_supplies() {
	local raw
	raw=$(snmpwalk -v1 -c public -t 2 -r 0 -Onq "$1" 1.3.6.1.2.1.43.11.1.1 2>/dev/null || true)
	[ -n "${raw}" ] || {
		echo '[]'
		return 0
	}

	printf '%s\n' "${raw}" | python3 -c '
import json, re, sys

TYPES = {
    "3": "toner",
    "4": "waste_toner",
    "5": "ink",
    "6": "ink_cartridge",
    "7": "ink_ribbon",
    "8": "waste_ink",
    "9": "drum",
    "10": "developer",
    "15": "fuser",
    "20": "transfer_unit",
    "21": "ink_tank",
}

def clean_desc(val: str) -> str:
    val = val.strip()
    if val.startswith("\"") and val.endswith("\""):
        val = val[1:-1]
    if re.fullmatch(r"(?:[0-9A-Fa-f]{2}\s*)+", val) and " " in val:
        try:
            decoded = bytes.fromhex(val).decode("utf-8", errors="ignore").strip("\x00 ")
            if decoded:
                return decoded
        except ValueError:
            pass
    return val.strip()

entries = {}
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    parts = line.split(None, 1)
    if len(parts) != 2:
        continue
    oid, val = parts
    m = re.match(r"^\.?1\.3\.6\.1\.2\.1\.43\.11\.1\.1\.(\d+)\.\d+\.(\d+)$", oid)
    if not m:
        continue
    col, idx = m.group(1), m.group(2)
    item = entries.setdefault(idx, {})
    if col == "5":
        item["type"] = TYPES.get(val.strip(), "supply")
    elif col == "6":
        item["name"] = clean_desc(val)
    elif col == "8":
        item["capacity"] = val.strip()
    elif col == "9":
        item["level"] = val.strip()

out = []
for idx in sorted(entries, key=lambda x: int(x)):
    item = entries[idx]
    try:
        cap = int(item.get("capacity", ""))
        lvl = int(item.get("level", ""))
    except ValueError:
        continue
    if cap <= 0 or lvl < 0:
        continue
    pct = max(0, min(100, lvl * 100 // cap))
    name = item.get("name") or f"Supply {idx}"
    out.append({
        "id": idx,
        "name": name,
        "level": pct,
        "type": item.get("type", "supply"),
    })

print(json.dumps(out))
' 2>/dev/null || echo '[]'
}

resolve() {
	case "$1" in
	dnssd://*)
		local rest=${1#dnssd://}
		local service=${rest%%._*}
		local stype="_${rest#*._}"
		stype=${stype%%.local*}
		[ -n "${stype}" ] || stype="_pdl-datastream._tcp"
		timeout 6 avahi-browse -rtp "${stype}" 2>/dev/null |
			awk -F';' -v name="${service}" '$1 == "=" && $3 == "IPv4" && $4 == name { print $8 "\t" $9; exit }'
		;;
	socket://*|ipp://*|ipps://*)
		local scheme=${1%%://*}
		local hostport=${1#*://}
		hostport=${hostport%%/*}
		local port=${hostport##*:}
		if [ "${port}" = "${hostport}" ]; then
			case "${scheme}" in
			ipp|ipps) port=631 ;;
			*) port=9100 ;;
			esac
		fi
		printf '%s\t%s\n' "${hostport%%:*}" "${port}"
		;;
	esac
}

while true; do
	PRINTERS="[]"
	CONFIGURED=""
	FOUND=$(/discover.sh)

	: > "${QUEUES}.next"

	while IFS=$'\t' read -r QUEUE DEVICE LABEL LOCATION DRIVER; do
		[ -n "${QUEUE}" ] || continue
		CONFIGURED="${CONFIGURED} ${DEVICE}"
		LOCATION=${LOCATION:-}
		DRIVER=${DRIVER:-}

		if [ -z "${DRIVER}" ]; then
			MATCH=$(printf '%s' "${FOUND}" | jq -r --arg d "${DEVICE}" '.[] | select(.device == $d) | .driver // ""' | head -1)
			if [ -n "${MATCH}" ] && /queue.sh "${QUEUE}" "${DEVICE}" "${LABEL}" "${LOCATION}" "${MATCH}"; then
				echo "[airprint] ${LABEL}: driver ${MATCH} -> queue created"
				DRIVER=${MATCH}
			fi
		fi

		printf '%s\t%s\t%s\t%s\t%s\n' "${QUEUE}" "${DEVICE}" "${LABEL}" "${LOCATION}" "${DRIVER}" >> "${QUEUES}.next"

		IFS=$'\t' read -r HOST _ < <(resolve "${DEVICE}")

		if [ -z "${HOST:-}" ]; then
			ONLINE=false
			PROBLEM=false
			HOST=""
		elif alive "${HOST}"; then
			ONLINE=true
			PROBLEM=false
		else
			ONLINE=true
			PROBLEM=true
		fi

		JOBS=$(lpstat -o "${QUEUE}" 2>/dev/null | grep -c . || true)
		MODEL=$(printf '%s' "${FOUND}" | jq -r --arg d "${DEVICE}" '.[] | select(.device == $d) | .name' | head -1)

		TONER=null
		SUPPLY=""
		SUPPLIES="[]"
		PAGES=null
		REASONS="[]"

		if [ -n "${HOST}" ]; then
			SUPPLIES=$(collect_supplies "${HOST}")
			[ -n "${SUPPLIES}" ] || SUPPLIES="[]"

			TONER=$(printf '%s' "${SUPPLIES}" | jq -r '.[0].level // "null"')
			SUPPLY=$(printf '%s' "${SUPPLIES}" | jq -r '.[0].name // ""')

			COUNT=$(snmp "${HOST}" 1.3.6.1.2.1.43.10.2.1.4.1.1)
			[ -n "${COUNT}" ] && [ "${COUNT}" -ge 0 ] 2>/dev/null && PAGES=${COUNT}

			REASONS=$(error_reasons "${HOST}" | jq -Rc '[., inputs] | map(select(length > 0))' 2>/dev/null || echo '[]')
			[ -n "${REASONS}" ] || REASONS="[]"
		fi

		PRINTERS=$(printf '%s' "${PRINTERS}" | jq -c \
			--arg id "${QUEUE}" --arg device "${DEVICE}" --arg name "${LABEL}" --arg host "${HOST}" \
			--arg model "${MODEL}" --arg supply "${SUPPLY}" --arg driver "${DRIVER}" \
			--argjson online "${ONLINE}" --argjson problem "${PROBLEM}" --argjson jobs "${JOBS}" \
			--argjson toner "${TONER}" --argjson supplies "${SUPPLIES}" --argjson pages "${PAGES}" --argjson reasons "${REASONS}" \
			'. + [{id:$id, device:$device, name:$name, model:$model, driver:$driver, host:$host, online:$online, problem:$problem, jobs:$jobs, toner:$toner, supply:$supply, supplies:$supplies, pages:$pages, reasons:$reasons}]')

		if [ -n "${DRIVER}" ]; then
			if grep -qx "nodriver_${QUEUE}" "${NOTIFIED}"; then
				sed -i "/^nodriver_${QUEUE}$/d" "${NOTIFIED}"
				dismiss "nodriver_${QUEUE}"
			fi
		elif [ -n "${MODEL}" ]; then
			if ! grep -qx "nodriver_${QUEUE}" "${NOTIFIED}"; then
				echo "nodriver_${QUEUE}" >> "${NOTIFIED}"
				notify "Printer needs a driver" \
					"**${LABEL}** has no driver, so it cannot print. Add one in the AirPrint Bridge add-on's **Drivers** option — see the [README](https://github.com/Swegu/ha-airprint#drivers)." \
					"nodriver_${QUEUE}"
			fi
		fi

		if [ "${PROBLEM}" = "true" ] && [ "${JOBS}" -gt 0 ]; then
			if ! grep -qx "stuck_${QUEUE}" "${NOTIFIED}"; then
				echo "stuck_${QUEUE}" >> "${NOTIFIED}"
				WHY=$(printf '%s' "${REASONS}" | jq -r 'join(", ")')
				[ -n "${WHY}" ] || WHY="It is usually out of paper, jammed, or showing an error"
				notify "Printer not accepting jobs" \
					"**${LABEL}** is refusing print jobs and ${JOBS} job(s) are waiting. ${WHY}." \
					"stuck_${QUEUE}"
			fi
		elif [ "${PROBLEM}" = "false" ]; then
			if grep -qx "stuck_${QUEUE}" "${NOTIFIED}"; then
				sed -i "/^stuck_${QUEUE}$/d" "${NOTIFIED}"
				dismiss "stuck_${QUEUE}"
			fi
		fi
	done < "${QUEUES}"

	mv "${QUEUES}.next" "${QUEUES}"

	DISCOVERED="[]"

	while read -r ROW; do
		[ -n "${ROW}" ] || continue
		DEVICE=$(printf '%s' "${ROW}" | jq -r '.device')
		NAME=$(printf '%s' "${ROW}" | jq -r '.name')

		case " ${CONFIGURED} " in
		*" ${DEVICE} "*) continue ;;
		esac

		DISCOVERED=$(printf '%s' "${DISCOVERED}" | jq -c --argjson found "${ROW}" '. + [$found]')

		ID=$(printf '%s' "${DEVICE}" | tr -cs 'A-Za-z0-9' '_')
		grep -qx "new_${ID}" "${NOTIFIED}" && continue
		echo "new_${ID}" >> "${NOTIFIED}"
		notify "New printer found" \
			"**${NAME}** is on your network but is not set up. Add it under Settings → Devices & Services → AirPrint Bridge." \
			"new_${ID}"
	done < <(printf '%s' "${FOUND}" | jq -c '.[]')

	SLUG=$(curl -sS -m 10 -H "Authorization: Bearer ${SUPERVISOR_TOKEN}" http://supervisor/addons/self/info 2>/dev/null | jq -r '.data.slug // ""')

	jq -nc --argjson printers "${PRINTERS}" --argjson discovered "${DISCOVERED}" --arg slug "${SLUG}" \
		'{printers:$printers, discovered:$discovered, slug:$slug}' > "${STATUS}.tmp"
	mv "${STATUS}.tmp" "${STATUS}"

	sleep "${INTERVAL}" &
	SLEEP_PID=$!
	wait "${SLEEP_PID}" 2>/dev/null || true
	SLEEP_PID=""
done
