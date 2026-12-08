<p align="center">
  <img src="custom_components/airprint_bridge/brand/icon.png" width="128" alt="AirPrint Bridge">
</p>

<h1 align="center">AirPrint Bridge for Home Assistant</h1>

<p align="center">
  Share any network printer as an AirPrint printer from Home Assistant — with Epson ESC/P-R 1.8.8, multi-cartridge CMYK ink/toner sensors, HA button controls, and HA 2026.12+ Supervisor API compatibility.
</p>

---

**AirPrint Bridge** is an actively maintained fork of [aaronfagan/ha-airprint](https://github.com/aaronfagan/ha-airprint), built with its own distinct Home Assistant domain (`airprint_bridge`), add-on slug (`airprint_bridge`), status port (`8199`), mDNS service (`_airprint-br._tcp`), and drivers folder (`/share/airprint_bridge/drivers`) so it can be installed alongside the upstream project without colliding in HACS or Home Assistant.

> [!NOTE]
> Both repositories can be installed side-by-side in HACS and the Add-on Store. Because CUPS binds host port `631` (`host_network: true`), only **one** AirPrint add-on should be *running* at a time.

## What's different in AirPrint Bridge

- **Home Assistant 2026.12 / 2027.6+ ready**: Uses Home Assistant's supported Supervisor client (`get_supervisor_client(hass)`) instead of the deprecated `SUPERVISOR_TOKEN` over TCP.
- **Epson ESC/P-R 1.8.8 built in**: Compiles GPL-2.0+ `epson-inkjet-printer-escpr` 1.8.8 for both `amd64` and `aarch64`, adding out-of-the-box support for newer Epson EcoTank printers such as the **Epson ET-2860**.
- **Color / multi-cartridge ink & toner sensors**: Walks the full SNMP Printer-MIB supplies table to expose individual sensors per cartridge or ink tank (Black, Cyan, Magenta, Yellow, Drum, etc.).
- **Home Assistant button controls**: Adds **Print test page**, **Cancel all jobs**, and **Refresh status** buttons per printer device.
- **Side-by-side installable**: Uses `airprint_bridge` domain/slug, port `8199`, `_airprint-br._tcp`, and `/share/airprint_bridge/drivers`.

## Does my printer need this?

If your printer already does AirPrint, you don't need this — print to it directly.

If it doesn't, and you have been keeping a computer switched on so that everyone can print, this replaces it. Any printer reachable on your network over **port 9100 (Raw / PDL Datastream), IPP (631), or LPD (515)** will work.

## Printer settings required

Open your printer's web interface (`http://<printer-ip>`) and verify these network settings are enabled:

| Setting | Required? | Why |
| --- | --- | --- |
| **Bonjour / mDNS** | Recommended | Enables automatic printer discovery (`_pdl-datastream._tcp`, `_ipp._tcp`, `_printer._tcp`) and keeps printing working if the printer's IP changes. Without it, you can still add the printer manually by IP. |
| **Raw Port 9100 (PDL) / IPP / LPD** | Yes (at least one) | Allows CUPS to send print jobs to the printer. Port 9100 is preferred when available; IPP (`_ipp._tcp`) and LPD (`_printer._tcp`) are also discovered automatically. |
| **SNMP v1/v2c** (read-only community `public`) | Recommended | Used for **Online** status, **Health** errors (out of paper, jam, door open), **CMYK ink/toner levels**, and **Printed** page count — without waking the printer on port 9100. |
| **Same LAN / VLAN** | Yes | The printer and Home Assistant must be on the same subnet (or have an mDNS reflector forwarding mDNS across VLANs). |

> [!TIP]
> On **Epson EcoTank** printers (such as the ET-2860), open `http://<printer-ip>` → **Network** → **Network Services** and make sure **Bonjour**, **IPP** (and/or **Raw Port 9100**), and **SNMP** are turned on.

## Install

Two pieces: the **AirPrint Bridge** add-on (the print server) and the **AirPrint Bridge** integration (the setup screens, sensors, and buttons).

**1. Add-on** — Settings → Add-ons → Add-on Store → ⋮ → **Repositories** → add:

```
https://github.com/Swegu/ha-airprint
```

Install **AirPrint Bridge** and start it. A prebuilt image is pulled — `amd64` and `aarch64`, nothing is compiled on your machine.

**2. Integration** — add this repository to [HACS](https://hacs.xyz) as an Integration, install **AirPrint Bridge**, then restart Home Assistant. (Or copy `custom_components/airprint_bridge` into your `config` folder and restart.)

**3. Add your printer** — Home Assistant finds the add-on automatically and shows a **AirPrint Bridge** card under Settings → Devices & Services. Click **Add**. Your printer is already filled in:

| Field | |
| --- | --- |
| **Name** | Pre-filled with the printer's make and model. This is the name shown in the print dialogue. Clear it to go back to the make and model. |
| **Location** | Optional. Shown under the name when printing. |
| **Icon** | Optional. An emoji shown in front of the name — see [Icons](#icons). |

There is no IP address to type. The printer is found on the network, and stays found even if its address changes — see [How it finds your printer](#how-it-finds-your-printer).

If no driver is available for your printer, you are asked for one here — see [Drivers](#drivers).

That's it. The printer now appears in the print dialogue on any device that speaks AirPrint.

## Sensors & Controls

Each printer becomes a device in Home Assistant:

| Entity | What it tells you / does |
| --- | --- |
| **Status** | `Ready`, `Printing`, `Out of paper`, `Paper jam`, `Toner low`, `Door open`, `Offline`, `No driver` |
| **Health** | `OK` / `Problem` — the one to alert on |
| **Online** | Whether the printer answers on the network |
| **Queue** | Jobs waiting |
| **Toner / Ink supplies** | Percentage remaining per cartridge or ink tank (e.g., Black, Cyan, Magenta, Yellow, Drum) |
| **Printed** | The printer's lifetime page counter |
| **Print test page** | Sends a CUPS test page to the printer |
| **Cancel all jobs** | Clears all queued jobs for the printer |
| **Refresh status** | Triggers an immediate status poll without waiting for the 60s interval |

Ink/toner levels, page count and the *reason* behind a problem come from **SNMP** (the standard Printer MIB). Printers that don't expose it don't get those sensors; everything else still works.

You also get a notification when a printer is refusing jobs with work queued behind it — *"Out of paper"* — when a printer turns up on the network that isn't set up yet, and when a printer has no driver and so cannot print.

## Drivers

Most printers need nothing here.

The free driver set is bundled — over 11,000 drivers (Gutenprint, brlaser, foomatic, OpenPrinting PPDs, and **Epson ESC/P-R 1.8.8** covering newer EcoTank models such as the ET-2860) — and the right one is **matched to your printer automatically** from its device ID. If the add-on's log shows a driver and a queue, you're done.

**If your printer needs a driver from its manufacturer**, supply it yourself — vendor drivers are proprietary and cannot be shipped with the add-on. Two ways:

**Give Home Assistant a link to it.** If no driver is matched when you add the printer, you are asked for one. Paste a link and it is downloaded, cached and installed — it belongs to that printer, and you can change it later from its **Driver file URL** field.

Skip it and the printer is still added, but its **Status** reads `No driver` and Home Assistant raises a repair until you supply one.

A `.deb`, a `.ppd` or a vendor `.tar.gz` all work — for a tarball, the packages inside that match your architecture are found and installed. Change the link and the old file is cleaned up.

Any URL works, so **host the driver yourself** if you can. Vendor links are usually version-pinned and break when the vendor ships an update.

**Or drop the file in.** Put a `.deb`, `.ppd` or `.tar.gz` into `/share/airprint_bridge/drivers` (Home Assistant's *share* folder, reachable with the Samba or File Editor add-on). It is installed on start.

If nothing matches your printer, the add-on says so in its log and skips it, rather than setting up a queue that cannot print.

## How it finds your printer

The print queue holds the printer's Bonjour name, not its IP address:

```
dnssd://PRINTER._pdl-datastream._tcp.local/
```

CUPS resolves it to an address **at the moment you print** — the same *"Looking for printer…"* step a laptop does. The printer's IP can change and it is simply found again: nothing to reconfigure, no address to keep in sync.

If it cannot be found, the printer reports **Offline** and the job fails at the device.

A printer that advertises no Bonjour service at all is the one case where you are asked for an address.

## Icons

**On iOS, a printer's "icon" is an emoji in its name.** The print picker shows the advertised name and ignores the icon image entirely. So pick an emoji in the **Icon** field and it is prefixed to the name — in the print dialogue and in Home Assistant, so the printer reads the same in both.

It is also a way to tell two printers apart when they share a name.

Desktop clients *do* fetch the icon image, and the add-on serves one automatically. Nothing to configure.

## Troubleshooting

- **The printer doesn't appear when I print.** Check the add-on's log: it should show a driver and a queue for your printer. If it says no driver matched, see [Drivers](#drivers).
- **It appears, but jobs never print.** Check the **Status** sensor — out of paper, jammed and door-open are all reported there. Many printers refuse connections entirely when they are out of paper.
- **It never appears at all.** Home Assistant OS runs its own mDNS stack, and this add-on runs Avahi alongside it. It works, and it is [known to fail for some people](https://github.com/MaxWinterstein/homeassistant-addons/issues/508). That is the place to look.
- **Home Assistant offers to set up an "IPP" integration.** That is Home Assistant discovering this add-on, which is now genuinely an IPP printer. Ignore the card.

## Notes

- **Multiple printers** — add as many as you like. Each becomes its own device.
- **CUPS 3.x** drops the classic driver model that proprietary vendor drivers rely on. The add-on is pinned to Debian bookworm (CUPS 2.4).

## Credits & Upstream

- Forked from [aaronfagan/ha-airprint](https://github.com/aaronfagan/ha-airprint) ([Original Blog Article](https://www.aaronfagan.ca/blog/2026/airprint-for-home-assistant/)).

## Licence

[MIT](LICENSE). Vendor drivers are downloaded from the vendor and covered by their own licences; none are redistributed here.
