FROM spark:4.1.3-scala2.13-java17-python3-ubuntu

USER root

COPY requirements.txt /tmp/streaming-requirements.txt
COPY --chmod=0755 prepare-storage.sh /usr/local/bin/aeroflow-prepare-storage

RUN python3 -m pip install \
    --no-cache-dir \
    --target=/opt/python-packages \
    -r /tmp/streaming-requirements.txt \
    && chmod -R a+rX /opt/python-packages

ENV PYTHONPATH=/opt/python-packages:/opt/spark/python/lib/pyspark.zip:/opt/spark/python/lib/py4j-0.10.9.9-src.zip

USER 185
