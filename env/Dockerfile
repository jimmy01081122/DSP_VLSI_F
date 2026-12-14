# -----------------------------------------------------------------------------
# Tool image shared by every category of the bitonic sorting network project.
#
#   Icarus Verilog   main simulator
#   Verilator        second simulator (cross-check)
#   Yosys + ABC      synthesis, delay estimate, structure export
#   Graphviz         block diagrams (dot -> SVG / PNG)
#   librsvg          SVG -> PNG
#   Python 3         reference model, flow scripts (matplotlib for plots)
#
# The package versions are frozen: the base image is addressed by digest and
# the packages come from a dated Debian snapshot, so a build made next month
# on another computer contains exactly the same tools.  env/versions.lock
# lists the versions; env/check_env.py (run by env/check.sh) compares.
#
# To move to newer tools: change the digest and DEBIAN_SNAPSHOT, raise the tag
# in env/image.conf, rebuild, run `env/check.sh --update`, rerun the flow and
# commit everything together.
# -----------------------------------------------------------------------------
FROM debian:trixie-slim@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0

ARG DEBIAN_SNAPSHOT=20261201T000000Z
ENV DEBIAN_FRONTEND=noninteractive \
    LANG=C.UTF-8 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MPLBACKEND=Agg \
    MPLCONFIGDIR=/tmp/matplotlib \
    HOME=/tmp

RUN printf '%s\n' \
        'Types: deb' \
        "URIs: http://snapshot.debian.org/archive/debian/${DEBIAN_SNAPSHOT}" \
        'Suites: trixie' \
        'Components: main' \
        'Check-Valid-Until: no' \
        'Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg' \
        > /etc/apt/sources.list.d/debian.sources \
    && apt-get -o Acquire::Retries=5 update \
    && apt-get -o Acquire::Retries=5 install -y --no-install-recommends \
        iverilog \
        verilator g++ make \
        yosys yosys-abc \
        graphviz librsvg2-bin fonts-dejavu-core \
        python3 python3-matplotlib \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /work
CMD ["bash"]
