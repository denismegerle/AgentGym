# Podman build (DNS workaround if needed on HPC):
#   podman build --dns=1.1.1.1 --dns=8.8.8.8 -t agentgym-webshop:local .
#
# Podman run:
#   - If your host lacks CNI plugins (bridge/portmap), use host networking:
#       export WEBSERVICE_PORT=36001
#       podman run --rm -it --network=host --name agentgym-webshop agentgym-webshop:local \
#         webshop --host 0.0.0.0 --port "${WEBSERVICE_PORT}"
#
# Then from your client/training side:
#   export WEBSHOP_BASE_URL=http://127.0.0.1:${WEBSERVICE_PORT}

# NOTE: `24.11.2-0` is not published on Docker Hub for `condaforge/mambaforge`.
# If you want to pin, pick a tag that exists on your registry (e.g. `24.9.2-0`).
FROM condaforge/mambaforge:24.9.2-0

WORKDIR /app

# Build-time optional: also download the full WebShop product+instruction JSONs
# (in addition to the vendored 1000-product subset) and bake them into the image.
#
# Usage:
#   podman build --dns=1.1.1.1 --dns=8.8.8.8 -t agentgym-webshop:local \
#     --build-arg WEBSHOP_DOWNLOAD_FULL=1 \
#     --build-arg WEBSHOP_ITEMS_SHUFFLE_URL='<url-to-items_shuffle.json>' \
#     --build-arg WEBSHOP_ITEMS_INS_URL='<url-to-items_ins_v2.json>' \
#     .
#
# Runtime selection:
#   WEBSHOP_DATASET=small (default) uses the vendored *_1000.json files
#   WEBSHOP_DATASET=all   uses items_shuffle.json / items_ins_v2.json (must exist in webshop/data/)
#
# Note: the search index is built at image build time. If you build with full data,
# you should run with WEBSHOP_DATASET=all; if you build without, run with WEBSHOP_DATASET=small.
ARG WEBSHOP_DOWNLOAD_FULL=0
ARG WEBSHOP_DATASET=small
ARG WEBSHOP_ITEMS_SHUFFLE_URL=""
ARG WEBSHOP_ITEMS_INS_URL=""
ARG WEBSHOP_ITEMS_SHUFFLE_GDRIVE_ID="1A2whVgOO0euk5O13n2iYDM0bQRkkRduB"
ARG WEBSHOP_ITEMS_INS_GDRIVE_ID="1s2j6NgHljiZzQNL3veZaAiyW_qDEgBNi"

# Create conda env (python=3.8, faiss-cpu=1.7, openjdk=11)
COPY environment.yml /app/environment.yml
RUN mamba env create -n agentenv-webshop -f /app/environment.yml && conda clean -afy

# Ensure pip exists inside the environment (environment.yml doesn't include it explicitly).
RUN mamba install -n agentenv-webshop -y pip compilers make && conda clean -afy

# Make the env the default for subsequent RUN/CMD (avoid `conda activate`).
ENV CONDA_DEFAULT_ENV=agentenv-webshop
ENV PATH=/opt/conda/envs/agentenv-webshop/bin:/opt/conda/bin:$PATH
ENV PIP_DISABLE_PIP_VERSION_CHECK=1
ENV PYTHONNOUSERSITE=1

COPY . /app

# Prefer wheels where available; improves build robustness.
RUN conda run -n agentenv-webshop python -m pip install -U pip setuptools wheel

# Optionally download full dataset JSONs into webshop/data/
RUN if [ "${WEBSHOP_DOWNLOAD_FULL}" = "1" ]; then \
      echo "Downloading full WebShop dataset JSONs..." ; \
      mkdir -p /app/webshop/data ; \
      if [ -s /app/webshop/data/items_shuffle.json ] && [ -s /app/webshop/data/items_ins_v2.json ]; then \
        echo "Full dataset JSONs already present in image context; skipping download." ; \
      elif [ -n "${WEBSHOP_ITEMS_SHUFFLE_URL}" ] && [ -n "${WEBSHOP_ITEMS_INS_URL}" ]; then \
        echo "Downloading via direct URLs..." ; \
        WEBSHOP_ITEMS_SHUFFLE_URL="${WEBSHOP_ITEMS_SHUFFLE_URL}" conda run -n agentenv-webshop python -c "import os,urllib.request; \
out='/app/webshop/data/items_shuffle.json'; \
urllib.request.urlretrieve(os.environ['WEBSHOP_ITEMS_SHUFFLE_URL'], out); \
print('wrote', out)" ; \
        WEBSHOP_ITEMS_INS_URL="${WEBSHOP_ITEMS_INS_URL}" conda run -n agentenv-webshop python -c "import os,urllib.request; \
out='/app/webshop/data/items_ins_v2.json'; \
urllib.request.urlretrieve(os.environ['WEBSHOP_ITEMS_INS_URL'], out); \
print('wrote', out)" ; \
      else \
        echo "Downloading via Google Drive IDs (gdown)..." ; \
        conda run -n agentenv-webshop python -m pip install -U --no-cache-dir gdown ; \
        conda run -n agentenv-webshop gdown "https://drive.google.com/uc?id=${WEBSHOP_ITEMS_SHUFFLE_GDRIVE_ID}" -O /app/webshop/data/items_shuffle.json ; \
        conda run -n agentenv-webshop gdown "https://drive.google.com/uc?id=${WEBSHOP_ITEMS_INS_GDRIVE_ID}" -O /app/webshop/data/items_ins_v2.json ; \
      fi ; \
    else \
      echo "Skipping full dataset download (WEBSHOP_DOWNLOAD_FULL=${WEBSHOP_DOWNLOAD_FULL})" ; \
    fi

# Align WebShop deps with FastAPI's Pydantic (>=1.10) and avoid the spaCy 3.3.x + pydantic<1.9 constraint,
# which conflicts with FastAPI and can crash at runtime depending on typing_extensions.
RUN sed -i 's/^spacy==3\\.3\\.0$/spacy==3.6.1/' /app/webshop/requirements.txt

# setup.sh contains an interactive `pip uninstall numpy`; make it non-interactive for builds.
RUN sed -i 's/^pip uninstall numpy$/pip uninstall -y numpy/' /app/setup.sh

# setup.sh pins `typing_extensions<4.6.0` (breaks many libs) and installs an older spaCy model with a fixed sha.
# - Drop the typing_extensions pin
# - Install a spaCy 3.6-compatible en_core_web_lg model wheel
RUN sed -i 's/"typing_extensions<4\\.6\\.0" //' /app/setup.sh
RUN sed -i 's|^pip install en-core-web-lg@https://github\\.com/explosion/spacy-models/releases/download/en_core_web_lg-3\\.3\\.0/.*$|pip install \"https://github.com/explosion/spacy-models/releases/download/en_core_web_lg-3.6.0/en_core_web_lg-3.6.0-py3-none-any.whl\"|' /app/setup.sh
# setup.sh uninstalls and reinstalls numpy without a version; keep it consistent with WebShop requirements.
RUN sed -i 's/^pip install numpy$/pip install \"numpy==1.22.4\"/' /app/setup.sh

# Installs deps, downloads spaCy model, builds search index, installs package entrypoint (`webshop`).
# We forward WEBSHOP_DATASET so the index is built against the same product file you intend to serve.
RUN WEBSHOP_DATASET="${WEBSHOP_DATASET}" conda run -n agentenv-webshop bash -lc "set -euo pipefail; bash ./setup.sh"

# Hard-pin a known-compatible runtime set for Python 3.8:
# - spaCy 3.6.x works with pydantic 1.10.x and typing_extensions >=4.6
# - This avoids the `TypeError: issubclass() arg 1 must be a class` crash seen with older pydantic.
RUN conda run -n agentenv-webshop python -m pip install -U --no-cache-dir \
  "pydantic==1.10.13" \
  "typing_extensions==4.13.2" \
  "spacy==3.6.1"

EXPOSE 36001

CMD ["webshop", "--host", "0.0.0.0", "--port", "36001"]

