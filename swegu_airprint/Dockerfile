FROM debian:bookworm-slim AS escpr-builder

ENV DEBIAN_FRONTEND=noninteractive
ARG ESCPR_VERSION=1.8.8
ARG ESCPR_DEB_REV=1

RUN apt-get update \
 && apt-get install -y \
      build-essential \
      ca-certificates \
      curl \
      debhelper \
      dpkg-dev \
      fakeroot \
      libcups2-dev \
      libcupsimage2-dev \
      patch \
      pyppd \
      xz-utils \
 && rm -rf /var/lib/apt/lists/*

RUN mkdir -p /build /out \
 && cd /build \
 && BASE="https://deb.debian.org/debian/pool/main/e/epson-inkjet-printer-escpr" \
 && curl -fsSLO "${BASE}/epson-inkjet-printer-escpr_${ESCPR_VERSION}-${ESCPR_DEB_REV}.dsc" \
 && curl -fsSLO "${BASE}/epson-inkjet-printer-escpr_${ESCPR_VERSION}.orig.tar.gz" \
 && curl -fsSLO "${BASE}/epson-inkjet-printer-escpr_${ESCPR_VERSION}-${ESCPR_DEB_REV}.debian.tar.xz" \
 && dpkg-source --no-check -x "epson-inkjet-printer-escpr_${ESCPR_VERSION}-${ESCPR_DEB_REV}.dsc" src \
 && cd src \
 && dpkg-buildpackage -b -uc -us -d \
 && cp /build/printer-driver-escpr_*.deb /out/printer-driver-escpr.deb

FROM debian:bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      avahi-daemon \
      avahi-utils \
      ca-certificates \
      cups \
      cups-bsd \
      cups-client \
      cups-filters \
      curl \
      dbus \
      jq \
      python3 \
      snmp \
      xz-utils \
 && apt-get install -y --no-install-recommends \
      printer-driver-all \
      printer-driver-brlaser \
      printer-driver-cups-pdf \
      openprinting-ppds \
      foomatic-db-compressed-ppds \
 && apt-get install -y --no-install-recommends \
      libcupsimage2 \
      libgtk-3-0 \
      libjpeg62-turbo \
      libjbig0 \
      libgcrypt20 \
      lsb-release \
 && rm -rf /var/lib/apt/lists/*

COPY --from=escpr-builder /out/printer-driver-escpr.deb /tmp/printer-driver-escpr.deb
RUN dpkg -i /tmp/printer-driver-escpr.deb && rm -f /tmp/printer-driver-escpr.deb

COPY cupsd.conf /etc/cups/cupsd.conf
COPY cupsd.conf /usr/share/airprint/cupsd.conf
COPY avahi-daemon.conf /etc/avahi/avahi-daemon.conf
COPY printer.png /usr/share/airprint/printer.png
COPY api.py /api.py
COPY run.sh /run.sh
COPY monitor.sh /monitor.sh
COPY drivers.sh /drivers.sh
COPY discover.sh /discover.sh
COPY queue.sh /queue.sh
RUN chmod +x /api.py /run.sh /monitor.sh /drivers.sh /discover.sh /queue.sh

CMD ["/run.sh"]
