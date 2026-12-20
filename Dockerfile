FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /build
COPY pyproject.toml README.md LICENSE ./
COPY src/ src/
COPY skills/ skills/
RUN python -m pip install --no-cache-dir . && mkdir /work && chown 10001 /work
WORKDIR /work
USER 10001
ENTRYPOINT ["poly-agent"]
CMD ["demo"]
