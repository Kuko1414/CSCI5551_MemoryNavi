FROM csci5551-simulation:humble-r2025a
RUN curl -fLsS 'https://keyserver.ubuntu.com/pks/lookup?op=get&search=0xEB8B81E14DA65431D7504EA8F63F0F2B90935439' \
      | gpg --dearmor -o /usr/share/keyrings/kisak-mesa.gpg \
    && echo 'deb [signed-by=/usr/share/keyrings/kisak-mesa.gpg] https://ppa.launchpadcontent.net/kisak/turtle/ubuntu jammy main' \
      > /etc/apt/sources.list.d/kisak-mesa.list \
    && apt-get update && apt-get install -y --no-install-recommends \
      libgl1-mesa-dri libglx-mesa0 libegl-mesa0 libgbm1 \
    && rm -rf /var/lib/apt/lists/*
