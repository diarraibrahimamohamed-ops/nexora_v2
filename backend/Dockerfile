FROM python:3.12-slim
ARG INSTALL_COLABFOLD=false
ARG INSTALL_AMRFINDERPLUS=true
ARG AMRFINDERPLUS_VERSION=4.2.7
# ViennaRNA provides RNAfold/RNALfold for local RNA secondary-structure
# prediction: no API key, no network access at run time. Debian classifies
# vienna-rna in its non-free component (the ViennaRNA licence is not DFSG-free),
# which python:3.12-slim does not enable by default.
RUN set -eux; \
    if [ -f /etc/apt/sources.list.d/debian.sources ]; then \
        sed -i -E 's/^Components: .*/Components: main contrib non-free non-free-firmware/' /etc/apt/sources.list.d/debian.sources; \
    fi; \
    if [ -f /etc/apt/sources.list ]; then \
        sed -i -E 's/ main/ main contrib non-free non-free-firmware/' /etc/apt/sources.list; \
    fi; \
    apt-get update; \
    apt-get install -y --no-install-recommends \
        wget curl build-essential libboost-all-dev vienna-rna; \
    rm -rf /var/lib/apt/lists/*
RUN wget -q https://github.com/ccsb-scripps/AutoDock-Vina/releases/download/v1.2.5/vina_1.2.5_linux_x86_64 \
        -O /usr/local/bin/vina && chmod +x /usr/local/bin/vina
WORKDIR /app
ENV PYTHONPATH=/app
COPY requirements.txt .
RUN pip install --no-cache-dir --timeout 300 -r requirements.txt
# ColabFold's upstream Biopython<1.86 constraint conflicts with the
# security-fixed Biopython 1.88 (CVE-2025-68463). Fail closed rather than
# silently downgrade the Entrez XML parser in this API image.
RUN if [ "$INSTALL_COLABFOLD" = "true" ]; then \
        echo >&2 "SECURITY HOLD: ColabFold requires an incompatible Biopython version; use an isolated image after dependency review."; \
        exit 1; \
    fi

# Optional AMRFinderPlus installation. The biological reference database is
# intentionally updated separately and persisted under /storage/reference.
# Build with --build-arg INSTALL_AMRFINDERPLUS=true to install the pinned binary.
RUN if [ "$INSTALL_AMRFINDERPLUS" = "true" ]; then \
        apt-get update && apt-get install -y --no-install-recommends \
            ca-certificates curl hmmer ncbi-blast+ libcurl4 libgomp1 perl \
        && mkdir -p /opt/amrfinder \
        && curl -fsSL "https://github.com/ncbi/amr/releases/download/amrfinder_v${AMRFINDERPLUS_VERSION}/amrfinder_binaries_v${AMRFINDERPLUS_VERSION}.tar.gz" -o /tmp/amrfinder.tar.gz \
        && tar -xzf /tmp/amrfinder.tar.gz -C /opt/amrfinder \
        && find /opt/amrfinder -type f -name amrfinder -exec ln -sf {} /usr/local/bin/amrfinder \; \
        && find /opt/amrfinder -type f -name amrfinder_update -exec ln -sf {} /usr/local/bin/amrfinder_update \; \
        && test -x /usr/local/bin/amrfinder \
        && rm -f /tmp/amrfinder.tar.gz \
        && rm -rf /var/lib/apt/lists/*; \
    fi
COPY . .
RUN chmod +x /app/entrypoint.sh
ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
