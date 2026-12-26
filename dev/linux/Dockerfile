# Real Fakturama 2.2.1 on a virtual display, so the flow can be developed and
# regression-tested without a Windows desktop. Production target is Windows/UIA.
FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive LANG=en_US.UTF-8 LC_ALL=en_US.UTF-8
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates curl locales tzdata dbus dbus-x11 procps \
      xvfb openbox x11-utils xdotool xclip imagemagick ffmpeg \
      openjdk-21-jre libgtk-3-0 libwebkit2gtk-4.1-0 libswt-gtk-4-java \
      at-spi2-core libatk-adaptor gir1.2-atspi-2.0 python3-gi python3-pyatspi \
      python3 python3-pip python3-venv python3-tk fonts-dejavu fonts-open-sans \
      tesseract-ocr tesseract-ocr-eng libgl1 libglib2.0-0 \
 && locale-gen en_US.UTF-8 && rm -rf /var/lib/apt/lists/*
RUN set -e; case "$(dpkg --print-architecture)" in arm64) A=aarch64;; *) A=x86_64;; esac; \
    mkdir -p /opt/fakturama; \
    curl -fsSL "https://files.fakturama.info/release/v2.2.1/Fakturama-2.2.1-linux-$A.tar.gz" \
      | tar -xz -C /opt/fakturama
# System site-packages give the venv access to the AT-SPI bindings (python3-gi).
RUN apt-get update && apt-get install -y --no-install-recommends python3-evdev \
 && rm -rf /var/lib/apt/lists/* \
 && python3 -m venv --system-site-packages /opt/venv \
 && /opt/venv/bin/pip install --no-cache-dir "botcity-framework-core==1.3.1" \
      "rapidocr==3.10.1" onnxruntime "pydantic>=2" pillow numpy pytest
ENV PATH=/opt/venv/bin:$PATH PYTHONPATH=/work/src DISPLAY=:99
