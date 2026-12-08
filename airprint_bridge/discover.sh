#!/usr/bin/env bash
set -uo pipefail

driver_for() {
	local device_id=$1 model=$2 mfg=${3:-} driver=""

	if [ -n "${device_id}" ]; then
		driver=$(lpinfo --device-id "${device_id}" -m 2>/dev/null | awk 'NR == 1 { print $1 }')
	fi

	if [ -z "${driver}" ] && [ -n "${model}" ]; then
		driver=$(lpinfo --make-and-model "${model}" -m 2>/dev/null | awk 'NR == 1 { print $1 }')
	fi

	if [ -z "${driver}" ] && [ -n "${mfg}" ] && [ -n "${model}" ]; then
		driver=$(lpinfo --make-and-model "${mfg} ${model}" -m 2>/dev/null | awk 'NR == 1 { print $1 }')
	fi

	if [ -z "${driver}" ] && [ -n "${model}" ]; then
		driver=$(lpinfo -m 2>/dev/null | grep -iF -- "${model}" | awk 'NR == 1 { print $1 }')
	fi

	printf '%s' "${driver}"
}

txt_value() {
	printf '%s' "$1" | grep -o "\"$2=[^\"]*\"" | head -1 | sed "s/^\"$2=//; s/\"\$//"
}

SELF_IPS=" $(hostname -I 2>/dev/null || true) 127.0.0.1 "
FOUND="[]"

for STYPE in _pdl-datastream._tcp _ipp._tcp _printer._tcp; do
	while IFS=';' read -r _ _ _ SERVICE _ _ _ IP _ TXT; do
		[ -n "${SERVICE}" ] || continue
		[ -n "${IP}" ] || continue

		# Skip services advertised by this add-on's own CUPS instance
		case "${SELF_IPS}" in
		*" ${IP} "*) continue ;;
		esac

		MFG=$(txt_value "${TXT}" usb_MFG)
		MDL=$(txt_value "${TXT}" usb_MDL)

		MODEL="${MDL}"
		[ -n "${MODEL}" ] || MODEL=$(txt_value "${TXT}" ty)
		[ -n "${MODEL}" ] || MODEL=$(txt_value "${TXT}" product | tr -d '()')
		[ -n "${MODEL}" ] || MODEL="${SERVICE}"

		DEVICE_ID=""
		[ -n "${MFG}" ] && DEVICE_ID="MFG:${MFG};"
		[ -n "${MDL}" ] && DEVICE_ID="${DEVICE_ID}MDL:${MDL};"

		DRIVER=$(driver_for "${DEVICE_ID}" "${MODEL}" "${MFG}")
		FOUND=$(printf '%s' "${FOUND}" | jq -c \
			--arg device "dnssd://${SERVICE}.${STYPE}.local/" \
			--arg name "${MODEL}" --arg address "${IP}" --arg id "${DEVICE_ID}" --arg driver "${DRIVER}" \
			'. + [{device:$device, name:$name, address:$address, device_id:$id, driver:$driver}]')
	done < <(timeout 6 avahi-browse -rtp "${STYPE}" 2>/dev/null | grep '^=' | grep ';IPv4;')
done

# Prefer the highest-priority protocol (_pdl-datastream > _ipp > _printer) per printer IP
printf '%s' "${FOUND}" | jq -c 'reduce .[] as $item ([]; if any(.[]; .address == $item.address) then . else . + [$item] end)'
