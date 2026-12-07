FROM debian:bookworm-slim AS escpr-builder

ENV DEBIAN_FRONTEND=noninteractive
ARG ESCPR_VERSION=1.8.8

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      autoconf \
      automake \
      build-essential \
      ca-certificates \
      curl \
      libcups2-dev \
      libcupsimage2-dev \
      libtool \
 && rm -rf /var/lib/apt/lists/*

RUN mkdir -p /src /out \
 && curl -fsSL "https://deb.debian.org/debian/pool/main/e/epson-inkjet-printer-escpr/epson-inkjet-printer-escpr_${ESCPR_VERSION}.orig.tar.gz" \
    | tar -xz -C /src --strip-components=1 \
 && cd /src \
 && ([ -x ./configure ] || autoreconf -fi) \
 && CFLAGS="-O2 -Wno-error" ./configure \
      --prefix=/usr \
      --libdir=/usr/lib \
      --with-cupsfilterdir=/usr/lib/cups/filter \
      --with-cupsppddir=/usr/share/ppd/epson-inkjet-printer-escpr \
 && make -j"$(nproc)" \
 && make DESTDIR=/out install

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

COPY --from=escpr-builder /out/ /
RUN ldconfig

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
