# CLUB66 playout engine (Gate I). Ubuntu 24.04 ships GStreamer 1.24, the version tested.
# Not yet built in CI: the dev container had no Docker daemon.
FROM ubuntu:24.04

RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      gstreamer1.0-tools gstreamer1.0-plugins-base gstreamer1.0-plugins-good \
      gstreamer1.0-plugins-bad gstreamer1.0-plugins-ugly gstreamer1.0-libav gstreamer1.0-x \
      python3 python3-gi python3-gst-1.0 gir1.2-gstreamer-1.0 gir1.2-gst-plugins-base-1.0 \
      fonts-dejavu-core ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/club66
COPY club66_engine ./club66_engine

# CLUB66_OPERATOR_TOKEN and CLUB66_OUTPUT (which contains the stream key) come from
# the secret manager at runtime. Never bake them into the image.
EXPOSE 9001/udp 9002/udp
ENTRYPOINT ["python3", "-m", "club66_engine.playout"]
