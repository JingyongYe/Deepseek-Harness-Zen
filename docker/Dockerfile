# Standalone Headless Execution Environment for Zen (Dispatcher, Anchor, Verifier)
FROM debian:bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive \
    LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    DISPLAY=:99 \
    HOME=/home/user \
    PYTHONPATH=/opt/zen-root \
    PATH=/opt/zen-root/zen/bin:/usr/local/sbin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin

RUN apt-get update && apt-get install -y --no-install-recommends \
    bash ca-certificates curl wget git jq ripgrep zip unzip tar xz-utils p7zip-full \
    sudo procps psmisc lsof netcat-openbsd openssh-client patch diffutils build-essential \
    python3 python3-pip python3-venv python3-dev python3-uno \
    chromium chromium-driver \
    libreoffice libreoffice-writer libreoffice-calc libreoffice-impress \
    poppler-utils qpdf pandoc librsvg2-bin imagemagick ffmpeg exiftool \
    tesseract-ocr gimp vlc thunderbird sqlite3 \
    xvfb openbox dbus-x11 dconf-cli libglib2.0-bin xclip xdotool wmctrl scrot \
    fonts-noto-cjk fonts-liberation fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

RUN pip3 install --break-system-packages --no-cache-dir \
    openpyxl python-docx python-pptx odfpy pymupdf pypdf reportlab \
    pillow opencv-python-headless numpy pandas scipy matplotlib \
    selenium websocket-client pyyaml mutagen pytesseract icalendar

RUN groupadd -g 1000 user && useradd -m -u 1000 -g 1000 -s /bin/bash user \
    && echo "user ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/zen-user \
    && mkdir -p /home/user/Desktop /home/user/Downloads /home/user/Documents \
       /home/user/Pictures /home/user/Music /home/user/Videos /home/user/.config \
       /workspace /run/zen /opt/zen-root \
    && chown -R 1000:1000 /home/user /workspace /run/zen

COPY zen/__init__.py /opt/zen-root/zen/__init__.py
COPY zen/agent /opt/zen-root/zen/agent
COPY zen/bin /opt/zen-root/zen/bin
COPY zen/tools /opt/zen-root/zen/tools
COPY skills /opt/zen-root/skills

RUN chmod +x /opt/zen-root/zen/bin/zen /opt/zen-root/zen/bin/zen-ctl /opt/zen-root/zen/bin/libreoffice /opt/zen-root/zen/tools/vscode_cli.py \
    && ln -sf /opt/zen-root/zen/bin/zen /usr/local/bin/zen \
    && ln -sf /opt/zen-root/zen/bin/zen-ctl /usr/local/bin/zen-ctl \
    && ln -sf /opt/zen-root/zen/bin/libreoffice /usr/local/sbin/libreoffice \
    && ln -sf /opt/zen-root/zen/bin/libreoffice /usr/local/sbin/soffice \
    && ln -sf /opt/zen-root/zen/tools/vscode_cli.py /usr/local/bin/code

USER 1000:1000
WORKDIR /home/user
CMD ["/bin/bash"]
